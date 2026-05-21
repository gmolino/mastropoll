from typing import List, Optional, Union
from pydantic import BaseModel, Field
import yaml

# --- Modelos de Pydantic ---

# --- Tus Modelos de Pydantic ---
class RegisterModel(BaseModel):
    channel: int
    item: str
    bits: int = 32
    signed: bool = True
    scale: float = 1.0
    unit: str = ""

class DeviceModel(BaseModel):
    node_id: int = Field(..., ge=0, le=65535)
    reference: str
    registers: List[RegisterModel]

class ConfigModel(BaseModel):
    uartport: str
    devices: List[DeviceModel]


def get_device_by_node_id(devices: List[DeviceModel], target_id: int) -> Optional[DeviceModel]:
    """
    Busca y devuelve el DeviceModel que coincida con el node_id especificado.
    Si no lo encuentra, devuelve None.
    """
    return next((device for device in devices if device.node_id == target_id), None)


def get_register_by_channel(registers: List[RegisterModel], target_channel: int) -> Optional[RegisterModel]:
    """
    Busca y devuelve el RegisterModel que coincida con el número de canal.
    Si no existe, devuelve None.
    """
    return next((reg for reg in registers if reg.channel == target_channel), None)
