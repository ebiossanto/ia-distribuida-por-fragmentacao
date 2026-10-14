"""Hardware integration modules."""

from .arduino_interface import ArduinoInterface
from .integration import ArduinoCellIntegration
from .sensor_adapter import SensorAdapter

__all__ = [
    "ArduinoInterface",
    "ArduinoCellIntegration",
    "SensorAdapter",
]