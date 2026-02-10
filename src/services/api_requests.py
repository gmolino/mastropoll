import math
from datetime import datetime, timezone
import requests

from src.core.config import settings
from src.services.auth import AuthClient

from src.core.config import settings

auth_client = AuthClient()

def sanitize_value(val):
    # Si es NaN o Infinito, lo convertimos a None (que JSON traduce a null)
    if isinstance(val, float) and (math.isnan(val) or math.isinf(val)):
        return None
    return val


async def post_args_to_api(args):
    # 1. Convertir los argumentos a diccionario
    config_dict = vars(args)

    headers = await auth_client.get_auth_header()
    if headers:

        # 2. Convertir a JSON (para ver el formato o enviar)
        payload = {
            "start_time": datetime.now(timezone.utc).isoformat(),
            "end_time": None,
            "device_source": settings.device_source,
            "modbus_config": config_dict,
            "status": "running"
        }
        try:
            response = requests.post(
                f"{settings.api_url}/config", 
                json=payload, 
                headers=headers, 
                timeout=5
            )
            response.raise_for_status()
            print(f"Successfully sent trial data to the API")
        except Exception as e:
            print(f"Error al informar a la API: {e}")


async def post_batch_data_to_api(api_tag, batch_data):

    headers = await auth_client.get_auth_header()
    if headers:
        batch_data_sanitized = [(addr, label, sanitize_value(val)) for addr, label, val in batch_data]
        payload = {
            "time": datetime.now(timezone.utc).isoformat(),
            "device_source": settings.device_source,
            "batch_data": batch_data_sanitized,
            "api_tag": api_tag,
            "status": "running"
        }
        try:
            response = requests.post(
                f"{settings.api_url}/data/{settings.device_source}", 
                json=payload, 
                headers=headers, 
                timeout=5
            )
            response.raise_for_status()
            print(f"Successfully sent Data values to the API")
        except Exception as e:
            print(f"Error al informar a la API: {e}")


async def post_stop_reading(api_tag):

    headers = await auth_client.get_auth_header()
    if headers:

        payload = {
            "api_tag": api_tag
        }
        try:
            response = requests.post(
                f"{settings.api_url}/stop_reading/{settings.device_source}", 
                json=payload, 
                headers=headers, 
                timeout=5
            )
            response.raise_for_status()
            print(f"Successfully sent Stop trial to the API")
        except Exception as e:
            print(f"Error al informar a la API: {e}")
