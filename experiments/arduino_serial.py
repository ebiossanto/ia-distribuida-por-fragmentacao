#!/usr/bin/env python
"""Experimento: Leitura serial do Arduino (versão simplificada).

Lê dados da porta COM4 (Arduino Uno) e publica como mensagem de sistema.
"""
import json
import os
import sys
import time

import serial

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
            timeout=1,
        )
        print("  Conexão estabelecida!\n")

        frame_count = 0
        start_time = time.time()

        while not shutdown_requested:
            # Tenta ler dados disponíveis
            try:
                if ser.in_waiting > 0:
                    dados = ser.read(ser.in_waiting)
                    if dados:
                        frame_count += 1
                        now = time.time()
                        elapsed = now - start_time

                        # Tenta decodificar como texto
                        try:
                            texto = dados.decode("utf-8").strip()
                        except UnicodeDecodeError:
                            texto = dados.hex()

                        # Simplesmente imprime o que leu
                        print(f"[{elapsed:5.1f}s] Frame {frame_count:4d}: {texto[:60]}")
            except Exception as e:
                print(f"Erro na leitura: {e}")

            time.sleep(0.05)

        elapsed_total = time.time() - start_time
        print(f"\n=== Experimento finalizado ===")
        print(f"Tempo total: {elapsed_total:.1f}s")
        print(f"Frames processados: {frame_count}")
        print(f"Média: {frame_count/elapsed_total:.2f} frames/s")
        ser.close()
        print("  Porta serial fechada")


if __name__ == "__main__":
    main()