"""Arduino Serial Interface for ncap_brain."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any, Dict, Optional

import serial


@dataclass
class ArduinoReading:
    sensor_id: str
    value: float
    unit: str
    timestamp: str
    status: str = "ok"


class ArduinoInterface:
    """Low-level Arduino serial communication interface."""

    def __init__(
        self,
        port: str = "COM4",
        baudrate: int = 9600,
        timeout: float = 1.0,
    ):
        self.port = port
        self.baudrate = baudrate
        self.timeout = timeout
        self._ser = None
        self._buffer = ""

    def connect(self) -> bool:
        """Establish serial connection."""
        try:
            self._ser = serial.serial_for_url(
                self.port,
                baudrate=self.baudrate,
                timeout=1.0,
            )
            time.sleep(2)  # Wait for Arduino reset
            return True
        except Exception as e:
            print(f"Failed to connect to Arduino on {self.port}: {e}")
            return False

    def disconnect(self) -> None:
        """Close serial connection."""
        if self._ser and self._ser.is_open:
            self._ser.close()

    def is_connected(self) -> bool:
        return self._ser is not None and self._ser.is_open

    def send_command(self, command: dict) -> bool:
        """Send JSON command to Arduino."""
        if not self.is_connected():
            return False
        
        try:
            # Descarta entrada obsoleta (linha de boot / resposta anterior nao
            # consumida) para nao confundir com a resposta do comando atual.
            if self._ser.in_waiting:
                self._ser.reset_input_buffer()
            message = json.dumps(command, separators=(",", ":")) + "\n"
            self._ser.write(message.encode("utf-8"))
            self._ser.flush()
            return True
        except Exception as e:
            print(f"Send error: {e}")
            return False

    def read_response(self, timeout: float = 1.0) -> Optional[Dict]:
        """Read JSON response from Arduino."""
        if not self.is_connected():
            return None

        start_time = time.time()
        self._buffer = ""
        
        while time.time() - start_time < 5.0:  # 5 second max wait
            if self._ser.in_waiting > 0:
                data = self._ser.read(self._ser.in_waiting).decode("utf-8", errors="ignore")
                self._buffer += data
                
                while "\n" in self._buffer:
                    line, self._buffer = self._buffer.split("\n", 1)
                    line = line.strip()
                    if not line:
                        continue
                    
                    try:
                        return json.loads(line)
                    except json.JSONDecodeError:
                        continue
            
            time.sleep(0.01)
        
        return None

    def send_and_wait(self, command: dict, timeout: float = 5.0) -> Optional[Dict]:
        """Send command and wait for response."""
        if not self.send_command(command):
            return None
        return self.read_response(timeout)

    # High-level commands
    def read_temperature(self) -> Optional[Dict]:
        """Request temperature reading."""
        return self.send_and_wait({"cmd": "read_sensor", "sensor": "temperature"})

    def read_humidity(self) -> Optional[Dict]:
        """Request humidity reading."""
        return self.send_and_wait({"cmd": "read_sensor", "sensor": "humidity"})

    def read_light(self) -> Optional[Dict]:
        return self.send_and_wait({"cmd": "read_sensor", "sensor": "light"})

    def read_pressure(self) -> Optional[Dict]:
        return self.send_and_wait({"cmd": "read_sensor", "sensor": "pressure"})

    def read_proximity(self) -> Optional[Dict]:
        return self.send_and_wait({"cmd": "read_sensor", "sensor": "proximity"})

    def read_motion(self) -> Optional[Dict]:
        return self.send_and_wait({"cmd": "read_sensor", "sensor": "motion"})

    def read_all_sensors(self) -> Optional[Dict]:
        return self.send_and_wait({"cmd": "read_all"})

    def actuate_relay(self, channel: int, state: str) -> Optional[Dict]:
        """Control relay (on/off)."""
        return self.send_and_wait({
            "cmd": "actuate",
            "device": "relay",
            "channel": channel,
            "state": state,
        })

    def actuate_led(self, led_id: int, state: str, color: str = "white") -> Optional[Dict]:
        """Control LED."""
        return self.send_and_wait({
            "cmd": "actuate",
            "device": "led",
            "led_id": led_id,
            "state": state,
            "color": color,
        })

    def read_all_sensors(self) -> Optional[Dict]:
        return self.send_and_wait({"cmd": "read_all"})

    def get_status(self) -> Optional[Dict]:
        """Get Arduino system status."""
        return self.send_and_wait({"cmd": "status"})

    def close(self) -> None:
        """Close connection."""
        self.disconnect()