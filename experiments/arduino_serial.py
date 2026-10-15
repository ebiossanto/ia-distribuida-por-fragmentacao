#!/usr/bin/env python
"""Experimento: Leitura serial do Arduino.

Lê dados da porta COM4 (Arduino Uno) e publica como mensagem de sistema.
Isso permite que o sistema distribuído consuma dados de hardware real.

Uso:
    python -m experiments.arduino_serial

O experimento roda até ser interrompido (Ctrl+C). A cada leitura bem-sucedida
do Arduino, imprime um JSON com os dados lidos e o timestamp.
"""
import json
import os
import signal
import sys
import time
import traceback

import serial

# Configurações da porta serial (ajuste se necessário)
SERIAL_PORT = "COM4"
SERIAL_BAUDRATE = 9600
TIMEOUT = 1

shutdown_requested = False


def signal_handler(signum, frame):
    global shutdown_requested
    shutdown_requested = True


def main() -> None:
    global shutdown_requested

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    print(f"=== Arduino Serial Read ===")
    print(f"  Porta: {SERIAL_PORT} @ {SERIAL_BAUDRATE} baud")
    print(f"  Ctrl+C para parar\n")

    try:
        ser = serial.serial_for_url(
            SERIAL_PORT,
            baudrate=SERIAL_BAUDRATE,
            timeout=TIMEOUT,
        )
        print("  Conexão estabelecida!\n")

        frame_count = 0
        start_time = time.time()

        while not shutdown_requested:
            # Tenta ler dados disponíveis
            if ser.in_waiting > 0:
                try:
                    dados = ser.read(ser.in_waiting)
                    if dados:
                        frame_count += 1
                        now = time.time()
                        elapsed = now - start_time

                        # Tenta decodificar como UTF-8, senão usa hex
                        try:
                            texto = dados.decode("utf-8").strip()
                        except UnicodeDecodeError:
                            texto = dados.hex()

                        # Output format: timestamp, frame, dados
                        print(
                            f"[{elapsed:6.1f}s] Frame {frame_count:4d}: {texto[:80]}"
                        )
                except Exception as e:
                    print(f"Erro na leitura: {e}")
                    traceback.print_exc()

            # Pequena pausa para não sobrecarregar a CPU
            time.sleep(0.01)

    except serial.SerialException as e:
        print(f"❌ Erro ao abrir a porta serial: {e}")
        print("   Verifique se:")
        print("   - Arduino está conectado em COM4")
        print("   - Nenhum outro programa está usando a porta")
        print("   - Baudrate está correto")
    except KeyboardInterrupt:
        print("\n  Interrompido pelo usuário")
    finally:
        try:
            ser.close()
            print("  Porta serial fechada")
        except Exception:
            pass

        elapsed_total = time.time() - start_time
        print(f"\n=== Experimento finalizado ===")
        print(f"Tempo total: {elapsed_total:.1f}s")
        print(f"Frames lidos: {frame_count}")
        print(f"Média: {frame_count/elapsed_total:.2f} frames/s")


if __name__ == "__main__":
    main()