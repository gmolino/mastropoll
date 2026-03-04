import csv
import os
import struct
import yaml
from typing import List
from pydantic import ValidationError
from src.models.schemas import (
    DeviceConfig,
    RootConfig,
    RegisterGroup,
    ChannelConfig
)

GREEN = "\033[92m"
YELLOW = "\033[93m"
RED = "\033[91m"
RESET = "\033[0m"
BOLD = "\033[1m"

MODBUS_32BIT_MAX = 0x7FFFFFFF  # 2,147,483,647

def load_yaml_map(filepaths: list[str]) -> List[DeviceConfig]:
    all_devices = []
    for filepath in filepaths:
        try:
            with open(filepath, 'r') as f:
                raw_data = yaml.safe_load(f)
                # Validamos el archivo completo
                config_obj = RootConfig.model_validate(raw_data)

                # El 'file_id' del contenedor (Root)
                f_id = config_obj.file_id or filepath

                for dev in config_obj.devices:
                    # Inyectamos el ID del archivo en el dispositivo
                    dev.source_file_id = f_id
                    all_devices.append(dev)

        except ValidationError as e:
                print(f"❌ Error de validación en {filepath}:\n{e.json()}")
        except Exception as e:
            print(f"❌ Error al leer el fichero {filepath}: {e}")
    return all_devices


def args_device_constructor(args_mapping: dict) -> RootConfig:

        channel_unique = ChannelConfig(
            channel=0,
            item=f"Sensor_At_{args_mapping['register']}",
            bits=args_mapping['bits'],
            float=args_mapping['float'],
            signed=args_mapping['signed'],
            formula=args_mapping['formula'],
            unit=None # O podrías mapearlo si tuvieras el campo
        )
        register_group = RegisterGroup(
            device_id=args_mapping['device_id'],
            address=args_mapping['register'],
            type=args_mapping['type'],
            count=args_mapping['count'],
            channels=[channel_unique]
        )

        # 3. Creamos el Dispositivo (Gateway)
        device = DeviceConfig(
            reference=f"DEV_{args_mapping['ip']}",
            gateway=args_mapping['ip'],
            registers=[register_group],
            source_file_id="DIRECT_CLI" # Marcamos que viene de la terminal
        )
        # root_config = RootConfig(
        #     file_id="cli-single-shot",
        #     devices=[device]
        # )
        return [device]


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


def write_to_csv(filename, data_row):
    """Escribe una fila en el archivo CSV. Crea la cabecera si el archivo es nuevo."""
    file_exists = os.path.isfile(filename)
    with open(filename, mode='a', newline='') as f:
        writer = csv.writer(f)
        # Si el archivo es nuevo, escribimos una cabecera
        if not file_exists:
            writer.writerow(['Time', 'IP', 'Address_Range', 'Raw_Hex', 'Value'])
        writer.writerow(data_row)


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
