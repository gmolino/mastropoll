from datetime import datetime, timezone
from enum import Enum
from uuid import UUID, uuid4
from typing import Optional, List
from sqlmodel import Field, SQLModel, Relationship, Column, DateTime

from src.core.config import settings


class TrialStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class DataCompaignBase(SQLModel):

    start_time: datetime = Field(
        sa_column=Column(DateTime(timezone=True)),
        default_factory=lambda: datetime.now(timezone.utc)
    )
    end_time: Optional[datetime] = Field(
        sa_column=Column(DateTime(timezone=True), nullable=True),
        default_factory=lambda: datetime.now(timezone.utc)
    )
    node_source: str = Field(index=True)
    api_tag: str
    status: str = Field(default="running")

    class Config:
        populate_by_name = True


class DataCompaign(DataCompaignBase, SQLModel, table=True):
    #TODO: El nombre de esta tabla deberá cambiar
    __tablename__ = "device_configs"

    # Usamos default_factory para que cada registro genere un UUID nuevo
    id: UUID = Field(
        default_factory=uuid4, 
        primary_key=True
    )

    # Relación con las lecturas
    readings: list["SensorReading"] = Relationship(
        back_populates="config",
        sa_relationship_kwargs={"cascade": "all, delete-orphan"}
    )

class SensorReadingBase(SQLModel):

    time: datetime = Field(
        sa_column=Column(DateTime(timezone=True), primary_key=True),
        default_factory=lambda: datetime.now(timezone.utc)
    )

    # Relación con la configuración activa
    config_id: UUID = Field(
        foreign_key="device_configs.id",
        ondelete="CASCADE",  # <--- Esto le indica a la DB borrado en cascada
        primary_key=True,
        index=True
    )

    # Datos de la red de sensores
    register_address: int = Field(primary_key=True)
    label: str = Field(primary_key=True)
    value: Optional[float] = None


class SensorReading(SensorReadingBase, table=True):
    __tablename__ = settings.data_table

    config: DataCompaign = Relationship(back_populates="readings")


class ScheduleTrialsBase(SQLModel):

    start_time: datetime = Field(
        sa_column=Column(DateTime(timezone=True)),
        default_factory=lambda: datetime.now(timezone.utc)
    )
    node_source: str = Field(nullable=False)
    name_trial: str = Field(
        unique=True,
        nullable=False,
        min_length=1,  # <--- Obliga a que tenga al menos 1 carácter
        index=True
    )
    duration: int = 0
    status: TrialStatus = Field(default=TrialStatus.PENDING)


class ScheduleTrials(ScheduleTrialsBase, SQLModel, table=True):
    __tablename__ = "schedule_trials"

    # Usamos default_factory para que cada registro genere un UUID nuevo
    id: UUID = Field(
        default_factory=uuid4,
        primary_key=True
    )


# Esquemas de files, devices y canales

# 1. NIVEL SUPERIOR: Archivo / Grupo
class FilesBase(SQLModel):
    file_name: str
    checksum: str = Field(index=True, unique=True)

class Files(FilesBase, SQLModel, table=True):
    __tablename__ = "files"
    id: UUID = Field(default_factory=uuid4, primary_key=True)

    # Relaciones
    devices: List["Devices"] = Relationship(back_populates="file")


# 2. SEGUNDO NIVEL: Dispositivos (Moxa, ADAM, etc.)
class DevicesBase(SQLModel):
    reference: str
    gateway: str  # IP del dispositivo
    loop: int = Field(default=1)

class Devices(DevicesBase, SQLModel, table=True):
    __tablename__ = "devices"
    id: UUID = Field(default_factory=uuid4, primary_key=True)

    # Claves Foráneas y Relaciones
    file_id: UUID = Field(foreign_key="files.id")
    file: Optional[Files] = Relationship(back_populates="devices")
    registers: List["Registers"] = Relationship(back_populates="device")


# 3. TERCER NIVEL: Bloques de Registros Modbus
class RegistersBase(SQLModel):
    address: int  # Dirección base (ej. 2048)
    type: int = Field(default=4)
    count: int = Field(default=1)

class Registers(RegistersBase, SQLModel, table=True):
    __tablename__ = "registers"
    id: UUID = Field(default_factory=uuid4, primary_key=True)

    # Claves Foráneas y Relaciones
    device_id: UUID = Field(foreign_key="devices.id")
    device: Optional[Devices] = Relationship(back_populates="registers")
    channels: List["Channels"] = Relationship(back_populates="register")


# 4. CUARTO NIVEL: Canales individuales (dentro del bloque)
class ChannelsBase(SQLModel):
    channel: int  # Offset (ej. 0, 2, 4)
    item: str     # Nombre (ej. "ch0")
    bits: int = Field(default=16)
    signed: bool = Field(default=False)
    scale: float = Field(default=1.0)
    unit: Optional[str] = Field(default=None)
    formula: Optional[str] = Field(default=None)
    min_val: Optional[float] = None
    max_val: Optional[float] = None

class Channels(ChannelsBase, SQLModel, table=True):
    __tablename__ = "channels"
    id: UUID = Field(default_factory=uuid4, primary_key=True)

    # Claves Foráneas y Relaciones
    register_id: UUID = Field(foreign_key="registers.id")
    register: Optional[Registers] = Relationship(back_populates="channels")
