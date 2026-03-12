#!/usr/bin/env python3
import signal
import argparse
import asyncio
import threading
import time
from typing import List
from datetime import datetime

from pymodbus.client import ModbusTcpClient

from src.core.config import settings
from src.services.api_requests import (
    post_args_to_api,
    post_batch_data_to_api,
    post_stop_reading
)

from src.models.schemas import (
    DeviceConfig
)

from src.workers.monitoring_worker import device_worker
from src.services.collector import (
    load_yaml_map,
    args_device_constructor,
    log_device_startup,
    GREEN,
    YELLOW,
    RED,
    RESET,
    BOLD
)


# Excepción personalizada
class GracefulExit(Exception):
    pass

# 2. Creamos una función que "lanza" la excepción cuando llega la señal
def signal_handler(signum, frame):
    print(f"Recibida señal de parada ({signum}). Cerrando ensayo...")
    raise GracefulExit()

# 3. Registramos SIGTERM (la que envía pkill) y SIGINT (Ctrl+C)
signal.signal(signal.SIGTERM, signal_handler)
signal.signal(signal.SIGINT, signal_handler)

def obtener_tus_args():
    # 1. Argument Parser configuration
    parser = argparse.ArgumentParser(
    description='MastroPoll - Custom Modbus TCP Tool'
    )

    # Renamed slave to device_id as requested
    parser.add_argument('-a', '--device_id', type=int, default=1, help='Modbus Unit ID / Device ID')
    parser.add_argument('-r', '--register', type=int, default=0, help='Starting register address')
    parser.add_argument('-c', '--count', type=int, default=1, help='Number of registers to read')
    parser.add_argument('-t', '--type', type=int, choices=[3, 4], default=4, help='Function code: 3=Holding, 4=Input')
    parser.add_argument('-s', '--scale', type=float, default=1, help='Scale factor (multiplier)')
    parser.add_argument('--signed', action='store_true', help='Interpret registers as signed 16-bit')
    parser.add_argument('--float', action='store_true', help='Interpret 32-bit registers as IEEE 754 Float')
    parser.add_argument('-b', '--bits', type=int, choices=[16, 32], default=16,
                    help='Word len: 16 (2 bytes), 32 (4 bytes)')
    parser.add_argument('--swap-words', action='store_true',
                        help='Swap register order before combining (Endianness Swap)')
    parser.add_argument('-i', '--interval', type=float, default=0, help='Refresh interval in seconds (0 for single shot)')
    parser.add_argument('-f', '--formula', type=str, help='Formula to apply, use "x" as variable. Ej: "(x-32767.5)/32767.5*150"')

    parser.add_argument('-m', '--map', type=str, nargs='+',
                        help='List of YAML files (e.g. -m file1.yaml file2.yaml)')

    parser.add_argument('--min', type=float, help='Minimum expected value (Yellow alert)')
    parser.add_argument('--max', type=float, help='Maximum expected value (Red alert)')
    parser.add_argument('--no-color', action='store_true', help='Disable colors')
    parser.add_argument('-o', '--output', type=str,
                        help='CSV filename to save the results (e.g., sensor_log.csv)')
    parser.add_argument('--api-tag', type=str, help='Collection Tag')
    parser.add_argument('ip', type=str, nargs='?', help='Target device IP address (not required if --map is used)')

    args = parser.parse_args()
    if not args.map and not args.ip:
        parser.error("Debe proporcionar una IP o un archivo --map")
    if args.map and args.ip:
        print("⚠️  Advertencia: Se ha proporcionado IP y --map. La IP manual será ignorada.")
    return args


async def main(args):
    mapping = []

    #1 Construye objetos pydantic si hay ficheros yaml o de los args.
    if args.map:
        mapping = load_yaml_map(args.map)

    else:
        args_mapping = vars(args)
        mapping = args_device_constructor(args_mapping)

    threads = []

    for dev in mapping:
        if args.api_tag:
            try:
                await post_args_to_api(dev, args)
            except Exception as e:
                print(f"❌ Error crítico de API: {e}")

        log_device_startup(dev)
        # Creamos un hilo para cada dispositivo
        # daemon=True permite que los hilos mueran si el programa principal se cierra (Ctrl+C)
        t = threading.Thread(target=device_worker, args=(dev, args,), name=dev.reference, daemon=True)
        t.start()
        threads.append(t)

    print(f"✅ Se han lanzado {len(threads)} hilos de monitoreo.")

    # Mantener el programa principal vivo
    try:
        while True:
            alive_threads = [t for t in threads if t.is_alive()]

            if not alive_threads:
                print("\n🏁 Todos los hilos han finalizado su tarea. Cerrando programa...")
                break # Salimos del bucle principal

            time.sleep(1) # Pausa para no saturar la CPU del MainThread

    except (KeyboardInterrupt, GracefulExit):
        # Solicita a la API cerrar el registro config_id con end_date
        print("\n🛑 Deteniendo monitorización y notificando a la API...")

    finally:
        # Los hilos al ser daemon=True morirán al salir de este proceso
        if args.api_tag:
            try:
                await post_stop_reading(args.api_tag)
                print("📝 Registro de fin de ensayo enviado a la API.")
            except Exception as e:
                print(f"⚠️ No se pudo notificar el fin a la API: {e}")
        print("👋 Ensayo finalizado.")


if __name__ == "__main__":
    try:
        args = obtener_tus_args()
        asyncio.run(main(args))
    except Exception as e:
            print(f"❌ Error fatal en el arranque: {e}")
