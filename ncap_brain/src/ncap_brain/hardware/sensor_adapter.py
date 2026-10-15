"""Sensor Adapter - reads sensor data from Arduino/hardware."""

from __future__ import annotations

import asyncio
import json
import os
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

import serial


@dataclass
class SensorReading:
    sensor_id: str
    value: float
    unit: str
    timestamp: datetime = None
    status: str = "ok"
    
    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.utcnow()


class SensorAdapter:
    """Reads sensor data from Arduino serial interface."""

    def __init__(
        self,
        port: str = "COM4",
        baudrate: int = 9600,
        timeout: float = 1.0,
        read_interval: float = 0.5,
    ):
        self.port = port
        self.baudrate = baudrate
        self.timeout = timeout
        self.read_interval = read_interval
        
        self._ser: Optional[serial.Serial] = None
        self._running = False
        self._read_task = None
        self._callbacks: Dict[str, List[Callable]] = {}
        self._latest_readings: Dict[str, Dict] = {}
        self._buffer = ""

    async def start(self) -> None:
        """Start the serial connection and reading loop."""
        try:
            self._ser = serial.serial_for_url(
                self.port,
                baudrate=self.baudrate,
                timeout=self.timeout,
            )
            self._running = True
            # Start reading loop in background
            asyncio.create_task(self._read_loop())
        except Exception as e:
            raise ConnectionError(f"Failed to connect to {self.port}: {e}")

    async def stop(self) -> None:
        """Stop the serial connection."""
        self._running = False
        if self._ser and self._ser.is_open:
            self._ser.close()

    async def _read_loop(self) -> None:
        """Background task to read serial data."""
        while True:
            try:
                if self._ser and self._ser.is_open and self._ser.in_waiting > 0:
                    data = self._ser.read(self._ser.in_waiting).decode("utf-8", errors="ignore")
                    self._buffer += data
                    self._process_buffer()
            except Exception as e:
                print(f"Serial read error: {e}")
            
            await asyncio.sleep(0.05)

    def _process_buffer(self) -> None:
        """Process buffered serial data looking for complete JSON messages."""
        while "\n" in self._buffer:
            line, self._buffer = self._buffer.split("\n", 1)
            line = line.strip()
            if not line:
                continue
            
            try:
                data = json.loads(line)
                if isinstance(data, dict) and "sensor_id" in data:
                    sensor_id = data.get("sensor_id")
                    self._latest_readings[sensor_id] = data
                    self._notify_callbacks(sensor_id, data)
            except json.JSONDecodeError:
                pass  # Ignore non-JSON lines

    def _notify_callbacks(self, sensor_id: str, data: Dict) -> None:
        for callback in self._callbacks.get(data.get("sensor_id", ""), []):
            try:
                callback(data)
            except Exception:
                pass

    def register_callback(self, sensor_id: str, callback: callable) -> None:
        """Register a callback for sensor readings."""
        if sensor_id not in self._callbacks:
            self._callbacks[sensor_id] = []
        self._callbacks[sensor_id].append(callback)

    async def read_sensor(self, sensor_type: str, target_scope: str = "laboratory") -> Optional[Dict]:
        """Read a specific sensor type."""
        # Map sensor types to sensor IDs
        sensor_map = {
            "temperature": "sensor_temp",
            "humidity": "sensor_humidity",
            "light": "sensor_light",
            "pressure": "sensor_pressure",
            "proximity": "sensor_proximity",
            "motion": "sensor_motion",
        }
        
        sensor_id = sensor_map.get(sensor_type.lower())
        if not sensor_id:
            return None
        
        # Check for recent reading
        if sensor_id in self._latest_readings:
            data = self._latest_readings[sensor_id]
            return {
                "value": data.get("value", 0),
                "unit": data.get("unit", ""),
                "timestamp": datetime.utcnow().isoformat(),
                "status": "ok",
            }
        
        return None

    def get_latest_reading(self, sensor_id: str) -> Optional[Dict]:
        """Get the latest reading for a sensor."""
        return self._latest_readings.get(sensor_id)

    def register_callback(self, sensor_id: str, callback) -> None:
        """Register a callback for sensor updates."""
        if sensor_id not in self._callbacks:
            self._callbacks[sensor_id] = []
        self._callbacks[sensor_id].append(callback)

    def get_available_sensors(self) -> List[str]:
        """Get list of available sensor IDs."""
        return list(self._latest_readings.keys())

    def close(self) -> None:
        """Close the serial connection."""
        import asyncio
        asyncio.create_task(self.stop())