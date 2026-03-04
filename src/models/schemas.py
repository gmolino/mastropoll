from typing import List, Optional, Union
from pydantic import BaseModel, Field

class ChannelConfig(BaseModel):
    channel: int
    item: str
    bits: int = 16
    float_type: bool = Field(False, alias="float") # 'float' es palabra reservada en Python
    signed: bool = False
    unit: Optional[str] = None
    formula: Optional[str] = None

class RegisterGroup(BaseModel):
    device_id: int = 1
    address: int
    type: int = 4
    loop: int = 1
    count: int = 1
    channels: List[ChannelConfig]

class DeviceConfig(BaseModel):
    reference: str
    gateway: str
    registers: List[RegisterGroup]
    source_file_id: Optional[str] = "N/A"

class RootConfig(BaseModel):
    file_id: Optional[str] = None
    devices: List[DeviceConfig]