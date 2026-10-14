"""Integração do Arduino ao sistema de células distribuídas.

Este módulo conecta o ArduinoInterface (hardware) ao sistema NCAP de células.
Recebe dados do Arduino via callback e publica no sistema de células
como eventos de sensor.

Uso:
    from ncap_p0.hardware.integration import ArduinoCellIntegration
    integration = ArduinoCellIntegration(port="COM4", baudrate=9600)
    integration.start()
    # ... sistema rodando ...
    integration.stop()
"""

from __future__ import annotations

import json
import os
import sys
import time
from typing import Any, Callable, Optional

# Import do interface de hardware
try:
    from .arduino_interface import ArduinoInterface
except ImportError:
    # Fallback se módulo não estiver disponível
    ArduinoInterface = None


class ArduinoCellIntegration:
    """Integra o Arduino ao sistema de células distribuídas.

    Recebe dados de sensor via callback do ArduinoInterface e
    os transforma em eventos que o sistema de células pode consumir.
    """

    def __init__(
        self,
        port: str = "COM4",
        baudrate: int = 9600,
        poll_interval: float = 0.05,
        on_sensor_data: Optional[Callable[[dict[str, Any]], None]] = None,
        on_error: Optional[Callable[[str], None]] = None,
    ) -> None:
        if ArduinoInterface is None:
            raise RuntimeError("ArduinoInterface não disponível. Verifique ncap_p0.hardware.arduino_interface")

        self.port = port
        self.baudrate = baudrate
        self.poll_interval = poll_interval
        self.on_sensor_data = on_sensor_data or self._default_sensor_handler
        self.on_error = on_error or self._default_error_handler
        
        self._arduino = ArduinoInterface(
            port=port,
            baudrate=baudrate,
            poll_interval=poll_interval,
            on_data=self._process_arduino_data,
            on_error=self._handle_arduino_error,
        )
        self._running = False
        self._sensor_count = 0
        self._start_time = 0.0

    def _default_sensor_handler(self, data: dict[str, Any]) -> None:
        """Handler padrão: imprime o dado do sensor."""
        try:
            txt = json.dumps(data, ensure_ascii=False)[:120]
            print(f"  [SENSOR] {txt}")
        except Exception:
            print(f"  [SENSOR] {data}")

    def _default_error_handler(self, error: str) -> None:
        print(f"  [SENSOR ERRO] {error[:80]}")

    def _handle_arduino_error(self, error: str) -> None:
        """Trata erros do ArduinoInterface."""
        self.on_error(error)

    def _process_arduino_data(self, data: dict[str, Any]) -> None:
        """Processa dados recebidos do ArduinoInterface.

        Converte para formato padrão do sistema de células:
        - sensor_id: identificador do sensor
        - value: valor da leitura
        - unit: unidade de medida
        - timestamp: timestamp da leitura
        - frame: número do frame
        - status: status da leitura
        """
        # Se já é JSON do Arduino, usar como está
        if "sensor_id" in data and "value" in data:
            sensor_data = {
                "sensor_id": data.get("sensor_id", "unknown"),
                "value": data.get("value"),
                "unit": data.get("unit", "C"),
                "timestamp": data.get("timestamp", time.time()),
                "frame": data.get("frame", 0),
                "status": data.get("status", "ok"),
                "_source": "arduino",
            }
            self._sensor_count += 1
            self.on_sensor_data(sensor_data)
            return

        # Se é dado raw do Arduino (não JSON)
        if data.get("type") == "raw":
            # Tenta interpretar como temperatura simples
            try:
                raw_text = data.get("raw_text", "")
                if "sensor_temp:" in raw_text:
                    value_str = raw_text.split("sensor_temp:")[1].strip()
                    value = int(value_str)
                    sensor_data = {
                        "sensor_id": "sensor_temp",
                        "value": value,
                        "unit": "adc",
                        "timestamp": time.time(),
                        "frame": 0,
                        "status": "ok",
                        "_source": "arduino",
                    }
                    self._sensor_count += 1
                    self.on_sensor_data(sensor_data)
            except Exception:
                pass
            return

        # Dados genéricos: tenta extrair valor numérico
        try:
            for key, value in data.items():
                if isinstance(value, (int, float)) and key not in ("_frame", "_elapsed", "timestamp", "frame"):
                    sensor_data = {
                        "sensor_id": key,
                        "value": value,
                        "unit": data.get("unit", ""),
                        "timestamp": time.time(),
                        "frame": data.get("frame", data.get("_frame", 0)),
                        "status": "ok",
                        "_source": "arduino",
                    }
                    self._sensor_count += 1
                    self.on_sensor_data(sensor_data)
                    break
        except Exception:
            pass

    def start(self) -> None:
        """Inicia a integração."""
        if self._running:
            print("⚠️ Integração já está rodando.")
            return

        self._running = True
        self._start_time = time.time()
        self._arduino.start()

    def stop(self) -> None:
        """Para a integração."""
        self._running = False
        self._arduino.stop()
        
        elapsed_total = time.time() - self._start_time
        print(f"  📊 Integração: {self._sensor_count} sensores em {elapsed_total:.1f}s")

    def get_stats(self) -> dict[str, Any]:
        """Retorna estatísticas da integração."""
        return {
            "running": self._running,
            "sensor_count": self._sensor_count,
            "uptime": time.time() - self._start_time,
            "port": self.port,
            "baudrate": self.baudrate,
        }


def main() -> None:
    """Teste rápido da integração."""
    print("=== Arduino Cell Integration - Teste ===")
    
    def sensor_handler(data):
        print(f"  📡 Sensor: {data.get('sensor_id')} = {data.get('value')} {data.get('unit')}")
    
    integration = ArduinoCellIntegration(
        port=os.environ.get("ARDUINO_PORT", "COM4"),
        baudrate=int(os.environ.get("ARDUINO_BAUDRATE", "9600")),
    )
    integration.on_sensor_data = sensor_handler
    integration.start()


if __name__ == "__main__":
    import os
    import signal
    import json
    from ncap_p0.hardware.arduino_interface import ArduinoInterface
    
    # Ensure signal handler for clean shutdown
    def signal_handler(signum, frame):
        sys.exit(0)
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    main()