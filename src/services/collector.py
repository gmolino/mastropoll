import hashlib
import csv
import os
import struct
import yaml
from datetime import datetime
from typing import List
from pathlib import Path

from pydantic import ValidationError
from src.models.schemas import (
    DataCompaign,
    RootConfig,
    RegisterGroup,
    ChannelConfig
)

from src.core.logger import (
    setup_custom_logger,
    GREEN,
    YELLOW,
    RED,
    RESET,
    BLUE,
    CYAN,
    BOLD
)

logger = setup_custom_logger("Collector")

MODBUS_32BIT_MAX = 0x7FFFFFFF  # 2,147,483,647


def get_file_checksum(file_path):
    sha256_hash = hashlib.sha256()
    try:
        with open(file_path, "rb") as f:
            # Leer en bloques de 4096 bytes
            for byte_block in iter(lambda: f.read(4096), b""):
                sha256_hash.update(byte_block)
        return sha256_hash.hexdigest()
    except FileNotFoundError:
        logger.error(f"Archivo no encontrado para checksum: {file_path}")
        return None


def load_yaml_map(filepaths: list[str]) -> List[DataCompaign]:
    all_devices = []
    for filepath in filepaths:
        try:
            with open(filepath, 'r') as f:
                raw_data = yaml.safe_load(f)

                # Validamos el archivo completo
                config_obj = RootConfig.model_validate(raw_data)

                # Obtiene el checksum
                current_checksum = get_file_checksum(filepath)

                config_obj.checksum = current_checksum
                config_obj.file_name = Path(filepath).stem
                all_devices.append(config_obj)

        except ValidationError as e:
                logger.error(f"❌ Error de validación en {filepath}:\n{e.json()}")
        except Exception as e:
            logger.error(f"❌ Error al leer el fichero {filepath}: {e}")

    return all_devices


def args_device_constructor(args_mapping: dict) -> RootConfig:

    # Calculamos cuántos registros consume cada canal para saber cuántos canales crear
    # Si bits=16, regs_per_channel=1. Si bits=32, regs_per_channel=2.
    regs_per_channel = args_mapping['bits'] // 16

    # Calculamos el número total de canales lógicos que caben en ese 'count'
    num_channels = args_mapping['count'] // regs_per_channel

    # Creamos la lista de canales usando un bucle
    channels_list = []
    for i in range(num_channels):
        # El desplazamiento real en registros (0, 2, 4...)
        current_offset = i * regs_per_channel
        # Dirección base para este canal específico
        actual_register = args_mapping['register'] + current_offset

        channels_list.append(
            ChannelConfig(
                channel=current_offset,
                item=f"CH{actual_register}",
                bits=args_mapping['bits'],
                float=args_mapping['float'],
                signed=args_mapping['signed'],
                formula=args_mapping['formula'],
                scale=args_mapping['scale'],
                swap_words=args_mapping['swap_words'],
                min=args_mapping['min'],
                max=args_mapping['max'],
                no_color=args_mapping['no_color'],
                unit=None
            )
        )

    # Creamos el grupo con la lista completa
    register_group = RegisterGroup(
        device_id=args_mapping['device_id'],
        address=args_mapping['register'],
        type=args_mapping['type'],
        count=args_mapping['count'],
        channels=channels_list # <--- Pasamos la lista generada
    )

    # 3. Creamos el Dispositivo (Gateway)
    device = DataCompaign(
        reference=f"DEV_{args_mapping['ip']}",
        gateway=args_mapping['ip'],
        registers=[register_group],
        loop=args_mapping['interval']
    )
    root_config = RootConfig(
        file_id="cli-single-shot",
        devices=[device]
    )
    return [root_config]


def get_color_value(val, v_min, v_max, no_color):
    if no_color or not isinstance(val, (int, float)):
        return str(val)

    # Lógica de colores según límites
    color = GREEN # Por defecto todo está bien
    if v_max is not None and val > v_max:
        color = RED + BOLD   # Peligro: por encima del máximo
    elif v_min is not None and val < v_min:
        color = YELLOW       # Aviso: por debajo del mínimo

    return f"{color}{val:.2f}{RESET}"


def write_to_csv(filename, data_tuple_list, source):
    """
    Procesa la lista de tuplas, genera las columnas dinámicamente si el
    fichero no existe, y añade la fila de datos.
    """
    file_exists = os.path.isfile(filename)

    # 1. Creamos el diccionario con los datos fijos del ciclo
    row_data = {
        'time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'source': source
    }

    # 2. Llenamos el diccionario con las lecturas actuales
    for addr, channel, final_val in data_tuple_list:
        row_data[f"{channel}"] = final_val

    # 3. Determinar las columnas (csv_columns)
    if not file_exists:
        dynamic_columns = [f"{channel}" for addr, channel, final_val in data_tuple_list]
        csv_columns = ['time', 'source'] + dynamic_columns

    else:
        # 4. Escribir en el archivo CSV
        with open(filename, mode='r', newline='') as f:
            reader = csv.reader(f)
            csv_columns = next(reader)

        new_columns = [col for col in row_data.keys() if col not in csv_columns]
        if new_columns:
            csv_columns.extend(new_columns)

            # Leemos todos los datos antiguos del archivo para actualizarlos
            with open(filename, mode='r', newline='') as f:
                reader = csv.DictReader(f)
                current_rows = list(reader)

            # Reescribimos el archivo con la nueva cabecera y los datos viejos
            with open(filename, mode='w', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=csv_columns)
                writer.writeheader()
                # Al escribir las filas viejas, DictWriter pondrá vacío en las columnas nuevas
                writer.writerows(current_rows)

    # 3. Añadir la nueva fila de datos (con el formato de columnas actualizado)
    with open(filename, mode='a', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=csv_columns)
        if not file_exists:
            writer.writeheader()
        writer.writerow(row_data)


def apply_custom_formula(x, formula_str):
    if not formula_str:
        return x
    try:
        # Reemplazamos 'x' por el valor.
        # Usamos un diccionario de nombres permitidos por seguridad
        allowed_names = {"x": x, "abs": abs, "round": round}
        # Evaluamos la expresión matemática
        return eval(formula_str, {"__builtins__": None}, allowed_names)
    except Exception as e:
        return f"Formula Error: {e}"


def combine_32bit(reg1, reg2, scale, is_signed):
    combined_raw = (reg1 << 16) | reg2

    # Check for Sensor Error / Out of Range before scaling
    if combined_raw == MODBUS_32BIT_MAX:
        return "SENSOR_ERROR"

    combined = combined_raw
    if is_signed:
        if combined >= 0x80000000:
            combined -= 0x100000000

    return combined * scale


def combine_32bit_float(reg1, reg2, scale):
    """Convierte dos registros de 16 bits a un Float de 32 bits (IEEE 754)."""
    try:
        combined_raw = (reg1 << 16) | reg2
        # Interpretamos los 4 bytes como float (Big Endian por defecto en la unión)
        val = struct.unpack('>f', struct.pack('>I', combined_raw))[0]
        return val * scale
    except Exception:
        return "CONV_ERROR"


def signed_16bit_to_float(registro_modbus_int, scale_factor):
    """
    Convierte un registro Modbus de 16 bits (Two's Complement)
    a un valor flotante con un factor de escala.
    """
    MAX_UNSIGNED_16BIT = 65536
    MAX_SIGNED_POSITIVE = 32768

    if registro_modbus_int >= MAX_SIGNED_POSITIVE:
        int_value_signed = registro_modbus_int - MAX_UNSIGNED_16BIT
    else:
        int_value_signed = registro_modbus_int

    return int_value_signed * scale_factor


def log_device_startup(device: DataCompaign):
    """Imprime un banner profesional con la configuración del dispositivo al arrancar el hilo."""

    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # Calculamos el total de registros para el log
    total_regs = sum(group.count for group in device.registers)
    total_channels = sum(len(group.channels) for group in device.registers)

    print(f"\n{BLUE}{'='*60}{RESET}")
    print(f"{BOLD}{GREEN}🚀 STARTING MONITORING THREAD{RESET}")
    print(f"{CYAN}Timestamp:{RESET}  {timestamp}")
    print(f"{CYAN}Device:{RESET}     {BOLD}{device.reference}{RESET}")
    print(f"{CYAN}Gateway:{RESET}    {YELLOW}{device.gateway}{RESET}")
    print(f"{CYAN}Loop Int:{RESET}   {device.loop}s")
    # print(f"{CYAN}Source:{RESET}     {device.source_file_id}")
    print(f"{BLUE}{'-'*60}{RESET}")

    for i, group in enumerate(device.registers):
        ch_names = ", ".join([ch.item for ch in group.channels])
        print(f"  {BOLD}Group {i+1}:{RESET} Addr {group.address} | DeviceId {group.device_id} | Count {group.count} | Type FC{group.type}")
        print(f"           {BOLD}Channels:{RESET} [{ch_names}]")
    print(f"{BLUE}{'='*60}{RESET}\n")
