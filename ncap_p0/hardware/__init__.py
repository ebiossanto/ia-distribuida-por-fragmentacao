"""Hardware integration modules."""

from .arduino_interface import ArduinoInterface
from .integration import ArduinoCellIntegration
from .sensor_adapter import SensorAdapter
from .phone_bridge import PhoneBridge
from .discovery import MDNSDiscovery, DiscoveredService
from .organism_integration import OrganismHardwareIntegration
from .region_sensor_map import RegionSensorMap, SensorRegionMapping, create_default_region_sensor_map

__all__ = [
    "ArduinoInterface",
    "ArduinoCellIntegration",
    "SensorAdapter",
    "PhoneBridge",
    "MDNSDiscovery",
    "DiscoveredService",
    "OrganismHardwareIntegration",
    "RegionSensorMap",
    "SensorRegionMapping",
    "create_default_region_sensor_map",
]