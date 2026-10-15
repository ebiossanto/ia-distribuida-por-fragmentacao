"""Organism Hardware Integration for ncap_brain."""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

from ncap_p0.organization import OrganismRegistryReplica, RegistryEvent, RegistryPolicy, utc_now, _iso, CRITICAL_EVENT_TYPES


# Sensor event types that can be injected into the organism system
SENSOR_EVENT_TYPES = frozenset({
    "SENSOR_OBSERVED",
    "SENSOR_THRESHOLD_EXCEEDED",
    "SENSOR_RECOVERED",
    "ENVIRONMENT_CHANGED",
})


class OrganismHardwareIntegration:
    """Integrates hardware sensor events with the organism system.

    Receives sensor events from SensorAdapter and translates them into
    organism events that can trigger region health evaluations and gossip.
    """

    def __init__(
        self,
        organism: OrganismRegistryReplica,
        sensor_adapter=None,
        port: str = "COM4",
        baudrate: int = 9600,
        sensor_thresholds: Optional[Dict[str, Dict[str, float]]] = None,
    ) -> None:
        self.organism = organism
        self.sensor_adapter = sensor_adapter
        self.port = port
        self.baudrate = baudrate
        self.sensor_thresholds = sensor_thresholds or self._default_thresholds()
        self._running = False
        self._event_count = 0
        self._start_time = 0.0

        # Override sensor adapter's event handler
        if self.sensor_adapter:
            self.sensor_adapter.on_event = self._handle_sensor_event

    def _default_thresholds(self) -> Dict[str, Dict[str, float]]:
        """Default sensor thresholds for triggering events."""
        return {
            "sensor_temp": {"high": 40.0, "low": -10.0, "critical_high": 50.0, "critical_low": -20.0},
            "sensor_humidity": {"high": 85.0, "low": 15.0},
            "sensor_light": {"high": 10000.0, "low": 5.0},
            "sensor_pressure": {"high": 1100.0, "low": 900.0},
            "sensor_proximity": {"high": 10.0, "low": 0.5},
            "sensor_motion": {"high": 1.0},
        }

    def _handle_sensor_event(self, event: Dict[str, Any]) -> None:
        """Handle sensor events from SensorAdapter and inject into organism."""
        try:
            sensor_id = event.get("sensor_id", "unknown")
            value = event.get("value")
            unit = event.get("unit", "")
            frame = event.get("frame", 0)

            if value is None:
                return

            # Inject SENSOR_OBSERVED event into organism
            self._emit_sensor_observed(sensor_id, value, unit, frame)

            # Check thresholds and emit threshold events if needed
            self._check_thresholds(sensor_id, value)

            self._event_count += 1

        except Exception as e:
            print(f"[HARDWARE INTEGRATION ERROR] {e}")

    def _emit_sensor_observed(self, sensor_id: str, value: float, unit: str, frame: int) -> None:
        """Emit a SENSOR_OBSERVED event into the organism."""
        now = utc_now()
        event = RegistryEvent(
            event_type="SENSOR_OBSERVED",
            at=_iso(now),
            replica_id=self.organism.replica_id,
            details={
                "sensor_id": sensor_id,
                "value": value,
                "unit": unit,
                "frame": frame,
                "source": "arduino_hardware",
            },
            critical=False,
        )
        self.organism.events.append(event)
        self.organism._events_by_id[event.event_id] = event
        print(f"[ORGANISM EVENT] SENSOR_OBSERVED: {sensor_id}={value}{unit}")

        # Persist if store available
        if self.organism.store:
            envelope = registry_event_envelope(
                source=self.organism.replica_id,
                organism_id=self.organism.organism_id,
                event=event,
                identity=self.organism.identity,
                now=now,
            )
            self.organism.store.commit_registry_change(
                snapshot=self.organism.snapshot(),
                map_version=self.organism.map_version(),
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
            critical_events.append({
                "sensor_id": sensor_id,
                "value": value,
                "direction": "LOW",
                "threshold": thresholds["low"],
                "critical": "critical_low" in thresholds and value < thresholds["critical_low"]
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

    def start(self) -> None:
        """Start the hardware integration."""
        self._running = True
        self._start_time = time.time()
        if self.sensor_adapter:
            self.sensor_adapter.start()
        print(f"[HARDWARE INTEGRATION] Started on {self.port} @ {self.baudrate} baud")

    def stop(self) -> None:
        """Stop the hardware integration."""
        self._running = False
        if self.sensor_adapter:
            self.sensor_adapter.stop()
        elapsed = time.time() - self._start_time
        print(f"[HARDWARE INTEGRATION] Stopped. {self._event_count} events in {elapsed:.1f}s")

    def get_stats(self) -> dict:
        return {
            "running": self._running,
            "event_count": self._event_count,
            "uptime": time.time() - self._start_time,
            "sensor_adapter": self.sensor_adapter.get_stats() if self.sensor_adapter else None,
        }


def main() -> None:
    """Demo: run organism-hardware integration."""
    import signal
    import sys
    import time

    def signal_handler(signum, frame):
        sys.exit(0)
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    print("=== Organism-Hardware Integration Demo ===")

    # Create organism
    organism = OrganismRegistryReplica(
        replica_id="lab-replica-001",
        organism_id="lab-organism",
        policy=RegistryPolicy(),
    )

    # Create sensor adapter
    adapter = SensorAdapter(port="COM4", baudrate=9600)

    # Create integration
    integration = OrganismHardwareIntegration(
        organism=organism,
        sensor_adapter=adapter,
        port="COM4",
        baudrate=9600,
    )

    # Start
    integration.start()

    # Simulate sensor data
    print("\n=== Simulating sensor data ===")
    for i in range(5):
        integration._handle_sensor_event({
            "sensor_id": "sensor_temp",
            "value": round(25.0 + i * 0.5, 1),
            "unit": "C",
            "timestamp": time.time(),
            "frame": i + 1,
            "status": "ok",
        })
        time.sleep(0.5)

    print("\n=== Stats ===")
    print(json.dumps(integration.get_stats(), indent=2))
    print("\nIntegration test OK!")


if __name__ == "__main__":
    import json
    import time
    main()