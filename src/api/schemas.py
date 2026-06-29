from datetime import datetime, timezone, timedelta
from uuid import UUID
from typing import Optional, List, Dict, Any, Union, Annotated
from pydantic import BaseModel, Field, StringConstraints
from pydantic import BaseModel, field_validator


class ScheduleTrialsForm(BaseModel):
    name_trial: Annotated[str, StringConstraints(
        strip_whitespace=True, min_length=1)]
    start_time: datetime
    duration: int

    @field_validator('name_trial')
    @classmethod
    def format_name(cls, v: str) -> str:
        return v.strip().replace(" ", "_")


class DeviceSessionManager(BaseModel):
    node_source: str
    api_tag: str
    config_id: UUID
    data_table: str


class GlobalSessionState(BaseModel):
    active_sessions: List[DeviceSessionManager] = []

    def get_config_id(self, node_source: str, api_tag: str, data_table: str) -> Optional[UUID]:
        """
        Busca el config_id basándose en el dispositivo y el tag.
        Retorna el UUID si existe coincidencia exacta, de lo contrario None.
        """
        # Buscamos el primer objeto que coincida con ambos criterios
        session = next(
            (s for s in self.active_sessions if s.node_source == node_source and s.api_tag == api_tag and s.data_table == data_table),
            None
        )

        return session.config_id if session else None

    def add_or_update_session(self, node_source: str, api_tag: str, config_id: UUID, data_table: str):
        """
        Busca si ya existe una sesión para ese source + tag.
        Si existe, actualiza el UUID. Si no, añade una nueva.
        """
        # Intentamos encontrar una sesión existente
        existing_session = next(
            (s for s in self.active_sessions if s.node_source == node_source and s.api_tag == api_tag and s.data_table == data_table),
            None
        )

        if existing_session:
            # Actualizamos la configuración activa (por si cambió el registro/intervalo)
            existing_session.config_id = config_id
        else:
            # Creamos e insertamos un nuevo objeto de sesión
            new_session = DeviceSessionManager(
                node_source=node_source,
                api_tag=api_tag,
                config_id=config_id,
                data_table=data_table
            )
            self.active_sessions.append(new_session)

    def remove_session(self, source: str, tag: str):
        """Elimina la sesión de la lista de activos."""
        self.active_sessions = [
            s for s in self.active_sessions
            if not (s.node_source == source and s.api_tag == tag)
        ]


class DeviceConfigClass(BaseModel):
    start_time: datetime= Field(..., description="Start time")
    end_time: Optional[datetime] = None
    node_source: str = Field(..., description="Device Description")
    status: str = Field(..., description="Status")

    device_id: int = Field(default=1, description="ID de la unidad Modbus")
    modbus_register: int = Field(alias="register", description="Dirección del registro Modbus")
    count: int = Field(default=1, description="Número de registros a leer")
    type: int = Field(default=4, ge=3, le=4, description="Código de función: 3 o 4")
    scale: float = Field(default=1.0)
    signed: bool = Field(default=False)
    float_mode: bool = Field(default=False, alias="float") # 'float' es palabra reservada en Python
    bits: int = Field(default=16)
    swap_words: bool = Field(default=False)
    interval: float = Field(default=0.0)

    # Campos que pueden ser null
    formula: Optional[str] = None
    min: Optional[float] = None
    max: Optional[float] = None
    no_color: bool = Field(default=False)
    output: Optional[str] = None

    # Campos de red y etiquetado
    api_tag: Optional[str] = Field(default="default_node")
    ip: str = Field(..., description="Dirección IP del dispositivo")
    data_table: str = Field(..., description="Tabla de datos")

    class Config:
        populate_by_name = True # Permite usar 'float' en el JSON aunque el atributo sea 'float_mode'


class DataPayload(BaseModel):
    time: datetime
    node_source: str
    batch_data: List[List[Union[int, float, str, None]]]
    status: str
