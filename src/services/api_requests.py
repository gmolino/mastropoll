import math
from datetime import datetime, timezone
import requests
import httpx
from typing import List
from uuid import UUID

from src.core.logger import setup_custom_logger
from src.services.auth import AuthClient
from src.core.config import settings

from src.models.models import (
    TrialStatus,
    DataCompaign
    )

logger = setup_custom_logger("APIRequest")
auth_client = AuthClient()

def sanitize_value(val):
    # Si es NaN o Infinito, lo convertimos a None (que JSON traduce a null)
    if isinstance(val, float) and (math.isnan(val) or math.isinf(val)):
        return None
    return val


async def post_args_to_api(dev, args):

    headers = await auth_client.get_auth_header()
    if not headers:
        return

    # 1. Convertir los argumentos a diccionario
    config_dict = vars(args)

    # 2. Convertir a JSON (para ver el formato o enviar)
    payload = {
        "start_time": datetime.now(timezone.utc).isoformat(),
        "end_time": None,
        "node_source": settings.node_source,
        "modbus_config": dev.dict(),
        "api_tag": config_dict['api_tag'],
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
        logger.info(f"Successfully sent trial data to the API")
    except Exception as e:
        logger.error(f"Error al informar a la API: {e}")


async def post_batch_data_to_api(api_tag, batch_data):

    headers = await auth_client.get_auth_header()
    if not headers:
        return

    batch_data_sanitized = [(addr, label, sanitize_value(val)) for addr, label, val in batch_data]
    payload = {
        "time": datetime.now(timezone.utc).isoformat(),
        "node_source": settings.node_source,
        "batch_data": batch_data_sanitized,
        "api_tag": api_tag,
        "status": "running"
    }
    try:
        response = requests.post(
            f"{settings.api_url}/data/{settings.node_source}",
            json=payload,
            headers=headers,
            timeout=5
        )
        response.raise_for_status()
        logger.info(f"Successfully sent Data values to the API")
    except Exception as e:
        logger.error(f"Error al informar a la API: {e}")


async def post_stop_reading(api_tag):

    headers = await auth_client.get_auth_header()
    if not headers:
        return

    payload = {
        "api_tag": api_tag
    }
    try:
        response = requests.post(
            f"{settings.api_url}/stop_reading/{settings.node_source}",
            json=payload,
            headers=headers,
            timeout=5
        )
        response.raise_for_status()
        logger.info(f"Successfully sent Stop trial to the API")
    except Exception as e:
        logger.error(f"Error al informar a la API: {e}")


async def get_pending_trials(client: httpx.AsyncClient):

    headers = await auth_client.get_auth_header()
    if not headers:
        return

    try:
        response = await client.get(
            f"{settings.api_url}/trials/pending/{settings.node_source}",
            headers=headers,
            timeout=10.0 # Siempre define un timeout en VPNs
        )
        if response.status_code == 200:
            data = response.json()
            return data

    except httpx.RequestError as e:
        logger.info(f"Error de red al conectar con la API: {e}")
    except Exception as e:
        logger.error(f"Error inesperado: {e}")


async def get_cancelled_trials(client: httpx.AsyncClient, trial_id: UUID):

    headers = await auth_client.get_auth_header()
    if not headers:
        return

    try:
        response = await client.get(
            f"{settings.api_url}/trials/cancelled/{settings.node_source}/{trial_id}",
            headers=headers,
            timeout=10.0 # Siempre define un timeout en VPNs
        )
        if response.status_code == 200:
            data = response.json()
            return data

    except httpx.RequestError as e:
        logger.info(f"Error de red al conectar con la API: {e}")
    except Exception as e:
        logger.error(f"Error inesperado: {e}")


async def change_trial_status(client: httpx.AsyncClient, trial_id: UUID, status:TrialStatus):

    headers = await auth_client.get_auth_header()
    if not headers:
        return

    try:
        response = await client.post(
            f"{settings.api_url}/trials/update/{trial_id}",
            json={"status": status},
            headers=headers
        )
        if response.status_code == 200:
            logger.info(f"ID {trial_id} actualizado status en la API.")
    except Exception as e:
        logger.error(f"Error crítico: No se pudo marcar el ensayo como iniciado: {e}")


async def send_mapping_to_api(campaign: DataCompaign):

    headers = await auth_client.get_auth_header()
    if not headers:
        return

    payload = campaign.model_dump()

    try:
        response = requests.post(
            f"{settings.api_url}/add_mapping/{settings.node_source}",
            json=payload,
            headers=headers,
            timeout=5
        )

        # 3. Verificamos respuesta
        response.raise_for_status()
        logger.info(f"Successfully sent /add_mapping/! Status: {response.status_code}")
        return response.json()

    except requests.exceptions.RequestException as e:
        logger.error(f"Failed to notify API /add_mapping/: {e}")
        return None
