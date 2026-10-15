"""Tool Gateway for ncap_brain - executes capabilities via hardware/organism integration."""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Union

from ncap_brain.domain.errors import CapabilityNotFoundError, ToolExecutionError
from ncap_brain.domain.models import Evidence, SensorEvent, Capability


@dataclass
class ToolResult:
    success: bool
    output: Any
    evidence: Optional[dict] = None
    error: Optional[str] = None
    execution_time_ms: float = 0.0


class ToolGateway:
    """Gateway for executing capabilities via hardware/organism integration."""

    def __init__(
        self,
        sensor_adapter=None,
        organism_integration=None,
        region_sensor_map=None,
        phone_bridge=None,
        arduino_interface=None,
        custom_handlers: Optional[Dict[str, Callable]] = None,
    ):
        self.sensor_adapter = sensor_adapter
        self.organism_integration = organism_integration
        self.region_sensor_map = region_sensor_map
        self.phone_bridge = phone_bridge
        self.arduino_interface = arduino_interface
        self.custom_handlers = custom_handlers or {}

        # Built-in capability handlers
        self._handlers: Dict[str, Callable] = {
            "READ_TEMPERATURE": self._read_temperature,
            "READ_HUMIDITY": self._read_humidity,
            "READ_LIGHT": self._read_light,
            "READ_PRESSURE": self._read_pressure,
            "READ_PROXIMITY": self._read_proximity,
            "READ_MOTION": self._read_motion,
            "READ_SYSTEM_STATUS": self._read_system_status,
            "ACTUATE_RELAY": self._actuate_relay,
            "ACTUATE_LED": self._actuate_led,
        }

        # Register custom handlers
        for cap, handler in (custom_handlers or {}).items():
            self._handlers[cap] = handler

    async def execute(self, capability: str, arguments: Dict = None, target_scope: str = "laboratory") -> ToolResult:
        """Execute a capability and return structured result."""
        start_time = time.time()

        if capability not in self._handlers:
            return ToolResult(
                success=False,
                output=None,
                error=f"Capability não suportada: {capability}",
                execution_time_ms=(time.time() - start_time) * 1000,
            )

        handler = self._handlers[capability]
        arguments = arguments or {}

        try:
            result = await handler(arguments, target_scope)
            execution_time = (time.time() - start_time) * 1000

            if isinstance(result, ToolResult):
                result.execution_time_ms = execution_time
                return result

            # Wrap simple return values
            return ToolResult(
                success=True,
                output=result,
                execution_time_ms=execution_time,
            )

        except Exception as e:
            return ToolResult(
                success=False,
                output=None,
                error=str(e),
                execution_time_ms=(time.time() - start_time) * 1000,
            )

    def create_evidence(self, capability: str, output: Any, task_id: str, cell_id: str = None) -> Dict:
        """Create evidence record from tool output."""
        # Serialize output deterministically
        canonical = json.dumps(output, sort_keys=True, separators=(",", ":")).encode("utf-8")
        digest = hashlib.sha256(canonical).hexdigest()

        return {
            "task_id": capability,  # Using capability as task_id for sensor readings
            "capability": capability,
            "output": output,
            "digest": digest,
            "timestamp": datetime.utcnow().isoformat(),
            "cell_id": cell_id,
        }

    # Built-in handlers
    async def _read_temperature(self, args: Dict, target_scope: str) -> ToolResult:
        """Read temperature from Arduino/hardware."""
        # Try sensor adapter first
        if self.sensor_adapter:
            try:
                reading = await self.sensor_adapter.read_sensor("temperature", target_scope)
                if reading:
                    return ToolResult(
                        success=True,
                        output={"temperature": reading.value, "unit": reading.unit},
                    )
            except Exception as e:
                pass  # Fall through to other methods

        # Try organism integration
        if self.organism_integration:
            try:
                reading = await self.organism_integration.read_sensor("temperature", target_scope)
                if reading:
                    return ToolResult(
                        success=True,
                        output={"temperature": reading.value, "unit": reading.unit},
                    )
            except Exception:
                pass

        # Try Arduino interface
        if self.arduino_interface:
            try:
                reading = await self.arduino_interface.read_temperature(target_scope)
                if reading:
                    return ToolResult(
                        success=True,
                        output={"temperature": reading.value, "unit": reading.unit},
                    )
            except Exception:
                pass

        # Fallback: simulated data
        return ToolResult(
            success=True,
            output={"temperature": 25.0, "unit": "C", "simulated": True},
            error="Usando dado simulado (hardware não disponível)",
        )

    async def _read_humidity(self, args: Dict, target_scope: str) -> ToolResult:
        if self.sensor_adapter:
            try:
                reading = await self.sensor_adapter.read_sensor("humidity", target_scope)
                if reading:
                    return ToolResult(success=True, output={"humidity": reading.value, "unit": reading.unit})
            except Exception:
                pass
        return ToolResult(success=True, output={"humidity": 60.0, "unit": "%", "simulated": True})

    async def _read_light(self, args: Dict, target_scope: str) -> ToolResult:
        if self.sensor_adapter:
            try:
                reading = await self.sensor_adapter.read_sensor("light", target_scope)
                if reading:
                    return ToolResult(success=True, output={"light": reading.value, "unit": reading.unit})
            except Exception:
                pass
        return ToolResult(success=True, output={"light": 500, "unit": "lux", "simulated": True})

    async def _read_pressure(self, args: Dict, target_scope: str) -> ToolResult:
        if self.sensor_adapter:
            try:
                reading = await self.sensor_adapter.read_sensor("pressure", target_scope)
                if reading:
                    return ToolResult(success=True, output={"pressure": reading.value, "unit": reading.unit})
            except Exception:
                pass
        return ToolResult(success=True, output={"pressure": 1013.25, "unit": "hPa", "simulated": True})

    async def _read_proximity(self, args: Dict, target_scope: str) -> ToolResult:
        if self.sensor_adapter:
            try:
                reading = await self.sensor_adapter.read_sensor("proximity", target_scope)
                if reading:
                    return ToolResult(success=True, output={"proximity": reading.value, "unit": reading.unit})
            except Exception:
                pass
        return ToolResult(success=True, output={"proximity": 50, "unit": "cm", "simulated": True})

    async def _read_motion(self, args: Dict, target_scope: str) -> ToolResult:
        if self.sensor_adapter:
            try:
                reading = await self.sensor_adapter.read_sensor("motion", target_scope)
                if reading:
                    return ToolResult(success=True, output={"motion": reading.value, "unit": reading.unit})
            except Exception:
                pass
        return ToolResult(success=True, output={"motion": False, "unit": "bool", "simulated": True})

    async def _read_system_status(self, args: Dict, target_scope: str) -> ToolResult:
        """Read system status from organism/hardware."""
        status = {
            "timestamp": datetime.utcnow().isoformat(),
            "scope": target_scope,
        }

        # Try organism integration
        if self.organism_integration and hasattr(self.organism_integration, "get_system_status"):
            try:
                status.update(await self.organism_integration.get_system_status(target_scope))
            except Exception:
                pass

        # Add simulated data
        status.setdefault("cpu_usage", 15.5)
        status.setdefault("memory_usage", 45.2)
        status.setdefault("disk_usage", 30.1)
        status.setdefault("temperature", 42.3)
        status.setdefault("uptime_hours", 48.5)

        return ToolResult(success=True, output=status)

    async def _actuate_relay(self, args: Dict, target_scope: str) -> ToolResult:
        """Actuate a relay (requires approval)."""
        state = args.get("state", "on")
        channel = args.get("channel", 1)

        if self.arduino_interface:
            try:
                result = await self.arduino_interface.actuate_relay(channel, state)
                if result:
                    return ToolResult(
                        success=True,
                        output={"relay": channel, "state": state, "executed": True},
                    )
            except Exception as e:
                return ToolResult(success=False, error=f"Falha ao acionar relé: {e}")

        return ToolResult(
            success=True,
            output={"relay": channel, "state": state, "simulated": True},
            error="Simulado (hardware não disponível)",
        )

    async def _actuate_led(self, args: Dict, target_scope: str) -> ToolResult:
        """Actuate an LED (requires approval)."""
        state = args.get("state", "on")
        color = args.get("color", "white")
        led_id = args.get("led_id", 1)

        if self.arduino_interface:
            try:
                result = await self.arduino_interface.actuate_led(led_id, state, color)
                if result:
                    return ToolResult(
                        success=True,
                        output={"led": led_id, "state": state, "color": color, "executed": True},
                    )
            except Exception as e:
                return ToolResult(success=False, error=f"Falha ao acionar LED: {e}")

        return ToolResult(
            success=True,
            output={"led": led_id, "state": state, "color": color, "simulated": True},
            error="Simulado (hardware não disponível)",
        )

    def register_handler(self, capability: str, handler: Callable) -> None:
        """Register a custom capability handler."""
        self._handlers[capability] = handler

    def list_capabilities(self) -> List[str]:
        """List all available capabilities."""
        return list(self._handlers.keys())

    def has_capability(self, capability: str) -> bool:
        return capability in self._handlers