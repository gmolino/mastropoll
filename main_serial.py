import sys
import os
import time
import argparse
from typing import List
import yaml
import asyncio
import struct
import serial  # Importa pyserial
from datetime import datetime

from src.services.collector import write_to_csv
from src.models.serial_schema import (
    RegisterModel, DeviceModel, ConfigModel, 
    get_device_by_node_id,
    get_register_by_channel
)

from src.services.api_requests import (
    post_batch_data_to_api,
    post_args_to_api
)


# --- Función para iniciar la recolección de datos ---

csv_columns = ['Time', 'Reference', 'Item', 'Value']

async def start_sensor_data_acquisition(uart_port: str, devices: List[DeviceModel], args):
    """
    Abre el puerto serie común y comienza a recolectar/procesar las tramas
    utilizando el mapa de sensores provisto.
    """
    print(f"[*] Configurando comunicación serie en: {uart_port}")

    # Configuración estándar del puerto serie (ajusta baudrate, timeout, etc., según tus sensores)
    serial_params = {
        "port": uart_port,
        "baudrate": 9600,
        "bytesize": serial.EIGHTBITS,
        "parity": serial.PARITY_NONE,
        "stopbits": serial.STOPBITS_ONE,
        "timeout": 1.0  # Evita que el hilo se bloquee indefinidamente si no hay datos
    }

    try:
        # Abrimos el puerto de forma segura
        with serial.Serial(**serial_params) as ser:
            print(f"[+] Puerto {uart_port} abierto con éxito. Iniciando bucle de lectura...")
            
            while True:
                if ser.in_waiting > 0:
                    raw_data = ser.read_until(b'\n') 
                    if raw_data:
                        await procesar_trama(raw_data, devices, args)

                time.sleep(0.1)

    except serial.SerialException as e:
        print(f"[-] Error crítico al acceder al puerto serie {uart_port}: {e}")
    except KeyboardInterrupt:
        print("\n[*] Deteniendo la recolección de datos por el usuario.")


async def procesar_trama(frame: bytes, devices: List[DeviceModel], args):
    """
    Bytes crudos utilizando la metadata de los registros
    """
    try:
        sync, dev_id, num_params, ts = struct.unpack_all_but_payload = struct.unpack('>BBBI', frame[:7])
    except Exception as e:
        print(f"Unpacked Error: {e}")
        return
    
    device_requested = get_device_by_node_id(devices, dev_id)
    print(sync, dev_id, num_params, ts)

    # 2. Desempaquetar sensores (dinámico según num_params)
    # Cada sensor 'h' son 2 bytes
    payload_size = num_params * 2
    offset_fin = 7 + payload_size
    payload_bytes = frame[7:offset_fin]

    # Creamos el formato dinámico para los sensores (ej: '>h' para 1 sensor)
    sensors_format = '>' + ('h' * num_params)
    try:
        sensors_values = struct.unpack(sensors_format, payload_bytes)
    except Exception as e:
        print(f"Unpacked Error: {e}")
        return

    # 3. Desempaquetar final: B (crc), B (end_char)
    # Nota: El código Arduino usa u8 para CRC, por eso usamos 'B'
    try:
        crc, end_char = struct.unpack('>BB', frame[offset_fin:offset_fin+2])
    except Exception as e:
        print(f"Unpacked Error: {e}")
        return

    if end_char == ord('\n'):
        print(f"Nodo ID: {dev_id}")
        print(f"Sensors: {sensors_values}")
        print(f"CRC Recibido: {hex(crc)}")

        batch_data = []

        for index, value in enumerate(sensors_values):
            channel_requested = get_register_by_channel(device_requested.registers, index)
            value = channel_requested.scale * value
            print(f"{channel_requested.item}: {value} {channel_requested.unit}") # Revertimos los decimales

            # Insert register in csv file
            if args.output:
                timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                write_to_csv(args.output, [timestamp, device_requested.reference, channel_requested.item, value], csv_columns)

            if value is not None:
                batch_data.append((dev_id, channel_requested.item, value))

        if args.api_tag:
            print(f"{batch_data}")
            try:
                await post_batch_data_to_api(args.api_tag, batch_data)
            except Exception as e:
                print(f"❌ Error crítico de API: {e}")


def obtener_tus_args():
    parser = argparse.ArgumentParser(
        description="Procesador CSV serial.")
    parser.add_argument('-m', '--map', type=str, help='YAML map file (e.g. -m file.yaml)')
    parser.add_argument('--api-tag', type=str, help='Collection Tag')
    parser.add_argument('-o', '--output', type=str, help='CSV filename to save the results (e.g., sensor_log.csv)')
    args = parser.parse_args()
    return args

# --- Orquestador Principal ---

async def main(args):

    if not os.path.exists(args.map):
        print(f"Error: No se encuentra {args.map}")
        sys.exit(1)

    try:
        # 1. Cargar el archivo YAML completo
        with open(args.map, 'r', encoding='utf-8') as map:
            yaml_data = yaml.safe_load(map)
            config = ConfigModel(**yaml_data)

        # 2. Extraer los dos parámetros requeridos
        port: str = config.uartport
        devices: List[DeviceModel] = config.devices

        for root_config in devices:
            if args.api_tag:
                try:
                    await post_args_to_api(root_config, args)
                except Exception as e:
                    print(f"❌ Error crítico de API: {e}")

        # 3. Lanzar la función de lectura continua
        start_sensor_data_acquisition(uart_port=port, devices=devices, args=args)

    except Exception as e:
        print(f"No se pudo iniciar el servicio: {e}")


if __name__ == "__main__":
    try:
        args = obtener_tus_args()
        asyncio.run(main(args))
    except Exception as e:
            print(f"❌ Fatal startup error: {e}")
