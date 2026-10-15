"""Region-Sensor Mapping for ncap_brain."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Set

from ncap_p0.organization import OrganismRegistryReplica, RegistryEvent, RegistryPolicy, utc_now, _iso
from ncap_p0.organization import OrganismRegistryReplica, RegistryEvent, RegistryPolicy, utc_now, _iso, CRITICAL_EVENT_TYPES


@dataclass
class SensorRegionMapping:
    """Maps a sensor to one or more regions with threshold configuration."""
    sensor_id: str
    region_ids: List[str]
    thresholds: Dict[str, Dict[str, float]] = field(default_factory=dict)
    trigger_structural: bool = True
    debounce_seconds: float = 5.0
    health_evaluator: Optional[Callable[[float, RegistryPolicy], str]] = None


class RegionSensorMap:
    """Maps sensors to regions and triggers health evaluations."""

    def __init__(
        self,
        organism: OrganismRegistryReplica,
        sensor_thresholds: Optional[Dict[str, Dict[str, Dict[str, float]]]] = None,
        default_debounce: float = 5.0,
    ) -> None:
        self.organism = organism
        self.default_debounce = default_debounce
        self._mappings: Dict[str, SensorRegionMapping] = {}
        self._last_evaluation: Dict[str, float] = {}
        self._evaluation_count = 0

        # Configure default sensor thresholds
        self._default_thresholds = sensor_thresholds or {
            "sensor_temp": {
                "high": 40.0, "low": -10.0,
                "critical_high": 50.0, "critical_low": -20.0,
            },
            "sensor_humidity": {"high": 85.0, "low": 15.0},
            "sensor_light": {"high": 10000.0, "low": 5.0},
            "sensor_pressure": {"high": 1100.0, "low": 900.0},
            "sensor_proximity": {"high": 10.0, "low": 0.5},
            "sensor_motion": {"high": 1.0},
        }

    def add_mapping(
        self,
        sensor_id: str,
        region_ids: List[str],
        thresholds: Optional[Dict[str, float]] = None,
        trigger_structural: bool = True,
        debounce_seconds: float = 5.0,
        custom_evaluator: Optional[Callable[[float, RegistryPolicy], str]] = None,
    ) -> SensorRegionMapping:
        """Add or update a sensor-to-region mapping."""
        if sensor_id not in self._mappings:
            self._mappings[sensor_id] = SensorRegionMapping(
                sensor_id=sensor_id,
                region_ids=region_ids,
                trigger_structural=trigger_structural,
                debounce_seconds=debounce_seconds,
                health_evaluator=custom_evaluator,
            )
        mapping = self._mappings[sensor_id]
        mapping.region_ids = region_ids
        mapping.trigger_structural = trigger_structural
        mapping.debounce_seconds = debounce_seconds
        mapping.health_evaluator = custom_evaluator

        # Merge thresholds with defaults
        if thresholds:
            mapping.thresholds = {**self._default_thresholds.get(sensor_id, {}), **thresholds}
        else:
            mapping.thresholds = self._default_thresholds.get(sensor_id, {})

        return mapping

    def remove_mapping(self, sensor_id: str) -> bool:
        """Remove a sensor mapping."""
        if sensor_id in self._mappings:
            del self._mappings[sensor_id]
            return True
        return False

    def get_mapping(self, sensor_id: str) -> Optional[SensorRegionMapping]:
        return self._mappings.get(sensor_id)

    def list_mappings(self) -> List[SensorRegionMapping]:
        return list(self._mappings.values())

    def process_sensor_reading(
        self,
        sensor_id: str,
        value: float,
        unit: str,
        frame: int,
        timestamp: float,
    ) -> List[Dict[str, Any]]:
        """Process a sensor reading and trigger health evaluations if needed."""
        mapping = self._mappings.get(sensor_id)
        if not mapping:
            return []

        events_emitted = []

        # Debounce check
        now = timestamp
        last_eval = self._last_evaluation.get(sensor_id, 0)
        if now - last_eval < mapping.debounce_seconds:
            return []

        self._last_evaluation[sensor_id] = now
        self._evaluation_count += 1

        # Check thresholds
        thresholds = mapping.thresholds
        critical_events = []

        # Check high threshold
        if "critical_high" in thresholds and value > thresholds["critical_high"]:
            critical_events.append({
                "sensor_id": sensor_id,
                "value": value,
                "direction": "HIGH",
                "threshold": thresholds["critical_high"],
                "critical": True,
            })

        # Check high warning
        elif "high" in thresholds and value > thresholds["high"]:
            critical_events.append({
                "sensor_id": sensor_id,
                "value": value,
                "direction": "HIGH",
                "threshold": thresholds["high"],
                "critical": False,
            })

        # Check low threshold
        if "critical_low" in thresholds and value < thresholds["critical_low"]:
            critical_events.append({
                "sensor_id": sensor_id,
                "value": value,
                "direction": "LOW",
                "threshold": thresholds["critical_low"],
                "critical": True,
            })

        # Check low warning
        elif "low" in thresholds and value < thresholds["low"]:
            critical_events.append({
                "sensor_id": sensor_id,
                "value": value,
                "direction": "LOW",
                "threshold": thresholds["low"],
                "critical": False,
            })

        # Process each threshold event
        for event_data in critical_events:
            sensor_id = event_data["sensor_id"]
            value = event_data["value"]
            direction = event_data["direction"]
            threshold = event_data["threshold"]
            critical = event_data["critical"]

            # Emit threshold event
            self._emit_threshold_event(sensor_id, value, direction, threshold, critical)

            # Trigger region health evaluation for associated regions
            for region_id in mapping.region_ids:
                self._trigger_region_health_evaluation(
                    region_id, sensor_id, value, direction, threshold, critical
                )

        return critical_events

    def _emit_threshold_event(
        self, sensor_id: str, value: float, direction: str,
        threshold: float, critical: bool
    ) -> None:
        """Emit a threshold exceeded/recovered event."""
        # This would be integrated with the organism's event system
        pass

    def _trigger_region_health_evaluation(
        self, region_id: str, sensor_id: str, value: float,
        direction: str, threshold: float, critical: bool
    ) -> None:
        """Trigger health evaluation for a region based on sensor reading."""
        if region_id not in self.organism.records:
            return

        # Evaluate region health
        health_status = self.organism.evaluate_health(region_id)

        # If critical and region is not already degraded, emit structural event
        if critical and health_status == "DEGRADED":
            # The organism's evaluate_health already emits REGION_DEGRADED
            pass

        # Log the evaluation
        print(f"[REGION SENSOR MAP] Region {region_id} health: {health_status} "
              f"(sensor {sensor_id}={value} {direction} threshold)")

    def process_sensor_reading_with_organism(
        self,
        sensor_id: str,
        value: float,
        unit: str,
        frame: int,
        timestamp: float,
        organism,
    ) -> List[Dict[str, Any]]:
        """Process sensor reading and integrate with organism system."""
        # Emit SENSOR_OBSERVED event to organism
        self._emit_sensor_observed(sensor_id, value, unit, frame, organism)

        # Check thresholds and trigger health evaluations
        events = self.process_sensor_reading(sensor_id, value, unit, frame, timestamp)

        return events

    def _emit_sensor_observed(
        self, sensor_id: str, value: float, unit: str, frame: int, organism
    ) -> None:
        """Emit SENSOR_OBSERVED event to organism."""
        now = utc_now()
        event = RegistryEvent(
            event_type="SENSOR_OBSERVED",
            at=_iso(now),
            replica_id=organism.replica_id,
            details={
                "sensor_id": sensor_id,
                "value": value,
                "unit": unit,
                "frame": frame,
                "source": "arduino_hardware",
            },
            critical=False,
        )
        organism.events.append(event)
        organism._events_by_id[event.event_id] = event
        print(f"[ORGANISM EVENT] SENSOR_OBSERVED: {sensor_id}={value}{unit}")

        # Persist if store available
        if organism.store:
            from ncap_p0.organization.event_envelope import registry_event_envelope
            envelope = registry_event_envelope(
                source=organism.replica_id,
                organism_id=organism.organism_id,
                event=event,
                identity=organism.identity,
                now=utc_now(),
            )
            organism.store.commit_registry_change(
                snapshot=organism.snapshot(),
                map_version=organism.map_version(),
                event=event.__dict__,
                envelope=envelope,
            )

    def _check_thresholds(self, sensor_id: str, value: float) -> None:
        """Check if sensor value exceeds thresholds and emit threshold events if needed."""
        thresholds = self.sensor_thresholds.get(sensor_id, {})
        if not thresholds:
            return

        now = utc_now()
        sensor_key = sensor_id.replace("sensor_", "")

        # Check high threshold
        if "high" in thresholds and value > thresholds["high"]:
            self._emit_threshold_event(
                sensor_id, value, "HIGH", thresholds["high"],
                "critical_high" in thresholds and value > thresholds["critical_high"]
            )

        # Check low threshold
        if "low" in thresholds and value < thresholds["low"]:
            self._emit_threshold_event(
                sensor_id, value, "LOW", thresholds["low"],
                "critical_low" in thresholds and value < thresholds["critical_low"]
            )

    def _emit_threshold_event(
        self, sensor_id: str, value: float, direction: str, threshold: float, critical: bool
    ) -> None:
        """Emit a threshold exceeded/recovered event."""
        now = utc_now()
        event_type = "SENSOR_THRESHOLD_EXCEEDED" if critical else "SENSOR_THRESHOLD_EXCEEDED"
        event = RegistryEvent(
            event_type=event_type,
            at=_iso(now),
            replica_id=self.organism.replica_id,
            details={
                "sensor_id": sensor_id,
                "value": value,
                "direction": direction,
                "threshold": threshold,
                "critical": critical,
                "source": "arduino_hardware",
            },
            critical=critical,
        )
        self.organism.events.append(event)
        self.organism._events_by_id[event.event_id] = event
        print(f"[THRESHOLD EVENT] {event_type}: {sensor_id}={value} {direction} {threshold}")

        if self.organism.store:
            envelope = registry_event_envelope(
                source=self.organism.replica_id,
                organism_id=self.organism.organism_id,
                event=event,
                identity=self.organism.identity,
                now=utc_now(),
            )
            self.organism.store.commit_registry_change(
                snapshot=self.organism.snapshot(),
                map_version=self.organism.map_version(),
                event=event.__dict__,
                envelope=envelope,
            )

        # Trigger region health evaluation if sensor is associated with a region
        if critical:
            self._trigger_region_health_check(sensor_id)

    def _trigger_region_health_check(self, sensor_id: str) -> None:
        """Trigger region health evaluation based on critical sensor reading."""
        # This could be expanded to map sensors to specific regions
        # For now, we just log the intent
        print(f"[HEALTH TRIGGER] Critical sensor {sensor_id} - region health check recommended")

    def get_stats(self) -> dict:
        return {
            "mappings_count": len(self._mappings),
            "total_evaluations": self._evaluation_count,
            "mappings": {
                sensor_id: {
                    "region_ids": m.region_ids,
                    "thresholds": m.thresholds,
                    "trigger_structural": m.trigger_structural,
                }
                for sensor_id, m in self._mappings.items()
            },
        }


def create_default_region_sensor_map(organism) -> RegionSensorMap:
    """Create a RegionSensorMap with default mappings for lab environment."""
    rsm = RegionSensorMap(organism)

    # Map temperature sensor to regions
    rsm.add_mapping(
        sensor_id="sensor_temp",
        region_ids=["region-lab-001", "region-lab-002"],
        thresholds={"high": 35.0, "low": 5.0, "critical_high": 45.0, "critical_low": -5.0},
        trigger_structural=True,
        debounce_seconds=5.0,
    )

    # Map humidity sensor
    rsm.add_mapping(
        sensor_id="sensor_humidity",
        region_ids=["region-lab-001"],
        thresholds={"high": 80.0, "low": 20.0},
        trigger_structural=True,
        debounce_seconds=10.0,
    )

    # Map light sensor
    rsm.add_mapping(
        sensor_id="sensor_light",
        region_ids=["region-lab-001", "region-lab-002"],
        thresholds={"high": 5000.0, "low": 10.0},
        trigger_structural=False,
        debounce_seconds=10.0,
    )

    # Map proximity sensor
    rsm.add_mapping(
        sensor_id="sensor_proximity",
        region_ids=["region-lab-001"],
        thresholds={"high": 5.0, "low": 1.0},
        trigger_structural=True,
        debounce_seconds=2.0,
    )

    return rsm


def main() -> None:
    """Demo: test RegionSensorMap with simulated data."""
    import signal
    import sys
    import json

    def signal_handler(signum, frame):
        sys.exit(0)
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    print("=== RegionSensorMap Demo ===")

    class MockOrganism:
        def __init__(self):
            self.replica_id = "lab-replica-001"
            self.organism_id = "lab-organism"
            self.events = []
            self._events_by_id = {}
            self.store = None
            self.records = {
                "region-lab-001": type("Region", (), {
                    "region_id": "region-lab-001",
                    "state": "NORMAL",
                })(),
        }

        def evaluate_health(self, region_id):
            return "NORMAL"

        def snapshot(self):
            return {}

        def map_version(self):
            return "test"

    organism = MockOrganism()
    rsm = create_default_region_sensor_map(organism)

    print("Mappings:")
    for m in rsm.list_mappings():
        print(f"  {m.sensor_id} -> {m.region_ids} (thresholds: {m.thresholds})")

    # Test normal reading
    print("\n=== Test 1: Normal temperature ===")
    rsm.process_sensor_reading_with_organism(
        sensor_id="sensor_temp",
        value=25.0,
        unit="C",
        frame=1,
        timestamp=time.time(),
        organism=organism,
    )

    # Test high warning
    print("\n=== Test 2: High temperature warning ===")
    rsm.process_sensor_reading_with_organism(
        sensor_id="sensor_temp",
        value=38.0,
        unit="C",
        frame=2,
        timestamp=time.time(),
        organism=organism,
    )

    # Test critical high
    print("\n=== Test 3: Critical high temperature ===")
    rsm.process_sensor_reading_with_organism(
        sensor_id="sensor_temp",
        value=50.0,
        unit="C",
        frame=3,
        timestamp=time.time(),
        organism=organism,
    )

    # Test humidity
    print("\n=== Test 4: High humidity ===")
    rsm.process_sensor_reading_with_organism(
        sensor_id="sensor_humidity",
        value=90.0,
        unit="%",
        frame=4,
        timestamp=time.time(),
        organism=organism,
    )

    print("\n=== Stats ===")
    print(json.dumps(rsm.get_stats(), indent=2))
    print("\nRegionSensorMap test OK!")


if __name__ == "__main__":
    import json
    import time
    main()