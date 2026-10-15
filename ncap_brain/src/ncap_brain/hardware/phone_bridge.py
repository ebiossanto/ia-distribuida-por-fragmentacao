"""Phone Bridge - ADB communication bridge for ncap_brain."""

from __future__ import annotations

import json
import subprocess
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

try:
    from .arduino_interface import ArduinoInterface
except ImportError:
    ArduinoInterface = None


@dataclass
class PhoneCommand:
    action: str
    extras: Dict = None
    timestamp: float = None
    
    def __post_init__(self):
        if self.timestamp is None:
            import time
            self.timestamp = time.time()


class PhoneBridge:
    """Bridge between Android phone (via ADB) and Arduino serial."""

    # ADB action constants
    ACTION_SENSOR_QUERY = "ncap.SENSOR_QUERY"
    ACTION_SENSOR_LIST = "ncap.SENSOR_LIST"
    ACTION_ACTUATOR_CMD = "ncap.ACTUATOR_CMD"
    ACTION_CONFIG_SET = "ncap.CONFIG_SET"
    ACTION_CONFIG_GET = "ncap.CONFIG_GET"
    ACTION_PING = "ncap.PING"
    ACTION_STATUS = "ncap.STATUS"
    ACTION_RESPONSE = "ncap.RESPONSE"

    def __init__(
        self,
        port: str = "COM4",
        baudrate: int = 9600,
        adb_device: Optional[str] = None,
        response_file: str = "/sdcard/ncap_response.json",
        adb_path: str = "adb",
    ):
        self.port = port
        self.baudrate = baudrate
        self.adb_device = adb_device
        self.response_file = response_file
        self.adb_path = adb_path
        
        if ArduinoInterface:
            self._arduino = ArduinoInterface(port=port, baudrate=baudrate)
        else:
            self._arduino = None
        
        self._running = False
        self._command_count = 0
        self._start_time = 0.0

        # Known sensors/actuators
        self._known_sensors = {
            "sensor_temp": {"type": "temperature", "unit": "C"},
            "sensor_humidity": {"type": "humidity", "unit": "%"},
            "sensor_light": {"type": "light", "unit": "lux"},
            "sensor_pressure": {"type": "pressure", "unit": "hPa"},
            "sensor_motion": {"type": "motion", "unit": "bool"},
            "sensor_proximity": {"type": "proximity", "unit": "cm"},
        }

    # ------------------------------------------------------------------
    # Modo ADB direto (sem app companion): telemetria e atuacao reais.
    # Funciona em qualquer Android com depuracao USB ativa.
    # ------------------------------------------------------------------

    def _adb_base(self) -> List[str]:
        cmd = [self.adb_path]
        if self.adb_device:
            cmd.extend(["-s", self.adb_device])
        return cmd

    def run_shell(self, command: str, timeout: float = 10.0) -> Optional[str]:
        """Executa um comando shell no aparelho; retorna stdout ou None."""
        try:
            proc = subprocess.run(
                self._adb_base() + ["shell", command],
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except Exception:
            return None
        if proc.returncode != 0:
            return None
        return proc.stdout

    def is_adb_connected(self) -> bool:
        """True quando o aparelho ADB responde."""
        out = self.run_shell("echo ok", timeout=5.0)
        return bool(out and "ok" in out)

    def read_battery(self) -> Optional[Dict]:
        """Telemetria real de bateria via dumpsys.

        Campos: level (%), voltage_mv (mV), temperature_c (temperatura da
        BATERIA em C - nao e temperatura ambiente), status, technology.
        """
        out = self.run_shell("dumpsys battery")
        if not out:
            return None
        fields: Dict[str, str] = {}
        wanted = ("level", "voltage", "temperature", "status", "health", "technology")
        for line in out.splitlines():
            line = line.strip()
            for key in wanted:
                if line.startswith(key + ":"):
                    fields[key] = line.split(":", 1)[1].strip()
        if "level" not in fields:
            return None
        try:
            return {
                "sensor_id": "phone_battery",
                "level": int(fields.get("level", "0")),
                "voltage_mv": int(fields.get("voltage", "0")),
                "temperature_c": int(fields.get("temperature", "0")) / 10.0,
                "status": fields.get("status", ""),
                "health": fields.get("health", ""),
                "technology": fields.get("technology", ""),
                "unit": "C",
            }
        except ValueError:
            return None

    def get_device_info(self) -> Optional[Dict]:
        """Identificacao e uptime real do aparelho."""
        model = self.run_shell("getprop ro.product.model", timeout=5.0)
        if model is None:
            return None
        android = self.run_shell("getprop ro.build.version.release", timeout=5.0)
        uptime_s: Optional[float] = None
        uptime_raw = self.run_shell("cat /proc/uptime", timeout=5.0)
        if uptime_raw:
            try:
                uptime_s = float(uptime_raw.split()[0])
            except (ValueError, IndexError):
                pass
        return {
            "model": model.strip(),
            "android": (android or "").strip() or None,
            "uptime_s": uptime_s,
        }

    def get_screen_state(self) -> Optional[str]:
        """Estado real da tela: 'on' (Awake) ou 'off'."""
        out = self.run_shell("dumpsys power")
        if not out or "mWakefulness=" not in out:
            return None
        value = out.split("mWakefulness=", 1)[1].splitlines()[0].strip()
        return "on" if value == "Awake" else "off"

    def set_screen(self, state: str) -> Dict:
        """Acorda ('on') ou dorme ('off') a tela via keyevent (atuador real)."""
        codes = {"on": "224", "off": "223"}  # KEYCODE_WAKEUP / KEYCODE_SLEEP
        if state not in codes:
            return {"ok": False, "error": f"unknown state: {state}"}
        self.run_shell(f"input keyevent {codes[state]}")
        current = self.get_screen_state()
        return {"ok": current is not None, "requested": state, "state": current}

    def get_status(self) -> Optional[Dict]:
        """Status agregado real do aparelho (info + bateria)."""
        info = self.get_device_info()
        if info is None:
            return None
        battery = self.read_battery()
        return {
            "simulated": False,
            "device": info,
            "battery": battery,
        }

    def _build_adb_command(self, action: str, extras: Dict = None) -> List[str]:
        """Build ADB command for broadcasting intent."""
        cmd = ["adb"]
        if self.adb_device:
            cmd.extend(["-s", self.adb_device])
        cmd.extend(["shell", "am", "broadcast", "-a", action])
        if extras:
            for key, value in extras.items():
                cmd.extend(["--es", key, str(value)])
        return cmd

    def _run_adb_command(self, action: str, extras: Dict = None) -> subprocess.CompletedProcess:
        """Run ADB command and return result."""
        cmd = self._build_adb_command(action, extras)
        return subprocess.run(cmd, capture_output=True, text=True, timeout=10)

    def _send_adb_response(self, response: Dict) -> None:
        """Send response back to phone via ADB broadcast."""
        try:
            # Write to file for phone to read
            with open(self.response_file, "w") as f:
                json.dump(response, f)
        except Exception:
            pass  # File may not exist on non-Android systems
        
        # Also broadcast via ADB
        try:
            self._run_adb_command(self.ACTION_RESPONSE, response)
        except Exception:
            pass

    def _process_command(self, action: str, extras: Dict = None) -> Dict:
        """Process incoming ADB command and return response."""
        self._command_count += 1

        if action == self.ACTION_PING:
            return {"status": "ok", "message": "pong", "timestamp": time.time()}

        elif action == self.ACTION_STATUS:
            return {
                "status": "ok",
                "arduino_connected": self._arduino is not None and self._arduino.is_connected() if self._arduino else False,
                "port": self.port,
                "baudrate": self.baudrate,
                "known_sensors": list(self._known_sensors.keys()),
                "uptime": time.time() - self._start_time,
            }

        elif action == self.ACTION_SENSOR_LIST:
            return {
                "status": "ok",
                "sensors": self._known_sensors,
            }

        elif action == self.ACTION_SENSOR_QUERY:
            sensor = extras.get("sensor") if extras else None
            if sensor in self._known_sensors:
                return {"status": "queued", "sensor": sensor}
            else:
                return {"status": "error", "message": f"Unknown sensor: {sensor}"}

        elif action == self.ACTION_ACTUATOR_CMD:
            actuator = extras.get("actuator") if extras else None
            value = extras.get("value") if extras else None
            if actuator and value is not None:
                return {"status": "queued", "actuator": actuator, "value": value}
            else:
                return {"status": "error", "message": "Missing actuator or value"}

        elif action == self.ACTION_CONFIG_SET:
            key = extras.get("key") if extras else None
            value = extras.get("value") if extras else None
            if key and value is not None:
                return {"status": "ok", "config": {key: value}}
            else:
                return {"status": "error", "message": "Missing key or value"}

        else:
            return {"status": "error", "message": f"Unknown action: {action}"}

    def handle_adb_command(self, action: str, extras: Dict = None) -> Dict:
        """Handle an incoming ADB command (called from external ADB listener)."""
        response = self._process_command(action, extras)
        self._send_adb_response(response)
        return response

    def start(self) -> None:
        """Start the phone bridge."""
        self._running = True
        self._start_time = time.time()
        self._command_count = 0

        if self._arduino:
            self._arduino.connect()

        print(f"[PHONE BRIDGE] Started on {self.port} @ {self.baudrate} baud")
        print(f"  ADB device: {self.adb_device or 'auto'}")
        print(f"  Response file: {self.response_file}")

    def stop(self) -> None:
        """Stop the phone bridge."""
        self._running = False
        if self._arduino:
            self._arduino.disconnect()

        elapsed = time.time() - self._start_time
        print(f"[PHONE BRIDGE] Stopped. {self._command_count} commands in {elapsed:.1f}s")

    def get_stats(self) -> Dict:
        return {
            "running": self._running,
            "command_count": self._command_count,
            "uptime": time.time() - self._start_time,
            "port": self.port,
            "baudrate": self.baudrate,
            "adb_device": self.adb_device,
            "known_sensors": list(self._known_sensors.keys()),
        }


def main() -> None:
    """Demo: run phone bridge."""
    import signal
    import sys

    def signal_handler(signum, frame):
        sys.exit(0)
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    print("=== Phone Bridge Demo ===")
    bridge = PhoneBridge(port="COM4", baudrate=9600)
    bridge.start()

    # Demo commands
    print("\n=== Demo Commands ===")
    print("PING:", bridge.handle_adb_command("ncap.PING"))
    print("STATUS:", bridge.handle_adb_command("ncap.STATUS"))
    print("SENSOR_LIST:", bridge.handle_adb_command("ncap.SENSOR_LIST"))
    print("SENSOR_QUERY temp:", bridge.handle_adb_command("ncap.SENSOR_QUERY", {"sensor": "sensor_temp"}))
    print("SENSOR_QUERY unknown:", bridge.handle_adb_command("ncap.SENSOR_QUERY", {"sensor": "unknown"}))
    print("ACTUATOR_CMD:", bridge.handle_adb_command("ncap.ACTUATOR_CMD", {"actuator": "relay", "value": "on"}))
    print("CONFIG_SET:", bridge.handle_adb_command("ncap.CONFIG_SET", {"key": "interval", "value": "1000"}))
    print("UNKNOWN:", bridge.handle_adb_command("ncap.UNKNOWN"))

    print("\nStats:", bridge.get_stats())
    bridge.stop()


if __name__ == "__main__":
    main()