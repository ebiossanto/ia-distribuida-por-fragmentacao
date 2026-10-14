#!/usr/bin/env python
"""Simulated Arduino experiment - generates synthetic sensor data.

This experiment simulates an Arduino sending sensor data over serial.
It's used for development and testing until real hardware data is available.

The synthetic data includes:
- sensor_id: identifier of the sensor
- value: sensor reading (integer)
- timestamp: time of reading
- status: status flag
"""
import json
import os
import sys
import time
import signal

import serial

# Configurações da porta serial (simulada)
SERIAL_PORT = "COM4"
SERIAL_BAUDRATE = 9600

# Dados sintéticos do sensor
sensor_id = "sensor_temp"
base_value = 25.0  # valor base em °C
variance = 2.0     # variação máxima

shutdown_requested = False


def signal_handler(signum, frame):
    global shutdown_requested
    shutdown_requested = True


def generate_synthetic_data(frame_count):
    """Gera dados sintéticos do sensor."""
    import random
    # Simula variação natural do temperatura
    value = base_value + random.uniform(-variance, variance)
    value = round(value, 1)
    
    return {
        "sensor_id": sensor_id,
        "value": value,
        "unit": "C",
        "timestamp": time.time(),
        "frame": frame_count,
        "status": "ok"
    }


def main() -> None:
    global shutdown_requested

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    print(f"=== Experimento Arduino (Simulado) ===")
    print(f"  Porta: {SERIAL_PORT} @ {SERIAL_BAUDRATE} baud (simulado)")
    print(f"  Sensor: {sensor_id}")
    print(f"  Ctrl+C para parar\n")

    frame_count = 0
    start_time = time.time()

    try:
        while not shutdown_requested:
            # Simula dados do Arduino a cada 500ms
            time.sleep(0.5)
            
            if shutdown_requested:
                break
            
            frame_count += 1
            data = generate_synthetic_data(frame_count)
            
            now = time.time()
            elapsed = now - start_time
            
            # Imprime no formato do experimento real
            print(
                f"[{elapsed:6.1f}s] Frame {frame_count:4d}: "
                f"{json.dumps(data, ensure_ascii=False)[:80]}"
            )
            
    except KeyboardInterrupt:
        print("\n  Interrompido pelo usuário")
    
    elapsed_total = time.time() - start_time
    print(f"\n=== Experimento finalizado ===")
    print(f"Tempo total: {elapsed_total:.1f}s")
    print(f"Frames simulados: {frame_count}")
    print(f"Intervalo: {elapsed_total/frame_count:.2f}s por frame")
    print(f"Valor médio do sensor: {base_value:.1f}°C")


if __name__ == "__main__":
    main()