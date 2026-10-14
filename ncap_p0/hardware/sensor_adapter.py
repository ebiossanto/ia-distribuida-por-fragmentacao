"""Sensor adapter: bridges Arduino hardware to the NCAP cell system.

This module converts Arduino sensor readings into NCAP organism events
that can be processed by the cell system (regions, groups, registry).

Architecture:
    Arduino (COM4) -> ArduinoInterface -> ArduinoCellIntegration
                                      -> SensorAdapter -> Organism/Region/Cell

The adapter:
1. Receives sensor data from ArduinoCellIntegration
2. Converts to NCAP sensor event format
3. Publishes to organism registry / region events
4. Can trigger cell inference / region adaptation
"""

from __future__ import annotations

import json
import os
import time
from typing import Any, Callable, Optional

from ncap_p0.hardware.integration import ArduinoCellIntegration


class SensorAdapter:
    """Adapts Arduino sensor data to NCAP cell system events.

    Converts raw sensor readings into structured events that can be
    processed by the organism registry, regions, and cells.
    """

    # Sensor type mapping to NCAP event types
    SENSOR_EVENT_MAP = {
        "sensor_temp": "ENVIRONMENT_TEMPERATURE",
        "sensor_humidity": "ENVIRONMENT_HUMIDITY",
        "sensor_light": "ENVIRONMENT_LIGHT",
        "sensor_pressure": "ENVIRONMENT_PRESSURE",
        "sensor_motion": "ENVIRONMENT_MOTION",
        "sensor_proximity": "ENVIRONMENT_PROXIMITY",
    }

    def __init__(
        self,
        port: str = "COM4",
        baudrate: int = 9600,
        on_event: Optional[Callable[[dict], None]] = None,
        on_error: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.port = port
        self.baudrate = baudrate
        self.on_event = on_event or self._default_event_handler
        self.on_error = on_error or (lambda e: print(f"[SENSOR ADAPTER ERROR] {e}"))

        # Initialize the hardware integration
        self.integration = ArduinoCellIntegration(
            port=port,
            baudrate=baudrate,
            on_sensor_data=self._handle_sensor_data,
            on_error=self._handle_integration_error,
        )
        self._running = False
        self._event_count = 0
        self._start_time = 0.0

    def _default_event_handler(self, event: dict) -> None:
        """Default event handler: logs the event."""
        try:
            print(f"[SENSOR EVENT] {json.dumps(event, ensure_ascii=False)[:120]}")
        except Exception:
            print(f"[SENSOR EVENT] {event}")

    def _handle_integration_error(self, error: str) -> None:
        self.on_error(f"Integration error: {error}")

    def _handle_sensor_data(self, sensor_data: dict) -> None:
        """Process sensor data from Arduino integration.

        Converts to NCAP event format and publishes.
        """
        try:
            sensor_id = sensor_data.get("sensor_id", "unknown")
            value = sensor_data.get("value")
            unit = sensor_data.get("unit", "")
            timestamp = sensor_data.get("timestamp", time.time())
            frame = sensor_data.get("frame", 0)
            status = sensor_data.get("status", "ok")

            if value is None:
                return

            # Map sensor to NCAP event type
            event_type = self.SENSOR_EVENT_MAP.get(sensor_id, "SENSOR_READING")

            # Build NCAP event
            event = {
                "event_type": event_type,
                "source": "arduino_hardware",
                "sensor_id": sensor_id,
                "value": value,
                "unit": unit,
                "timestamp": timestamp,
                "frame": frame,
                "status": status,
                "metadata": {
                    "source": "arduino_hardware",
                    "port": "COM4",
                    "baudrate": 9600,
                },
            }

            self._event_count += 1
            self.on_event(event)

        except Exception as e:
            self.on_error(f"Error processing sensor data: {e}")

    def start(self) -> None:
        """Start the sensor adapter."""
        self._running = True
        self._start_time = time.time()
        self.integration.start()
        print(f"[SENSOR ADAPTER] Started on {self.port} @ {self.baudrate} baud")

    def stop(self) -> None:
        """Stop the sensor adapter."""
        self._running = False
        self.integration.stop()
        elapsed = time.time() - self._start_time
        print(f"[SENSOR ADAPTER] Stopped. {self._event_count} events in {elapsed:.1f}s")

    def get_stats(self) -> dict:
        """Return adapter statistics."""
        return {
            "running": self._running,
            "event_count": self._event_count,
            "uptime": time.time() - self._start_time,
            "integration": self.integration.get_stats(),
        }


def main() -> None:
    """Demo: run sensor adapter with simulated data."""
    import signal
    import sys

    def signal_handler(signum, frame):
        sys.exit(0)
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    print("=== Sensor Adapter Demo ===")
    adapter = SensorAdapter(port="COM4", baudrate=9600)

    def event_handler(event):
        print(f"[EVENT] {event['event_type']}: {event['sensor_id']}={event['value']}{event['unit']}")

    adapter.on_event = event_handler
    adapter.start()


if __name__ == "__main__":
    import json
    import time
    main()