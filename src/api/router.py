from datetime import datetime, timezone, timedelta
from uuid import UUID
from typing import Optional, List, Dict, Any, Union, Annotated
from jose import jwt, JWTError

from fastapi import Body
from fastapi.middleware.cors import CORSMiddleware
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.security import HTTPBearer, OAuth2PasswordBearer

from pydantic import BaseModel, Field, StringConstraints
from sqlmodel import Session, create_engine, SQLModel, select
from src.core.database import DB_URL, engine
from src.models.models import (
    DeviceConfig,
    SensorReading,
    ScheduleTrials,
    TrialStatus
    )
from src.core.config import settings

# oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")
auth_scheme = HTTPBearer()

SQLModel.metadata.create_all(engine) 

app = FastAPI(title="MastroPoll API Gateway")

origins = [
    "http://localhost",
    "http://localhost:3000",
    "http://127.0.0.1:5050",
    "http://127.0.0.1:3000",
    "http://127.0.0.1:8000",
    "https://grafana.reinvent.witmo.eu"
]

# 2. Añadir el middleware a la aplicación
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,           # Permite estos orígenes
    allow_credentials=True,
    allow_methods=["*"],             # Permite todos los métodos (GET, POST, etc.)
    allow_headers=["*"],             # Permite todos los encabezados
)
credentials_exception = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="No se pudo validar el token",
    headers={"WWW-Authenticate": "Bearer"},
)

# echo=True. Muestra el SQL real en la consola
engine = create_engine(
    DB_URL,
    echo=False,
    pool_size=5,    # Mantiene 5 conexiones abiertas para mayor velocidad
    max_overflow=10 # Permite hasta 10 conexiones extra en picos de carga
)


def create_access_token(data: dict):
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_expire_minutes)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.secret_key, algorithm=settings.algorithm)


def get_session():
    """Generador para usar con Dependency Injection en FastAPI"""
    with Session(engine) as session:
        yield session


class ScheduleTrialsForm(BaseModel):
    name_trial: Annotated[str, StringConstraints(
        strip_whitespace=True, min_length=1)]
    start_time: datetime
    duration: int


class DeviceSessionManager(BaseModel):
    device_source: str
    api_tag: str
    config_id: UUID

class GlobalSessionState(BaseModel):
    active_sessions: List[DeviceSessionManager] = []

    def get_config_id(self, device_source: str, api_tag: str) -> Optional[UUID]:
        """
        Busca el config_id basándose en el dispositivo y el tag.
        Retorna el UUID si existe coincidencia exacta, de lo contrario None.
        """
        # Buscamos el primer objeto que coincida con ambos criterios
        session = next(
            (s for s in self.active_sessions if s.device_source == device_source and s.api_tag == api_tag), 
            None
        )
        
        return session.config_id if session else None

    def add_or_update_session(self, device_source: str, api_tag: str, config_id: UUID):
        """
        Busca si ya existe una sesión para ese source + tag.
        Si existe, actualiza el UUID. Si no, añade una nueva.
        """
        # Intentamos encontrar una sesión existente
        existing_session = next(
            (s for s in self.active_sessions if s.device_source == device_source and s.api_tag == api_tag), 
            None
        )

        if existing_session:
            # Actualizamos la configuración activa (por si cambió el registro/intervalo)
            existing_session.config_id = config_id
        else:
            # Creamos e insertamos un nuevo objeto de sesión
            new_session = DeviceSessionManager(
                device_source=device_source,
                api_tag=api_tag,
                config_id=config_id
            )
            self.active_sessions.append(new_session)

    def remove_session(self, source: str, tag: str):
        """Elimina la sesión de la lista de activos."""
        self.active_sessions = [
            s for s in self.active_sessions 
            if not (s.device_source == source and s.api_tag == tag)
        ]

# Instancia global que vivirá en tu API
session_state = GlobalSessionState()


class DeviceConfigClass(BaseModel):
    start_time: datetime= Field(..., description="Start time")
    end_time: Optional[datetime] = None
    device_source: str = Field(..., description="Device Description")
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

    class Config:
        populate_by_name = True # Permite usar 'float' en el JSON aunque el atributo sea 'float_mode'


class DataPayload(BaseModel):
    time: datetime
    device_source: str
    batch_data: List[List[Union[int, float, str, None]]]
    status: str


def get_config(payload:dict):
    with Session(engine) as session:
        # 2. BUSCAR si ya existe
        statement = select(DeviceConfig).where(
            DeviceConfig.device_source == payload["device_source"],
            DeviceConfig.api_tag == payload["api_tag"]
        )
        existing_config = session.exec(statement).first()
    return existing_config


def get_or_create_config(payload: dict):
    full_data = {**payload, **payload["modbus_config"]}
    with Session(engine) as session:
        # 2. BUSCAR si ya existe
        statement = select(DeviceConfig).where(
            DeviceConfig.device_source == full_data["device_source"],
            DeviceConfig.api_tag == full_data["api_tag"]
        )
        existing_config = session.exec(statement).first()

        if existing_config:
            # 3. ACTUALIZAR: Si existe, lo reactivamos
            existing_config.end_time = None
            existing_config.status = "running"

            session.add(existing_config)
            session.commit()
            session.refresh(existing_config)
            return existing_config

        # 3. SI NO EXISTE, crear e insertar
        db_config = DeviceConfig.model_validate(full_data)
        db_config.status = "running"
        db_config.end_time = None 

        session.add(db_config)
        session.commit()
        session.refresh(db_config)
        return db_config


def insert_batch_readings(payload: dict, config_id: UUID):
    """
    Inserta un lote de lecturas vinculadas a una configuración específica.
    """
    # 1. Extraemos el time general del payload
    # Si la Radxa lo envía, lo usamos; si no, datetime.utcnow()
    read_time = datetime.fromisoformat(payload["time"])
    
    # 2. Creamos la lista de objetos SensorReading
    readings_to_insert = []

    for address, label, val in payload["batch_data"]:
        reading = SensorReading(
            time=read_time,
            config_id=config_id,
            register_address=address,
            label=label,
            value=val  # Aquí el 'null' del JSON entra como 'None'
        )
        readings_to_insert.append(reading)

    # 3. Inserción masiva
    with Session(engine) as session:
        session.add_all(readings_to_insert)
        session.commit()
        return len(readings_to_insert)


def finalize_device_config(device_source: str, api_tag: str):
    """
    Busca la configuración activa y le asigna el end_time actual.
    """
    with Session(engine) as session:
        statement = select(DeviceConfig).where(
            DeviceConfig.device_source == device_source,
            DeviceConfig.api_tag == api_tag
        )
        db_config = session.exec(statement).first()

        if db_config:
            db_config.end_time = datetime.now(timezone.utc)
            db_config.status = "stopped"  # Cambiamos el estado a detenido
            session.add(db_config)
            session.commit()
            session.refresh(db_config)
            return db_config
        return None


# --- Endpoints ---

@app.post("/token")
def login_for_access_token(device_source: str, secret: str):
    if secret != settings.secret_key:
        raise credentials_exception
    access_token = create_access_token(data={"sub": device_source})
    return {"access_token": access_token, "token_type": "bearer"}
    

@app.post("/config")
async def receive_config(payload: dict, token: str = Depends(auth_scheme)):
    try:
        new_config = get_or_create_config(payload)

        # Crear sesión DeviceSessionManager
        session_state.add_or_update_session(
            device_source=new_config.device_source,
            api_tag=new_config.api_tag,
            config_id=new_config.id
        )
        return {"status": "success", "id": new_config.id}
    except Exception as e:
        print(f"Insert Device Error: {e}")
        return {"status": "error", "detail": str(e)}


@app.post("/data/{device_source}")
async def receive_data(device_source: str, payload: dict, token: str = Depends(auth_scheme)):
    # Verificamos cuántos registros se insertaron
    config_id = session_state.get_config_id(
        device_source=payload['device_source'],
        api_tag=payload['api_tag']
    )
    if config_id is None:
        recovered_config = get_config(payload)

        # Update sesión DeviceSessionManager, API restored...
        session_state.add_or_update_session(
            device_source=recovered_config.device_source,
            api_tag=recovered_config.api_tag,
            config_id=recovered_config.id
        )
        config_id = recovered_config.id

    count = insert_batch_readings(payload, config_id)
    return {
        "status": "success",
        "inserted": count,
        "device": payload["device_source"]
    }


@app.post("/stop_reading/{device_source}")
def stop_reading(device_source, payload: dict, token: str = Depends(auth_scheme)):
    api_tag = payload["api_tag"]
    # 1. Actualizar Base de Datos (Persistencia)
    closed_config = finalize_device_config(device_source, api_tag)

    if closed_config:
        # 2. Limpiar Memoria (Caché en tiempo de ejecución)
        # Suponiendo que añadimos un método 'remove' a tu clase GlobalSessionState
        session_state.remove_session(device_source, api_tag)

        return {"status": "success", "message": f"Config {closed_config.id} cerrada a las {closed_config.end_time}"}
    return {"status": "error", "message": "No se encontró sesión activa para cerrar"}


@app.get("/get/{device_source}")
def get_trials(device_source, token: str = Depends(auth_scheme)):
        
    with Session(engine) as session:
        # 1. Creamos la sentencia de selección
        statement = select(DeviceConfig).where(DeviceConfig.device_source==device_source)

        # 2. Ejecutamos y obtenemos los resultados
        results = session.exec(statement)

        # 3. Convertimos a una lista de objetos DeviceConfig
        configs = results.all()
        return configs


# NO esta scurizado porque viene de grafana
@app.post("/schedule_trial/{device_source}")
def schedule_trial(form_data: ScheduleTrialsForm, device_source):
    with Session(engine) as session:

        db_trial = ScheduleTrials(
            name_trial=form_data.name_trial,
            start_time=form_data.start_time,
            duration=form_data.duration,
            status=TrialStatus.PENDING,
            device_source=device_source
        )
        session.add(db_trial)
        session.commit()
        session.refresh(db_trial)
        return db_trial


@app.get("/pending_trials/{device_source}")
async def pending_trials(device_source, token: str = Depends(auth_scheme)):

    with Session(engine) as session:
        statement = select(ScheduleTrials).where(
            ScheduleTrials.status==TrialStatus.PENDING)
        results = session.exec(statement)
        configs = results.all()
        return configs


@app.patch("/update_trial/{trial_id}")
async def update_trial_status(trial_id:UUID,
    status: TrialStatus = Body(..., embed=True), token: str = Depends(auth_scheme)):

    with Session(engine) as session:
        # 1. Buscar el ensayo por ID
        db_trial = session.get(ScheduleTrials, trial_id)
        if not db_trial:
            raise HTTPException(status_code=404, detail="Ensayo no encontrado")

        db_trial.status = status

        # 3. Guardar cambios
        session.add(db_trial)
        session.commit()
        session.refresh(db_trial)

        print(f"[*] Ensayo {trial_id} actualizado a {status}")
        return db_trial


@app.delete("/delete_config/{config_id}")
async def delete_config(
    config_id: UUID,
    token: str = Depends(auth_scheme)
):
    """
    Elimina una configuración de dispositivo y sus lecturas asociadas.
    """
    with Session(engine) as session:
        # 1. Buscar el recurso
        device = session.get(DeviceConfig, config_id)

        if not device:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Configuración con ID {config_id} no encontrada"
            )

        # 2. Eliminar (Si configuraste el cascade en el modelo, esto borra las lecturas)
        try:
            session.delete(device)
            session.commit()
        except Exception as e:
            session.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Error interno al intentar eliminar el registro"
            )

        return {"message": f"Dispositivo {config_id} y sus datos han sido eliminados."}
