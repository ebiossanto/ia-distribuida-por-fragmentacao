"""Phone-Arduino bridge: enables communication between Android phone (via ADB) and Arduino (via Serial).

This module bridges ADB commands from an Android phone to the Arduino serial port,
enabling remote sensor queries and actuator control from a phone.

Architecture:
    Phone (ADB) -> PhoneBridge -> ArduinoInterface (Serial) -> Arduino
    
Usage:
    from ncap_p0.hardware.phone_bridge import PhoneBridge
    bridge = PhoneBridge(port="COM4", baudrate=9600, adb_device="0062210284")
    bridge.start()
    # Phone can now send ADB commands to query/control Arduino
    bridge.stop()

ADB Command Protocol:
    # Query sensor
    adb shell am broadcast -a ncap.SENSOR_QUERY --es sensor sensor_temp
    
    # Send actuator command
    adb shell am broadcast -a ncap.ACTUATOR_CMD --es actuator relay --es value on
    
    # Get all sensors
    adb shell am broadcast -a ncap.SENSOR_LIST
    
    # Configure Arduino
    adb shell am broadcast -a ncap.CONFIG_SET --es key interval --es value 1000

Response:
    PhoneBridge responds via ADB broadcast or writes result to /sdcard/ncap_response.json
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from typing import Any, Callable, Optional

from ncap_p0.hardware.arduino_interface import ArduinoInterface


class PhoneBridge:
    """Bridges ADB commands from phone to Arduino serial."""

    # ADB action constants
    ACTION_SENSOR_QUERY = "ncap.SENSOR_QUERY"
    ACTION_SENSOR_LIST = "ncap.SENSOR_LIST"
    ACTION_ACTUATOR_CMD = "ncap.ACTUATOR_CMD"
    ACTION_CONFIG_SET = "ncap.CONFIG_SET"
    ACTION_CONFIG_GET = "ncap.CONFIG_GET"
    ACTION_PING = "ncap.PING"
    ACTION_STATUS = "ncap.STATUS"

    # Response action
    ACTION_RESPONSE = "ncap.RESPONSE"

    def __init__(
        self,
        port: str = "COM4",
        baudrate: int = 9600,
        adb_device: Optional[str] = None,
        response_file: str = "/sdcard/ncap_response.json",
        on_command: Optional[Callable[[dict], None]] = None,
        on_error: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.port = port
        self.baudrate = baudrate
        self.adb_device = adb_device
        self.response_file = response_file
        self.on_command = on_command or self._default_command_handler
        self.on_error = on_error or (lambda e: print(f"[PHONE BRIDGE ERROR] {e}"))

        # Arduino interface
        self._arduino = ArduinoInterface(
            port=port,
            baudrate=baudrate,
            on_data=self._handle_arduino_data,
            on_error=self._handle_arduino_error,
        )

        # ADB listener thread
        self._adb_thread: Optional[threading.Thread] = None
        self._running = False
        self._command_count = 0
        self._start_time = 0.0

        # Command queue for Arduino
        self._command_queue: list[dict] = []
        self._queue_lock = threading.Lock()

        # Known sensors/actuators (can be configured)
        self._known_sensors = {
            "sensor_temp": {"type": "temperature", "unit": "C"},
            "sensor_humidity": {"type": "humidity", "unit": "%"},
            "sensor_light": {"type": "light", "unit": "lux"},
            "sensor_pressure": {"type": "pressure", "unit": "hPa"},
            "sensor_motion": {"type": "motion", "unit": "bool"},
            "sensor_proximity": {"type": "proximity", "unit": "cm"},
        }

    def _default_command_handler(self, cmd: dict) -> None:
        print(f"[PHONE BRIDGE] Command: {json.dumps(cmd, ensure_ascii=False)[:100]}")

    def _handle_arduino_error(self, error: str) -> None:
        self.on_error(f"Arduino error: {error}")

    def _handle_arduino_data(self, data: dict) -> None:
        """Handle data from Arduino (responses to commands)."""
        # Could forward to phone via ADB response
        pass

    def _build_adb_command(self, action: str, extras: dict = None) -> list:
        """Build ADB command for broadcasting intent."""
        cmd = ["adb"]
        if self.adb_device:
            cmd.extend(["-s", self.adb_device])
        cmd.extend(["shell", "am", "broadcast", "-a", action])
        if extras:
            for key, value in extras.items():
                cmd.extend(["--es", key, str(value)])
        return cmd

    def _send_adb_response(self, response: dict) -> None:
        """Send response back to phone via ADB broadcast."""
        try:
            # Write to file for phone to read
            with open(self.response_file, "w") as f:
                json.dump(response, f)
        except Exception as e:
            self.on_error(f"Failed to write response file: {e}")

        # Also broadcast via ADB
        try:
            self._run_adb_command(self.ACTION_RESPONSE, response)
        except Exception as e:
            self.on_error(f"Failed to send ADB response: {e}")

    def _run_adb_command(self, action: str, extras: dict = None) -> subprocess.CompletedProcess:
        """Run ADB command and return result."""
        cmd = self._build_adb_command(action, extras)
        return subprocess.run(cmd, capture_output=True, text=True, timeout=10)

    def _adb_listener(self) -> None:
        """Listen for ADB commands from phone (polling approach)."""
        # In a real implementation, this would use adb logcat or a socket
        # For now, we simulate by polling a command file or using adb shell
        while self._running:
            try:
                # Check for commands from phone (simplified: poll a file or use adb)
                # In production, this would be a proper ADB listener
                time.sleep(1)
            except Exception as e:
                self.on_error(f"ADB listener error: {e}")

    def _process_command(self, action: str, extras: dict = None) -> dict:
        """Process incoming ADB command and return response."""
        self._command_count += 1

        if action == self.ACTION_PING:
            return {"status": "ok", "message": "pong", "timestamp": time.time()}

        elif action == self.ACTION_STATUS:
            return {
                "status": "ok",
                "arduino_connected": True,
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
                # Queue command to Arduino
                with self._queue_lock:
                    self._command_queue.append({
                        "type": "sensor_query",
                        "sensor": sensor,
                        "timestamp": time.time(),
                    })
                return {"status": "queued", "sensor": sensor}
            else:
                return {"status": "error", "message": f"Unknown sensor: {sensor}"}

        elif action == self.ACTION_ACTUATOR_CMD:
            actuator = extras.get("actuator") if extras else None
            value = extras.get("value") if extras else None
            if actuator and value is not None:
                with self._queue_lock:
                    self._command_queue.append({
                        "type": "actuator_cmd",
                        "actuator": actuator,
                        "value": value,
                        "timestamp": time.time(),
                    })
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

    def start(self) -> None:
        """Start the phone bridge."""
        if self._running:
            print("⚠️ PhoneBridge already running.")
            return

        self._running = True
        self._start_time = time.time()
        self._command_count = 0

        # Start Arduino interface
        self._arduino.start()

        # Start ADB listener thread
        self._adb_thread = threading.Thread(target=self._adb_listener, daemon=True)
        self._adb_thread.start()

        print(f"[PHONE BRIDGE] Started on {self.port} @ {self.baudrate} baud")
        print(f"  ADB device: {self.adb_device or 'auto'}")
        print(f"  Response file: {self.response_file}")

    def stop(self) -> None:
        """Stop the phone bridge."""
        self._running = False
        if self._adb_thread:
            self._adb_thread.join(timeout=2)
        self._arduino.stop()

        elapsed = time.time() - self._start_time
        print(f"[PHONE BRIDGE] Stopped. {self._command_count} commands in {elapsed:.1f}s")

    def handle_adb_command(self, action: str, extras: dict = None) -> dict:
        """Handle an incoming ADB command (called from external ADB listener)."""
        response = self._process_command(action, extras)
        self._send_adb_response(response)
        self.on_command({"action": action, "extras": extras, "response": response})
        return response

    def get_stats(self) -> dict:
        """Return bridge statistics."""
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

    # Demo: handle some commands
    print("\n=== Demo Commands ===")
    print("PING:", bridge.handle_adb_command("ncap.PING"))
    print("STATUS:", bridge.handle_adb_command("ncap.STATUS"))
    print("SENSOR_LIST:", bridge.handle_adb_command("ncap.SENSOR_LIST"))
    print("SENSOR_QUERY:", bridge.handle_adb_command("ncap.SENSOR_QUERY", {"sensor": "sensor_temp"}))
    print("ACTUATOR_CMD:", bridge.handle_adb_command("ncap.ACTUATOR_CMD", {"actuator": "relay", "value": "on"}))

    bridge.stop()


if __name__ == "__main__":
    import time
    main()