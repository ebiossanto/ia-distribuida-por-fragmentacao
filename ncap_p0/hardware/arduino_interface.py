"""Hardware interface for Arduino serial integration.

Provides a bridge between the serial port (Arduino) and the NCAP cell system.
Allows hardware sensor data to be consumed by the distributed cell system.

Usage:
    from ncap_p0.hardware.arduino_interface import ArduinoInterface
    interface = ArduinoInterface(port="COM4", baudrate=9600)
    interface.start()
    # ... run system ...
    interface.stop()
"""

from __future__ import annotations

import json
import os
import signal
import sys
import time
import traceback
from typing import Any, Callable, Optional, Union

import serial

# Default configuration - pode ser overrid via environment ou parâmetros
DEFAULT_PORT = os.environ.get("ARDUINO_PORT", "COM4")
DEFAULT_BAUDRATE = int(os.environ.get("ARDUINO_BAUDRATE", "9600"))
DEFAULT_POLL_INTERVAL = float(os.environ.get("ARDUINO_POLL_INTERVAL", "0.05"))  # seconds
MAX_BUFFER_SIZE = int(os.environ.get("ARDUINO_BUFFER_SIZE", "100"))


class ArduinoInterface:
    """Lê dados da porta serial do Arduino e dispara callbacks.

    O hardware envia linhas de texto (ou bytes) que são
    transformados em eventos que o sistema de células pode consumir.
    """

    def __init__(
        self,
        port: str = DEFAULT_PORT,
        baudrate: int = DEFAULT_BAUDRATE,
        poll_interval: float = DEFAULT_POLL_INTERVAL,
        on_data: Optional[Callable[[dict[str, Any]], None]] = None,
        on_error: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.port = port
        self.baudrate = baudrate
        self.poll_interval = poll_interval
        self.on_data = on_data or self._default_handler
        self.on_error = on_error or self._default_error_handler
        self._ser: Optional[serial.Serial] = None
        self._running = False
        self._frame_count = 0
        self._start_time = time.time()
        self._data_buffer: list[dict[str, Any]] = []
        self._max_buffer_size = MAX_BUFFER_SIZE

        # Logging setup
        self._log_count = 0

    def _default_handler(self, data: dict[str, Any]) -> None:
        """Handler padrão: imprime os dados no console."""
        try:
            txt = json.dumps(data, ensure_ascii=False)[:100]
            print(f"  [Arduino] {txt}")
        except Exception:
            print(f"  [Arduino] {data}")

    def _default_error_handler(self, error: str) -> None:
        print(f"  [Arduino ERRO] {error[:80]}")

    def _is_port_available(self) -> bool:
        """Verifica se a porta serial existe no sistema."""
        try:
            # No Windows, verificamos se o dispositivo existe
            dev_path = f"\\\\.\\{self.port}"
            # Tenta criar a conexão para validar
            test_ser = serial.serial_for_url(self.port, baudrate=1, timeout=0.1)
            test_ser.close()
            return True
        except (serial.SerialException, OSError):
            return False

    def start(self) -> None:
        """Inicia a leitura serial em uma thread separada."""
        if self._running:
            print("⚠️ ArduinoInterface já está rodando.")
            return

        self._running = True
        print(f"🚀 ArduinoInterface iniciado -> {self.port} @ {self.baudrate} baud")

        # Verificar se porta existe antes de tentar abrir
        if not self._is_port_available():
            print(f"⚠️ Aviso: Porta {self.port} pode não estar disponível")
            # Ainda assim tentamos abrir, o usuário pode ter conectado após a verificação
            # ou a porta pode ser criada dinamicamente

        try:
            self._ser = serial.serial_for_url(
                self.port,
                baudrate=self.baudrate,
                timeout=0.5,
            )
            print("  ✅ Porta serial aberta")
        except serial.SerialException as e:
            self._running = False
            self.on_error(f"Não foi possível abrir a porta {self.port}: {e}")
            return

        # Loop de leitura (no mesmo thread por simplicidade deste uso)
        try:
            self._loop()
        except KeyboardInterrupt:
            print("\n  Interrompido pelo usuário")
        finally:
            self.stop()

    def _loop(self) -> None:
        """Loop principal de leitura serial."""
        last_log = time.time()
        buffer_empty_count = 0

        while self._running:
            try:
                if self._ser and self._ser.in_waiting > 0:
                    raw = self._ser.read(self._ser.in_waiting)
                    if raw:
                        self._frame_count += 1
                        now = time.time()
                        elapsed = now - self._start_time

                        # Tenta decodificar e parsear JSON
                        data_ok = False
                        try:
                            texto = raw.decode("utf-8").strip()
                            data = json.loads(texto)
                            if isinstance(data, dict):
                                data_ok = True
                                # Adiciona timestamp e frame
                                data["_timestamp"] = elapsed
                                data["_frame"] = self._frame_count
                                # Chama handler
                                self.on_data(data)
                        
                        except (UnicodeDecodeError, json.JSONDecodeError):
                            # Dados não-JSON: envia como raw
                            self.on_data(
                                {"type": "raw", "raw_hex": raw.hex(), "raw_text": raw.decode("utf-8", errors="replace")[:50]}
                            )

                        # Log a cada segundo
                        if now - last_log > 1.0:
                            try:
                                s = data.get("sensor_id", "unknown") if data_ok else "raw"
                                print(f"[{elapsed:5.1f}s] Arduino: {s}")
                            except Exception:
                                pass
                            last_log = now

                        # Buffer management
                        self._data_buffer.append(data if data_ok else {"type": "raw", "raw_hex": raw.hex()})
                        if len(self._data_buffer) > self._max_buffer_size:
                            self._data_buffer = self._data_buffer[-self._max_buffer_size:]

                        # Controle de taxa: pequeno sleep para não sobrecarregar CPU
                        time.sleep(max(0, self.poll_interval - (time.time() - now)))

                # Se não há dados, pequeno sleep
                elif self._running:
                    time.sleep(self.poll_interval)

            except Exception as e:
                print(f"⚠️ Erro no loop serial: {e}")
                traceback.print_exc()
                # Pequena pausa para recuperar
                time.sleep(self.poll_interval)

    def stop(self) -> None:
        """Para o loop e fecha a porta serial."""
        self._running = False
        if self._ser and self._ser.is_open:
            self._ser.close()
            self._ser = None
        print("  🛑 ArduinoInterface parado")

        # Relatório final
        elapsed_total = time.time() - self._start_time
        print(f"  📊 Relatório: {self._frame_count} frames em {elapsed_total:.1f}s")
        if self._data_buffer:
            print(f"  📊 Dados bufferizados: {len(self._data_buffer)} eventos")

    def send(self, data: dict[str, Any]) -> None:
        """Envia dados de volta para o Arduino (se houver comunicação bidirecional)."""
        if self._ser and self._ser.is_open:
            try:
                mensagem = json.dumps(data, ensure_ascii=False)
                self._ser.write((mensagem + "\n").encode("utf-8"))
                self._ser.flush()
            except Exception as e:
                self.on_error(f"Erro ao enviar para Arduino: {e}")

    def get_buffer(self) -> list[dict[str, Any]]:
        """Retorna o buffer de dados coletados."""
        return self._data_buffer.copy()


# Função de conveniência para uso rápido
def main() -> None:
    """Modo de uso rápido: lê do Arduino e imprime no console."""

    print("=== Arduino Interface - Modo Rapidão ===")
    interface = ArduinoInterface(
        port=os.environ.get("ARDUINO_PORT", "COM4"),
        baudrate=int(os.environ.get("ARDUINO_BAUDRATE", "9600")),
    )

    def handler(data):
        # Aqui poderíamos enviar os dados para o sistema de células
        # Exemplo: cell_system.ingest_sensor_data(data)
        print(f"𓍯 Dados do Arduino: {json.dumps(data, ensure_ascii=False)[:100]}")

    interface.on_data = handler
    interface.start()


if __name__ == "__main__":
    main()