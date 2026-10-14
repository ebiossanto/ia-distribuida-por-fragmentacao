"""Hardware integration modules."""

from .arduino_interface import ArduinoInterface
from .integration import ArduinoCellIntegration
from .sensor_adapter import SensorAdapter
from .phone_bridge import PhoneBridge
from .discovery import MDNSDiscovery, DiscoveredService

__all__ = [
    "ArduinoInterface",
    "ArduinoCellIntegration",
    "SensorAdapter",
    "PhoneBridge",
    "MDNSDiscovery",
    "DiscoveredService",
]