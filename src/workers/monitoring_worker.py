#!/usr/bin/env python3
import asyncio
import datetime
import threading
import time
from typing import List
from asyncua import ua
from datetime import datetime, timezone

from pymodbus.client import ModbusTcpClient

from src.core.logger import setup_custom_logger
from src.core.config import settings

from src.models.schemas import (
    DataCompaign
)

from src.services.api_requests import (
    post_batch_data_to_api
)

from src.services.opc_ua_generator import (
    write_batch
)

from src.services.collector import (
    get_color_value,
    write_to_csv,
    apply_custom_formula,
    combine_32bit,
    combine_32bit_float,
    signed_16bit_to_float,
    GREEN,
    YELLOW,
    RED,
    RESET,
    BOLD
)

logger = setup_custom_logger("Monitoring")

MODBUS_PREFIXES = {
    1: 0,      # Coils (Salidas/Bits lectura-escritura)
    2: 10000,  # Discrete Inputs (Entradas digitales solo lectura)
    3: 40000,  # Holding Registers (Configuración)
    4: 30000   # Input Registers (Datos analógicos/ADC)
}

# Semáforo para limitar, por ejemplo, a 5 peticiones simultáneas totales en el sistema
MAX_CONCURRENT_REQUESTS = 5
network_semaphore = threading.Semaphore(MAX_CONCURRENT_REQUESTS)

# O un Lock por Gateway para no saturar un dispositivo específico
gateway_locks = {}


async def async_post_logic(device, data):
    """Encapsula la lógica asíncrona"""
    await post_batch_data_to_api(device.api_tag, data)


def device_worker(device: DataCompaign, args, opc_ua_map, file_name: str):
    logger.info(f"[THREAD] Iniciando hilo para {device.reference} ({device.gateway})")

    # Aseguramos un Lock para esta IP específica para no colapsar el hardware
    if device.gateway not in gateway_locks:
        gateway_locks[device.gateway] = threading.Lock()

    lock = gateway_locks[device.gateway]

    # 2. Client configuration
    client = ModbusTcpClient(device.gateway, port=502)
    logger.info(f"Connecting to {device.gateway}...")

    # Creamos un bucle de eventos específico para este hilo
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    try:
        while True:
            try:
                with network_semaphore, lock:

                    if not client.is_socket_open():
                        if not client.connect():
                            raise ConnectionError(f"No route to host {device.gateway}")

                    for register in device.registers:
                        base_prefix = MODBUS_PREFIXES.get(register.type, 40000)
                        # 3. Reading logic based on type (-t)
                        if register.type == 1:
                            # Function 01: Read Coils (Digital Outputs/Status)
                            result = client.read_coils(register.address, count=register.count, device_id=register.device_id)
                        elif register.type == 2:
                            # Function 02: Read Discrete Inputs (Digital Inputs)
                            result = client.read_discrete_inputs(register.address, count=register.count, device_id=register.device_id)
                        elif register.type == 4:
                            # Function 04: Read Input Registers (Tus datos de mV actuales)
                            result = client.read_input_registers(register.address, count=register.count, device_id=register.device_id)
                        else:
                            # Function 03: Read Holding Registers (Configuraciones)
                            result = client.read_holding_registers(register.address, count=register.count, device_id=register.device_id)
                        # 4. Error handling and Payload Decoding
                        if result.isError():
                            logger.error(f"Modbus Error: {result}")
                            return


                        # 1. Obtenemos la fuente de datos según el tipo
                        is_bit_type = False
                        if register.type in [1, 2]:
                            regs = result.bits  # Lista de Booleans [True, False, ...]
                            is_bit_type = True
                        else:
                            regs = result.registers  # Lista de Integers [33076, 33064, ...]

                        # Dentro del worker, después de una lectura exitosa:
                        timestamp = datetime.now().strftime("%H:%M:%S")
                        if regs:
                            logger.info(f"\n[{timestamp}] {GREEN}POLL{RESET} | {BOLD}{device.gateway:15}{RESET} | REGS: {regs} | Status: {GREEN}OK{RESET}")
                        else: 
                            # En caso de error:
                            logger.error(f"\n[{timestamp}] {YELLOW}WARN{RESET} | {BOLD}{device.reference:15}{RESET} | IP: {device.gateway:15} | Status: {YELLOW}TIMEOUT{RESET}")
                            #TODO: RETURN?

                        batch_data = []
                        batch_opc_ua = []

                        for channel in register.channels:
                            start_idx = channel.channel

                            if is_bit_type:
                                num_regs = 1
                            else:
                                num_regs = channel.bits // 16

                            # Extraemos los registros de este canal específico
                            current_regs = regs[start_idx : start_idx + num_regs]

                            # Verificamos que no nos hayamos salido del array (safety check)
                            if len(current_regs) < (1 if is_bit_type else num_regs):
                                logger.error(f"⚠️ Error: Faltan registros para el canal {channel.item}")
                                break

                            # --- Lógica de SWAP ---
                            if channel.swap_words:
                                current_regs = current_regs[::-1]

                            start_addr = base_prefix + register.address + channel.channel
                            end_addr = start_addr + num_regs - 1

                            if num_regs == 1:
                                addr_range = f"{start_addr}"
                            else:
                                addr_range = f"{start_addr}-{end_addr}"

                            if is_bit_type:
                                addr_range = f"[{channel.item}] {addr_range} (1 bit)"
                            else:
                                addr_range = f"[{channel.item}] {addr_range} ({channel.bits} bits)"

                            # # Selección de procesamiento
                            val_raw = "UNKNOWN_TYPE"

                            # # if channel.bits == 64:
                            # #     val_raw = combine_64bit(current_regs, channel.scale, channel.signed)
                            # #     raw_str = f"({', '.join([hex(r) for r in current_regs])})"

                            if channel.bits == 32:
                                if channel.float_type:
                                    val_raw = combine_32bit_float(current_regs[0], current_regs[1], channel.scale)
                                else:
                                    val_raw = combine_32bit(current_regs[0], current_regs[1], channel.scale, channel.signed)
                                raw_str = f"(0x{current_regs[0]:04x}, 0x{current_regs[1]:04x})"

                            elif channel.bits == 16:
                                val_raw = signed_16bit_to_float(current_regs[0], channel.scale) if channel.signed else current_regs[0] * channel.scale
                                raw_str = f"0x{current_regs[0]:04x}"

                            else:
                                raw_str = "ERR"
                                val_raw = "INVALID_BIT_LEN"

                            # Verificación de errores antes de continuar
                            if val_raw in ["SENSOR_ERROR", "CONV_ERROR", "UNKNOWN_TYPE", "INVALID_BIT_LEN"]:
                                final_val = None
                            else:
                                final_val = round(apply_custom_formula(val_raw, channel.formula), settings.decimals)

                            status = get_color_value(final_val, channel.min, channel.max, channel.no_color)
                            print(f"{addr_range:<10} | {raw_str:<10} | {status}")

                            # Crea lista para enviar a base de datos si valor válido
                            if final_val is not None:
                                batch_data.append((start_addr, channel.item, final_val))

                                ## OPC-UA write value
                                if args.opc_ua:
                                    ## round(20.0 + random.random() * 5, 2)
                                    dv = ua.DataValue(final_val)
                                    dv.SourceTimestamp = datetime.now(timezone.utc)
                                    batch_opc_ua.append((opc_ua_map[(device.reference, channel.channel, channel.item)]['channel'], dv))

                                    # channel_opcua = opc_ua_map[(device.reference, channel.channel, channel.item)]['channel']
                                    # loop.run_until_complete(channel_opcua.write_value(dv))
                                ## END APC-UA

                        # 3. Guardar en CSV si se especificó el flag
                        if args.output:
                            write_to_csv(args.output, batch_data, device.gateway)

                        if args.api_tag:
                            logger.info(f"{batch_data}")
                            try:
                                loop.run_until_complete(
                                    post_batch_data_to_api(args.api_tag, batch_data)
                                )
                            except Exception as e:
                                logger.error(f"❌ Error crítico de API: {e}")

                        # Y desde tu bucle del worker, ejecutas todo el lote de una sola vez:
                        if args.opc_ua:
                            loop.run_until_complete(write_batch(batch_opc_ua))

                # 2. Esperar según el parámetro 'loop' (intervalo)
                logger.info(f"\nPress Ctrl+C to stop. Refreshing in {device.loop}s...")#, end="\r"
                time.sleep(device.loop)

                # Opcional: limpiar la pantalla en cada iteración (estilo watch)
                # logger.info("\033[H\033[J", end="")

            except (ConnectionError, Exception) as e:
                # Capturamos el error para que el hilo no muera
                logger.error(f"❌ [{device.reference}] Error durante el ciclo: {e}")
                # Forzamos el cierre para asegurar una reconexión limpia en la próxima vuelta
                client.close()

            # --- CONTROL DE SALIDA si loop es 0 ---
            if device.loop == 0:
                logger.info(f"🏁 [{device.reference}] Finalizando (One-shot).")
                client.close()
                return # Mata el hilo limpiamente

            time.sleep(device.loop)

    except (KeyboardInterrupt):
        logger.error("\n\nMonitoring stopped by user.")
    except Exception as e:
        logger.error(f"❌ Error crítico en hilo {device.reference}: {e}")
    finally:
        client.close()
