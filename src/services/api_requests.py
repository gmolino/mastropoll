import json
import math
from datetime import datetime, timezone

import requests

api_url = "https://api.oven.reinvent.witmo.eu"
device_source = "radxa_node_01"

def sanitize_value(val):
    # Si es NaN o Infinito, lo convertimos a None (que JSON traduce a null)
    if isinstance(val, float) and (math.isnan(val) or math.isinf(val)):
        return None
    return val


def post_args_to_api(args):
    # 1. Convertir los argumentos a diccionario
    config_dict = vars(args)

    # 2. Convertir a JSON (para ver el formato o enviar)
    payload = {
        "start_time": datetime.now(timezone.utc).isoformat(),
        "end_time": None,
        "device_source": device_source,
        "modbus_config": vars(args),
        "status": "running"
    }
    try:
        response = requests.post(f"{api_url}/config", json=payload, timeout=5)
        response.raise_for_status()
        print(f"Configuración enviada a la API con éxito.")
    except Exception as e:
        print(f"Error al informar a la API: {e}")


def post_batch_data_to_api(api_tag, batch_data):
    batch_data_sanitized = [(addr, label, sanitize_value(val)) for addr, label, val in batch_data]

    payload = {
        "time": datetime.now(timezone.utc).isoformat(),
        "device_source": device_source,
        "batch_data": batch_data_sanitized,
        "api_tag": api_tag,
        "status": "running"
    }
    try:
        response = requests.post(f"{api_url}/data/{device_source}", json=payload, timeout=5)
        response.raise_for_status()
        print(f"Configuración enviada a la API con éxito.")
    except Exception as e:
        print(f"Error al informar a la API: {e}")


def post_stop_reading(api_tag):
    payload = {
        "api_tag": api_tag
    }
    try:
        response = requests.post(f"{api_url}/stop_reading/{device_source}", json=payload, timeout=5)
        response.raise_for_status()
        print(f"Configuración enviada a la API con éxito.")
    except Exception as e:
        print(f"Error al informar a la API: {e}")
