from datetime import datetime, timezone
from enum import Enum
from uuid import UUID, uuid4
from typing import Optional
from sqlmodel import Field, SQLModel, Relationship, Column, DateTime

from src.core.config import settings

# ip: str = Field(alias="gateway", default="")
# Configuración de Modbus (Campos que definimos en el argparse)
# device_id: int = Field(default=1)
# modbus_register: int = Field(alias="register", description="Dirección del registro Modbus", default=0)
# count: int = Field(default=1)
# type: int = Field(default=4)
# scale: float = Field(default=1.0)
# signed: bool = Field(default=False)
# float_mode: bool = Field(default=False) # Evitamos usar 'float' como nombre de variable
# bits: int = Field(default=16)
# swap_words: bool = Field(default=False)
# interval: float = Field(default=0.0)

# Parámetros opcionales (admiten null en la DB)
# formula: Optional[str] = None
# min_val: Optional[float] = Field(default=None, alias="min")
# max_val: Optional[float] = Field(default=None, alias="max")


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
    label: Optional[str] = None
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