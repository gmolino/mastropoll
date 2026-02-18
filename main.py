#!/usr/bin/env python3
import signal
import argparse
import sys
import asyncio
import time
from datetime import datetime

from pymodbus.client import ModbusTcpClient

from src.core.config import settings
from src.core.register_map import REGISTER_MAP
from src.services.api_requests import (
    post_args_to_api,
    post_batch_data_to_api,
    post_stop_reading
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

# 1. Definimos una excepción personalizada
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
    parser.add_argument('-r', '--register', type=int, required=True, help='Starting register address')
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
    parser.add_argument('--min', type=float, help='Minimum expected value (Yellow alert)')
    parser.add_argument('--max', type=float, help='Maximum expected value (Red alert)')
    parser.add_argument('--no-color', action='store_true', help='Disable colors')
    parser.add_argument('-o', '--output', type=str, 
                        help='CSV filename to save the results (e.g., sensor_log.csv)')
    parser.add_argument('--api-tag', type=str, help='Collection Tag')
    parser.add_argument('ip', type=str, help='Target device IP address')

    return parser.parse_args()


async def main(args):

    if args.api_tag:
        await post_args_to_api(args)

    # 2. Client configuration
    client = ModbusTcpClient(args.ip, port=502)
    print(f"Connecting to {args.ip}...")

    try:
        while True:
            if not client.is_socket_open():
                client.connect()

            # Connect to device
            if not client.connect():
                print(f"Error: Could not connect to {args.ip}")
                sys.exit(1)

            # 3. Reading logic based on type (-t)
            if args.type == 4:
                # Function 04: Read Input Registers
                result = client.read_input_registers(args.register, count=args.count, device_id=args.device_id)
            else:
                # Function 03: Read Holding Registers
                result = client.read_holding_registers(args.register, count=args.count, device_id=args.device_id)

            # 4. Error handling and Payload Decoding
            if result.isError():
                print(f"Modbus Error: {result}")
                return
            
            regs = result.registers
            # print(f"\n{'Register':<10} | {'Raw Hex':<10} | {'Processed Value':<15}")
            # print("-" * 45)

            # Definimos el salto según los bits (1 registro = 16 bits)
            step = args.bits // 16
            batch_data = []
            
            for i in range(0, len(regs), step):
                current_regs = regs[i : i + step]

                # Verificamos si tenemos suficientes registros para el ancho solicitado
                if len(current_regs) < step:
                    print(f"{YELLOW}Aviso: Registros insuficientes para completar {args.bits} bits al final.{RESET}")
                    break

                # --- Lógica de SWAP ---
                if args.swap_words:
                    current_regs = current_regs[::-1]

                addr_range = f"{args.register + i}" if step == 1 else f"{args.register + i}-{args.register + i + step - 1}"

                # Selección de procesamiento
                val_raw = "UNKNOWN_TYPE"
                # if args.bits == 64:
                #     val_raw = combine_64bit(current_regs, args.scale, args.signed)
                #     raw_str = f"({', '.join([hex(r) for r in current_regs])})"
                if args.bits == 32:
                    if args.float:
                        val_raw = combine_32bit_float(current_regs[0], current_regs[1], args.scale)
                    else:
                        val_raw = combine_32bit(current_regs[0], current_regs[1], args.scale, args.signed)
                    raw_str = f"(0x{current_regs[0]:04x}, 0x{current_regs[1]:04x})"

                elif args.bits == 16:
                    val_raw = signed_16bit_to_float(current_regs[0], args.scale) if args.signed else current_regs[0] * args.scale
                    raw_str = f"0x{current_regs[0]:04x}"

                else:
                    raw_str = "ERR"
                    val_raw = "INVALID_BIT_LEN"

                # Verificación de errores antes de continuar
                if val_raw in ["SENSOR_ERROR", "CONV_ERROR", "UNKNOWN_TYPE", "INVALID_BIT_LEN"]:
                    final_val = None
                else:
                    final_val = round(apply_custom_formula(val_raw, args.formula), 2)

                # 3. Guardar en CSV si se especificó el flag
                if args.output:
                    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                    write_to_csv(args.output, [timestamp, args.ip, addr_range, raw_str, final_val])

                status = get_color_value(final_val, args.min, args.max, args.no_color)
                print(f"{addr_range:<10} | {raw_str:<10} | {status}")

                batch_data.append((args.register + i, final_val))

            # LECTURAS ETIQUETADAS
            batch_labeled_data = [
                (addr, REGISTER_MAP[addr], val) 
                for addr, val in batch_data 
                if addr in REGISTER_MAP
            ]
            if args.api_tag:
                await post_batch_data_to_api(args.api_tag, batch_labeled_data)

            # Si el intervalo es 0, salimos tras la primera lectura
            if args.interval == 0:
                break

            print(f"\nPress Ctrl+C to stop. Refreshing in {args.interval}s...", end="\r")
            await asyncio.sleep(args.interval)
            
            # Opcional: limpiar la pantalla en cada iteración (estilo watch)
            print("\033[H\033[J", end="")

    except (KeyboardInterrupt, GracefulExit):
        print("\n\nMonitoring stopped by user.")
    except Exception as e:
        print(f"Unexpected error: {e}")
    finally:
        # Solicita a la API cerrar el registro config_id con end_date
        if args.api_tag:
            await post_stop_reading(args.api_tag)
        client.close()


if __name__ == "__main__":
    try:
        args = obtener_tus_args()
        asyncio.run(main(args))
    except GracefulExit:
        pass
