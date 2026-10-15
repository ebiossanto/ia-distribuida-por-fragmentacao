"""Testes do ToolGateway com hardware REAL/FALSE: caminho real vs simulado.

Cobre os defeitos corrigidos na integracao hardware:
- acesso por dict no SensorAdapter (reading["value"], nao reading.value)
- chamadas SINCRONAS ao ArduinoInterface (sem await em dict)
- connect() lazy via _ensure_arduino()
- resposta honesta ok:false da placa NAO vira dado simulado
- _read_system_status com fontes reais (Arduino + telefone) e placeholders
  so quando nenhuma fonte respondeu
"""

import pytest

from ncap_brain.cells.tools import ToolGateway, ToolResult


class FakeArduino:
    """Interface sincrona compativel com ArduinoInterface."""

    def __init__(self, connected=True, status=None, temperature=None,
                 led=None, relay=None, connect_result=True):
        self.connected = connected
        self.connect_result = connect_result
        self.connect_calls = 0
        self._status = status
        self._temperature = temperature
        self._led = led
        self._relay = relay

    def is_connected(self):
        return self.connected

    def connect(self):
        self.connect_calls += 1
        if self.connect_result:
            self.connected = True
        return self.connected

    def get_status(self):
        return self._status

    def read_temperature(self):
        return self._temperature

    def actuate_led(self, led_id, state, color="white"):
        return self._led

    def actuate_relay(self, channel, state):
        return self._relay


class FakePhone:
    def __init__(self, status):
        self._status = status

    def get_status(self):
        return self._status


class FakeSensorAdapter:
    """SensorAdapter: assincrono, retorna DICT."""

    def __init__(self, reading=None, raises=False):
        self._reading = reading
        self._raises = raises

    async def read_sensor(self, sensor_type, target_scope="laboratory"):
        if self._raises:
            raise RuntimeError("adapter quebrado")
        return self._reading


BOARD_OK = {"ok": True, "uptime_ms": 1234, "free_ram": 1541, "vcc_mv": 5185,
            "led_pin": 13, "led_state": "off"}
PHONE_OK = {"simulated": False,
            "device": {"model": "motorola one macro", "android": "10", "uptime_s": 14443.83},
            "battery": {"sensor_id": "phone_battery", "level": 63, "voltage_mv": 4065,
                        "temperature_c": 26.6, "unit": "C"}}


class TestSensorPaths:
    @pytest.mark.asyncio
    async def test_no_hardware_is_simulated_and_marked(self):
        gw = ToolGateway()
        result = await gw.execute("READ_TEMPERATURE", {})
        assert result.success is True
        assert result.output["simulated"] is True
        assert "temperature" in result.output

    @pytest.mark.asyncio
    async def test_sensor_adapter_dict_access(self):
        """Regressao: SensorAdapter retorna dict; codigo antigo usava .value."""
        adapter = FakeSensorAdapter(reading={"value": 27.4, "unit": "C"})
        gw = ToolGateway(sensor_adapter=adapter)
        result = await gw.execute("READ_TEMPERATURE", {})
        assert result.success is True
        assert result.output["temperature"] == 27.4
        assert result.output["unit"] == "C"
        assert result.output["simulated"] is False
        assert result.output["source"] == "sensor_adapter"

    @pytest.mark.asyncio
    async def test_sensor_adapter_exception_falls_to_simulated(self):
        gw = ToolGateway(sensor_adapter=FakeSensorAdapter(raises=True))
        result = await gw.execute("READ_HUMIDITY", {})
        assert result.success is True
        assert result.output["simulated"] is True

    @pytest.mark.asyncio
    async def test_arduino_no_sensor_is_honest_failure(self):
        """Placa real respondeu ok:false -> NAO mascara com simulado."""
        arduino = FakeArduino(temperature={"ok": False, "sensor": "temperature",
                                           "error": "no sensor on this board"})
        gw = ToolGateway(arduino_interface=arduino)
        result = await gw.execute("READ_TEMPERATURE", {})
        assert result.success is False
        assert result.output["simulated"] is False
        assert "no sensor" in result.error

    @pytest.mark.asyncio
    async def test_arduino_with_sensor_returns_real_value(self):
        """Firmware hipotetico com sensor: valor real e marcado nao-simulado."""
        arduino = FakeArduino(temperature={"ok": True, "value": 31.2, "unit": "C"})
        gw = ToolGateway(arduino_interface=arduino)
        result = await gw.execute("READ_TEMPERATURE", {})
        assert result.success is True
        assert result.output["temperature"] == 31.2
        assert result.output["simulated"] is False
        assert result.output["source"] == "arduino"

    @pytest.mark.asyncio
    async def test_ensure_arduino_lazy_connect(self):
        """Placa desconectada: _ensure_arduino chama connect() sob demanda."""
        arduino = FakeArduino(connected=False, temperature={"ok": True, "value": 22.0})
        gw = ToolGateway(arduino_interface=arduino)
        assert arduino.connect_calls == 0
        result = await gw.execute("READ_TEMPERATURE", {})
        assert arduino.connect_calls == 1
        assert result.output["temperature"] == 22.0

    @pytest.mark.asyncio
    async def test_arduino_connect_failure_falls_to_simulated(self):
        arduino = FakeArduino(connected=False, connect_result=False)
        gw = ToolGateway(arduino_interface=arduino)
        result = await gw.execute("READ_TEMPERATURE", {})
        assert result.success is True
        assert result.output["simulated"] is True


class TestActuation:
    @pytest.mark.asyncio
    async def test_led_real_success_confirms_pin_state(self):
        arduino = FakeArduino(led={"ok": True, "device": "led", "led_id": 1,
                                   "pin": 13, "state": "on", "pin_state": "HIGH"})
        gw = ToolGateway(arduino_interface=arduino)
        result = await gw.execute("ACTUATE_LED", {"state": "on"})
        assert result.success is True
        assert result.output["executed"] is True
        assert result.output["simulated"] is False
        assert result.output["pin"] == 13
        assert result.output["pin_state"] == "HIGH"

    @pytest.mark.asyncio
    async def test_led_board_refusal_is_failure_not_simulated(self):
        arduino = FakeArduino(led={"ok": False, "device": "led",
                                   "error": "no such actuator on this board"})
        gw = ToolGateway(arduino_interface=arduino)
        result = await gw.execute("ACTUATE_LED", {"state": "on"})
        assert result.success is False
        assert result.output["simulated"] is False
        assert result.output["executed"] is False

    @pytest.mark.asyncio
    async def test_led_without_hardware_is_simulated(self):
        gw = ToolGateway()
        result = await gw.execute("ACTUATE_LED", {"state": "on"})
        assert result.success is True
        assert result.output["simulated"] is True

    @pytest.mark.asyncio
    async def test_relay_board_refusal_is_failure(self):
        arduino = FakeArduino(relay={"ok": False, "device": "relay",
                                     "error": "no such actuator on this board"})
        gw = ToolGateway(arduino_interface=arduino)
        result = await gw.execute("ACTUATE_RELAY", {"state": "on", "channel": 1})
        assert result.success is False
        assert result.output["simulated"] is False

    @pytest.mark.asyncio
    async def test_relay_without_hardware_is_simulated(self):
        gw = ToolGateway()
        result = await gw.execute("ACTUATE_RELAY", {"state": "on"})
        assert result.success is True
        assert result.output["simulated"] is True


class TestSystemStatus:
    @pytest.mark.asyncio
    async def test_real_sources_arduino_and_phone(self):
        gw = ToolGateway(arduino_interface=FakeArduino(status=BOARD_OK),
                         phone_bridge=FakePhone(PHONE_OK))
        result = await gw.execute("READ_SYSTEM_STATUS", {})
        assert result.success is True
        out = result.output
        assert out["simulated"] is False
        assert out["real_sources"] == 2
        assert out["arduino"]["vcc_mv"] == 5185
        assert out["arduino"]["free_ram_bytes"] == 1541
        assert out["arduino"]["uptime_ms"] == 1234
        assert out["phone"]["battery"]["level"] == 63
        # placeholders simulados NAO podem aparecer quando ha fonte real
        assert "cpu_usage" not in out

    @pytest.mark.asyncio
    async def test_no_sources_marks_simulated(self):
        gw = ToolGateway()
        result = await gw.execute("READ_SYSTEM_STATUS", {})
        out = result.output
        assert out["simulated"] is True
        assert out["real_sources"] == 0
        assert "simulados" in out["note"]
        assert "cpu_usage" in out

    @pytest.mark.asyncio
    async def test_broken_phone_ignored(self):
        class Boom:
            def get_status(self):
                raise RuntimeError("adb sumiu")

        gw = ToolGateway(phone_bridge=Boom())
        result = await gw.execute("READ_SYSTEM_STATUS", {})
        assert result.output["simulated"] is True
        assert "phone" not in result.output

    @pytest.mark.asyncio
    async def test_arduino_status_not_ok_not_counted(self):
        gw = ToolGateway(arduino_interface=FakeArduino(status={"ok": False, "error": "x"}))
        result = await gw.execute("READ_SYSTEM_STATUS", {})
        assert result.output["real_sources"] == 0
        assert "arduino" not in result.output


class TestEvidence:
    @pytest.mark.asyncio
    async def test_evidence_captures_real_board_output(self):
        gw = ToolGateway(arduino_interface=FakeArduino(status=BOARD_OK))
        result = await gw.execute("READ_SYSTEM_STATUS", {})
        ev = gw.create_evidence("READ_SYSTEM_STATUS", result.output, task_id="t1")
        assert ev["capability"] == "READ_SYSTEM_STATUS"
        assert len(ev["digest"]) == 64
        assert ev["output"]["arduino"]["vcc_mv"] == 5185
