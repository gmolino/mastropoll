#!/usr/bin/env python3
import signal
import argparse
import asyncio
import threading
import time
from asyncua import Server

# import logging

# # Configurar el nivel DEBUG para ver todo el tráfico y eventos de asyncua
# logging.basicConfig(level=logging.DEBUG)

# # Opcional: si quieres acotarlo solo a asyncua para no ver ruido de otras librerías
# logger = logging.getLogger("asyncua")
# logger.setLevel(logging.DEBUG)

from src.core.logger import (
    setup_custom_logger
)

from src.services.api_requests import (
    post_args_to_api,
    post_stop_reading
)

from src.workers.monitoring_worker import device_worker
from src.services.collector import (
    load_yaml_map,
    args_device_constructor,
    log_device_startup
)

from src.services.opc_ua_generator import (
    opc_server_worker,
    opc_ua_tree_generator
)

logger = setup_custom_logger("MainMastroPoll")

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
    parser.add_argument('-t', '--type', type=int, choices=[1, 2, 3, 4], default=4,
                        help='Function code: 1=Coil, 2=Discrete, 3=Holding, 4=Input')
    parser.add_argument('-s', '--scale', type=float, default=1, help='Scale factor (multiplier)')
    parser.add_argument('--signed', action='store_true', help='Interpret registers as signed 16-bit')
    parser.add_argument('--float', action='store_true', help='Interpret 32-bit registers as IEEE 754 Float')
    parser.add_argument('-b', '--bits', type=int, choices=[16, 32], default=16,
                        help='Word len: 16 (2 bytes), 32 (4 bytes)')
    parser.add_argument('--swap-words', action='store_true',
                        help='Swap register order before combining (Endianness Swap)')
    parser.add_argument('-i', '--interval', type=float, default=0, help='Refresh interval in seconds (0 for single shot)')
    parser.add_argument('-f', '--formula', type=str,
                        help='Formula to apply, use "x" as variable. Ej: "(x-32767.5)/32767.5*150"')
    parser.add_argument('-m', '--map', type=str, nargs='+',
                        help='List of YAML files (e.g. -m file1.yaml file2.yaml)')
    parser.add_argument('--min', type=float, help='Minimum expected value (Yellow alert)')
    parser.add_argument('--max', type=float, help='Maximum expected value (Red alert)')
    parser.add_argument('--no-color', action='store_true', help='Disable colors')
    parser.add_argument('-o', '--output', type=str,
                        help='CSV filename to save the results (e.g., sensor_log.csv)')
    parser.add_argument('--api-tag', type=str, help='Collection Tag')
    parser.add_argument('--opc-ua', action='store_true', help='Opc-ua server')
    parser.add_argument('ip', type=str, nargs='?', help='Target device IP address (not required if --map is used)')

    args = parser.parse_args()
    if not args.map and not args.ip:
        parser.error("Please provide either an IP or a --map file.")
    if args.map and args.ip:
        logger.error("⚠️ Warning: Both IP and --map provided. Manual IP will be ignored.")
    return args


async def main(args):
    mapping = []
    threads = []

    #1 Construye objetos pydantic si hay ficheros yaml o de los args.
    if args.map:
        mapping = load_yaml_map(args.map)

    else:
        args_mapping = vars(args)
        mapping = args_device_constructor(args_mapping)

    opc_ua_map = {}
    if args.opc_ua:
        # ### CONSTRUYENDO OBJETO OPC-UA ###
        endpoint = "opc.tcp://0.0.0.0:4840/freeopcua/server/"
        uri = "acciona_sensors"
        server = Server()
        await server.init()
        server.set_endpoint(endpoint)
        idx = await server.register_namespace(uri)
        myobj = await server.nodes.objects.add_object(idx, "accionaSensores")

        opc_ua_map= await opc_ua_tree_generator(idx, myobj, mapping)

        # 1. Lanzar el hilo exclusivo del Servidor OPC-UA
        t_server = threading.Thread(
            target=opc_server_worker,
            args=(server, endpoint),
            name="OPCUA_Server_Thread",
            daemon=True
        )
        t_server.start()
        threads.append(t_server)
        time.sleep(1)
        # ### END - OBJETO OPC-UA ###

    for root_config in mapping:
        # Se envía mapping a la API si api_tag
        if args.api_tag:
            try:
                await post_args_to_api(root_config, args)
            except Exception as e:
                logger.error(f"❌ Error crítico de API: {e}")

        for data_compaign in root_config.devices:
            log_device_startup(data_compaign)

            # daemon=True permite que los hilos mueran si el programa principal se cierra (Ctrl+C)
            t = threading.Thread(
                target=device_worker, args=(
                    data_compaign, args, opc_ua_map, root_config.file_name
                ), name=data_compaign.reference, daemon=True)
            t.start()
            threads.append(t)

    logger.info(f"✅ Launched {len(threads)} monitoring threads.")

    # Mantener el programa principal vivo
    try:
        while True:
            alive_threads = [t for t in threads if t.is_alive()]

            if not alive_threads:
                logger.info(f"🏁 All threads have completed their tasks. Closing program...")
                break # Salimos del bucle principal

            time.sleep(1) # Pausa para no saturar la CPU del MainThread

    except (KeyboardInterrupt, GracefulExit):
        # Solicita a la API cerrar el registro config_id con end_date
        logger.info(f"🛑 Stopping monitoring and notifying API...")

    finally:
        # Los hilos al ser daemon=True morirán al salir de este proceso
        if args.api_tag:
            try:
                await post_stop_reading(args.api_tag)
                logger.info("📝 Test completion log sent to API.")
            except Exception as e:
                logger.error(f"⚠️ Failed to notify API of completion: {e}")
        logger.info(f"👋 Test completed.")


if __name__ == "__main__":
    try:
        args = obtener_tus_args()
        asyncio.run(main(args))
    except Exception as e:
            logger.error(f"❌ Fatal startup error: {e}")
