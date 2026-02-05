import csv
import os
import struct


GREEN = "\033[92m"
YELLOW = "\033[93m"
RED = "\033[91m"
RESET = "\033[0m"
BOLD = "\033[1m"

MODBUS_32BIT_MAX = 0x7FFFFFFF  # 2,147,483,647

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
            writer.writerow(['Timestamp', 'IP', 'Address_Range', 'Raw_Hex', 'Value'])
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