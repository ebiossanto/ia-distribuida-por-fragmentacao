"""Arduino Cell Integration for ncap_brain.

This module provides the ArduinoCellIntegration class which bridges
the Arduino serial interface with the NCAP cell system.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional

from ncap_p0.organization import OrganismRegistryReplica, RegistryEvent, RegistryPolicy, utc_now, _iso


@dataclass
class ArduinoCellIntegration:
    """Integrates Arduino serial communication with NCAP cell system."""

    arduino: 'ArduinoInterface'
    organism: 'OrganismRegistryReplica'
    baudrate: int = 9600

    def __post_init__(self):
        if not self.arduino.is_connected():
            self.arduino.connect()

    def sync_with_organism(self) -> dict:
        """Synchronize Arduino data with organism registry."""
        # Request all sensor data
        data = self.arduino.read_all_sensors()
        if not data:
            return {"success": False, "error": "No data from Arduino"}

        # Process each sensor reading
        results = {}
        for sensor_id, reading in data.items():
            if isinstance(reading, dict) and "value" in reading:
                # Emit sensor observed event
                event = self._create_sensor_event(reading)
                self._emit_to_organism(reading)
                results[sensor_id] = reading

        return {"success": True, "readings": results}

    def _create_sensor_event(self, reading: dict) -> dict:
        """Create a sensor observation event."""
        return {
            "event_type": "SENSOR_OBSERVED",
            "timestamp": datetime.utcnow().isoformat(),
            "sensor_id": reading.get("sensor_id", "unknown"),
            "value": reading.get("value"),
            "unit": reading.get("unit", ""),
        }

    def _emit_to_organism(self, reading: dict) -> None:
        """Emit sensor reading to organism (placeholder)."""
        pass

    def send_command(self, command: dict) -> bool:
        """Send a command to the Arduino."""
        return self.arduino.send_command(command)

    def read_sensor(self, sensor_type: str) -> dict:
        """Read a specific sensor."""
        method_map = {
            "temperature": self.arduino.read_temperature,
            "humidity": self.arduino.read_humidity,
            "light": self.arduino.read_light,
            "pressure": self.arduino.read_pressure,
            "proximity": self.arduino.read_proximity,
            "motion": self.arduino.read_motion,
        }
        if sensor_type in method_map:
            return method_map[sensor_type]()
        return None

    def close(self) -> None:
        """Close the Arduino connection."""
        pass


# For backward compatibility
ArduinoCellIntegration = ArduinoCellIntegration