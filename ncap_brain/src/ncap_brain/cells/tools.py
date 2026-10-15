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

    # ------------------------------------------------------------------
    # Helpers de hardware real
    # ------------------------------------------------------------------

    def _ensure_arduino(self) -> bool:
        """Conecta o Arduino sob demanda; True quando ha placa respondendo."""
        if not self.arduino_interface:
            return False
        try:
            if self.arduino_interface.is_connected():
                return True
            if hasattr(self.arduino_interface, "connect"):
                return bool(self.arduino_interface.connect())
        except Exception:
            return False
        return False

    @staticmethod
    def _reading_parts(reading) -> tuple:
        """Normaliza leitura (dict do SensorAdapter ou objeto antigo) em (valor, unidade)."""
        if isinstance(reading, dict):
            return reading.get("value"), reading.get("unit")
        return getattr(reading, "value", None), getattr(reading, "unit", None)

    async def _read_sensor_capability(
        self,
        target_scope: str,
        key: str,
        unit: str,
        simulated_value: Any,
        arduino_reader: Optional[str] = None,
    ) -> ToolResult:
        """Cadeia honesta de leitura: adapter -> organism -> Arduino real -> simulado.

        Se o Arduino REAL respondeu `ok:false`, a leitura e negativa REAL:
        retorna falha em vez de mascarar com dado simulado.
        """
        if self.sensor_adapter:
            try:
                reading = await self.sensor_adapter.read_sensor(key, target_scope)
                value, r_unit = self._reading_parts(reading)
                if reading and value is not None:
                    return ToolResult(
                        success=True,
                        output={key: value, "unit": r_unit or unit, "simulated": False, "source": "sensor_adapter"},
                    )
            except Exception:
                pass

        if self.organism_integration:
            try:
                reading = await self.organism_integration.read_sensor(key, target_scope)
                value, r_unit = self._reading_parts(reading)
                if reading and value is not None:
                    return ToolResult(
                        success=True,
                        output={key: value, "unit": r_unit or unit, "simulated": False, "source": "organism"},
                    )
            except Exception:
                pass

        # Arduino real: chamadas SINCRONAS (interface e bloqueante por protocolo).
        if arduino_reader and self._ensure_arduino():
            resp = None
            try:
                resp = getattr(self.arduino_interface, arduino_reader)()
            except Exception as e:
                return ToolResult(success=False, error=f"Sem resposta do Arduino: {e}")
            if isinstance(resp, dict):
                if resp.get("ok"):
                    value = resp.get(key, resp.get("value"))
                    if value is not None:
                        return ToolResult(
                            success=True,
                            output={key: value, "unit": unit, "simulated": False, "source": "arduino"},
                        )
                else:
                    # Hardware presente e explicitou ausencia do sensor: e real.
                    return ToolResult(
                        success=False,
                        output={key: None, "unit": unit, "simulated": False, "source": "arduino", "board": resp},
                        error=f"Placa real respondeu sem este sensor: {resp.get('error', 'ok:false')}",
                    )

        return ToolResult(
            success=True,
            output={key: simulated_value, "unit": unit, "simulated": True},
            error="Usando dado simulado (hardware não disponível)",
        )

    # Built-in handlers
    async def _read_temperature(self, args: Dict, target_scope: str) -> ToolResult:
        """Read temperature: adapter -> organism -> Arduino real -> simulado."""
        return await self._read_sensor_capability(
            target_scope, "temperature", "C", 25.0, arduino_reader="read_temperature"
        )

    async def _read_humidity(self, args: Dict, target_scope: str) -> ToolResult:
        return await self._read_sensor_capability(
            target_scope, "humidity", "%", 60.0, arduino_reader="read_humidity"
        )

    async def _read_light(self, args: Dict, target_scope: str) -> ToolResult:
        return await self._read_sensor_capability(
            target_scope, "light", "lux", 500, arduino_reader="read_light"
        )

    async def _read_pressure(self, args: Dict, target_scope: str) -> ToolResult:
        return await self._read_sensor_capability(
            target_scope, "pressure", "hPa", 1013.25, arduino_reader="read_pressure"
        )

    async def _read_proximity(self, args: Dict, target_scope: str) -> ToolResult:
        return await self._read_sensor_capability(
            target_scope, "proximity", "cm", 50, arduino_reader="read_proximity"
        )

    async def _read_motion(self, args: Dict, target_scope: str) -> ToolResult:
        return await self._read_sensor_capability(
            target_scope, "motion", "bool", False, arduino_reader="read_motion"
        )

    async def _read_system_status(self, args: Dict, target_scope: str) -> ToolResult:
        """Status do sistema com fontes REAIS: organism, Arduino e telefone.

        So usa placeholders simulados quando NENHUMA fonte real respondeu,
        e nesse caso marca tudo explicitamente como simulado.
        """
        status: Dict[str, Any] = {
            "timestamp": datetime.utcnow().isoformat(),
            "scope": target_scope,
        }
        real_sources = 0

        # Organism (quando integrado)
        if self.organism_integration and hasattr(self.organism_integration, "get_system_status"):
            try:
                data = await self.organism_integration.get_system_status(target_scope)
                if data:
                    status.update(data)
                    real_sources += 1
            except Exception:
                pass

        # Arduino real: uptime, RAM livre e Vcc medidos na placa
        if self._ensure_arduino():
            resp = None
            try:
                resp = self.arduino_interface.get_status()
            except Exception:
                resp = None
            if isinstance(resp, dict) and resp.get("ok"):
                status["arduino"] = {
                    "simulated": False,
                    "uptime_ms": resp.get("uptime_ms"),
                    "free_ram_bytes": resp.get("free_ram"),
                    "vcc_mv": resp.get("vcc_mv"),
                    "led_pin": resp.get("led_pin"),
                    "led_state": resp.get("led_state"),
                }
                real_sources += 1

        # Telefone real: bateria e identificacao via ADB
        if self.phone_bridge and hasattr(self.phone_bridge, "get_status"):
            phone = None
            try:
                phone = self.phone_bridge.get_status()
            except Exception:
                phone = None
            if isinstance(phone, dict) and phone.get("simulated") is False:
                status["phone"] = phone
                real_sources += 1

        status["real_sources"] = real_sources
        status["simulated"] = real_sources == 0
        if real_sources == 0:
            # Nenhuma fonte real: placeholders SOMENTE como simulado declarado.
            status["note"] = "Nenhuma fonte real disponível; valores abaixo são simulados"
            status["cpu_usage"] = 15.5
            status["memory_usage"] = 45.2
            status["disk_usage"] = 30.1
            status["temperature"] = 42.3
            status["uptime_hours"] = 48.5

        return ToolResult(success=True, output=status)

    async def _actuate_relay(self, args: Dict, target_scope: str) -> ToolResult:
        """Actuate a relay (requires approval)."""
        state = args.get("state", "on")
        channel = args.get("channel", 1)

        if self._ensure_arduino():
            try:
                resp = self.arduino_interface.actuate_relay(channel, state)
            except Exception as e:
                return ToolResult(success=False, error=f"Falha ao acionar relé: {e}")
            if not isinstance(resp, dict):
                return ToolResult(success=False, error="Sem resposta do Arduino")
            if resp.get("ok"):
                return ToolResult(
                    success=True,
                    output={"relay": channel, "state": state, "executed": True, "simulated": False, "board": resp},
                )
            # Placa real presente e recusou/ausencia confirmada: falha honesta.
            return ToolResult(
                success=False,
                output={"relay": channel, "state": state, "executed": False, "simulated": False, "board": resp},
                error=f"Placa real não executou: {resp.get('error', 'ok:false')}",
            )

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

        if self._ensure_arduino():
            try:
                resp = self.arduino_interface.actuate_led(led_id, state, color)
            except Exception as e:
                return ToolResult(success=False, error=f"Falha ao acionar LED: {e}")
            if not isinstance(resp, dict):
                return ToolResult(success=False, error="Sem resposta do Arduino")
            if resp.get("ok"):
                return ToolResult(
                    success=True,
                    output={
                        "led": led_id,
                        "state": state,
                        "color": color,
                        "executed": True,
                        "simulated": False,
                        # confirmacao do pino fisico lida na placa
                        "pin": resp.get("pin"),
                        "pin_state": resp.get("pin_state"),
                    },
                )
            return ToolResult(
                success=False,
                output={"led": led_id, "state": state, "executed": False, "simulated": False, "board": resp},
                error=f"Placa real não executou: {resp.get('error', 'ok:false')}",
            )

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