from typing import List, Optional, Union
from pydantic import BaseModel, Field

class ChannelConfig(BaseModel):
    channel: int
    item: str
    bits: int = 16
    float_type: bool = Field(False, alias="float")
    signed: bool = False
    unit: Optional[str] = None
    formula: Optional[str] = None
    swap_words: bool = False
    scale: float = 1.0
    min: Optional[int] = None
    max: Optional[int] = None
    no_color: bool = False
    writable: bool = False      # Is writable COIL, el type debería será 1
    do_base: int = 16           # Digital COIL para agregar al channel

class RegisterGroup(BaseModel):
    device_id: int = 1
    address: int
    type: int = 4
    count: int = 1
    channels: List[ChannelConfig]

class DataCompaign(BaseModel):
    reference: str
    gateway: str
    loop: int = 0
    registers: List[RegisterGroup]

class RootConfig(BaseModel):
    devices: List[DataCompaign]
    checksum: Optional[str] = None
    file_name: Optional[str] = "N/A"
