"""Hardware integration modules for ncap_brain."""

from .sensor_adapter import SensorAdapter
from .arduino_interface import ArduinoInterface
from .phone_bridge import PhoneBridge
from .discovery import MDNSDiscovery, DiscoveredService
from .organism_integration import OrganismHardwareIntegration
from .region_sensor_map import RegionSensorMap, SensorRegionMapping, create_default_region_sensor_map
from .integration import ArduinoCellIntegration

__all__ = [
    "SensorAdapter",
    "ArduinoInterface",
    "PhoneBridge",
    "MDNSDiscovery",
    "DiscoveredService",
    "OrganismHardwareIntegration",
    "RegionSensorMap",
    "SensorRegionMapping",
    "create_default_region_sensor_map",
    "ArduinoCellIntegration",
]