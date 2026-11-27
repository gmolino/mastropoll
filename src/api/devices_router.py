from datetime import datetime, timezone, timedelta
from uuid import UUID
from jose import jwt
from pydantic import BaseModel
import asyncio
from fastapi import Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer

from asyncua import Client, ua

from sqlmodel import Session, create_engine, SQLModel, select
from src.core.database import DB_URL, engine
from src.core.config import settings
from src.api.schemas import (
    GlobalSessionState
)
from src.models.models import (
    DataCompaign,
    Devices,
    Registers,
    Channels,
    Files,
    get_sensor_reading_model
    )

from src.core.logger import (
    setup_custom_logger
)
from typing import Literal
from fastapi import APIRouter

# Definimos el router. 'tags' ayuda a organizar la documentación interactiva (/docs)
router = APIRouter(
    prefix="",
    tags=["Devices"]
)

logger = setup_custom_logger("API_Server")
auth_scheme = HTTPBearer()

credentials_exception = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Token not valid",
    headers={"WWW-Authenticate": "Bearer"},
)

URL_OPCUA = "opc.tcp://127.0.0.1:4840/freeopcua/server/"

# ---------- Models ----------
class CommandIn(BaseModel):
    ns: int
    i: int
    value: Literal[0, 1]

class CommandOut(BaseModel):
    node_id: str
    value: int
    status: str = "sent"

async def send_command_coil(status: int, url: str, ns: int, i: int):
    node_id = f"ns={ns};i={i}"
    client = Client(url=url)

    async with client:
        nodo_rele = client.get_node(node_id)
        # Int64 explícito: debe coincidir con el tipo con el que se creó el nodo
        try:
            await nodo_rele.write_value(ua.Variant(status, ua.VariantType.Int64))
            print(f"⚡ Comando enviado con éxito: {status} ({node_id})")
        except ConnectionRefusedError as exc:
            raise HTTPException(502, f"Server unreachable: {exc}")


def create_access_token(data: dict):
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_expire_minutes)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.secret_key, algorithm=settings.algorithm)


def get_session():
    """Generador para usar con Dependency Injection en FastAPI"""
    with Session(engine) as session:
        yield session


def get_config(payload:dict):
    with Session(engine) as session:
        # 2. BUSCAR si ya existe
        statement = select(DataCompaign).where(
            DataCompaign.node_source == payload["node_source"],
            DataCompaign.api_tag == payload["api_tag"]
        )
        existing_config = session.exec(statement).first()
    return existing_config


def get_or_create_config(payload: dict):
    full_data = {**payload, **payload["modbus_config"]}

    with Session(engine) as session:
        # 2. BUSCAR si ya existe
        statement = select(DataCompaign).where(
            DataCompaign.node_source == full_data["node_source"],
            DataCompaign.api_tag == full_data["api_tag"],
            DataCompaign.data_table == full_data["data_table"]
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
        try:
            db_config = DataCompaign.model_validate(full_data)
            db_config.status = "running"
            db_config.end_time = None 

            session.add(db_config)
            session.commit()
            session.refresh(db_config)
        except Exception as e:
            print("ERROR ", e)
        return db_config


def insert_mapping(payload: dict):
    with Session(engine) as session:
        try:
            current_checksum = payload.get('checksum')

            # VALIDACIÓN CRÍTICA: Si file_checksum es None, return
            if current_checksum is None:
                return

            # 2. Buscar o crear Archivo
            statement = select(Files).where(Files.checksum == current_checksum)
            existing_file = session.exec(statement).first()
            if existing_file:
                return existing_file

            file_obj = Files(
                file_name=payload.get('file_name'),
                checksum=current_checksum
            )
            session.add(file_obj)
            session.commit()
            session.flush()

            for device in payload.get('devices'):
                # 3. Dispositivo
                device_obj = Devices(
                    reference=device['reference'],
                    gateway=device['gateway'],
                    loop=device['loop'],
                    file_id=file_obj.id
                )
                session.add(device_obj)
                session.flush()

                # 4. Registros y Canales
                for reg_device in device.get('registers', []):
                    register_obj = Registers(
                        address=reg_device['address'],
                        type=reg_device['type'],
                        count=reg_device['count'],
                        device_id=device_obj.id
                    )
                    session.add(register_obj)
                    session.flush()

                    for channel in reg_device.get('channels', []):
                        # Mapeo cuidadoso de nombres (JSON 'min' -> Modelo 'min_val')
                        channel_obj = Channels(
                            channel=channel['channel'],
                            item=channel['item'],
                            bits=channel.get('bits', 16),
                            signed=channel.get('signed', False),
                            scale=channel.get('scale', 1.0),
                            unit=channel.get('unit'),
                            formula=channel.get('formula'),
                            min_val=channel.get('min'), # Ajuste aquí
                            max_val=channel.get('max'), # Ajuste aquí
                            register_id=register_obj.id
                        )
                        session.add(channel_obj)

                session.commit()
                logger.info(f"Device '{device['reference']}' inserted success")

        except Exception as e:
            session.rollback()
            logger.error("Fallo crítico en la inserción de configuración", exc_info=True)
            raise


def insert_batch_readings(payload: dict, config_id: UUID, model):
    """
    Inserta un lote de lecturas vinculadas a una configuración específica.
    """
    # 1. Extraemos el time general del payload
    # Si la Radxa lo envía, lo usamos; si no, datetime.utcnow()
    read_time = datetime.fromisoformat(payload["time"])
    
    # 2. Creamos la lista de objetos SensorReading
    readings_to_insert = []

    for address, label, val in payload["batch_data"]:
        reading = model(
            time=read_time,
            config_id=config_id,
            register_address=address,
            label=label,
            value=val  # Aquí el 'null' del JSON entra como 'None'
        )
        readings_to_insert.append(reading)

    # 3. Inserción masiva
    with Session(engine) as session:

        # 💡 LA LÍNEA CLAVE:
        # Ejecuta un "CREATE TABLE IF NOT EXISTS" en PostgreSQL para este modelo.
        # Gracias a 'checkfirst=True', si la tabla ya existe, no hace nada (cero penalización).
        model.__table__.create(bind=engine, checkfirst=True)

        session.add_all(readings_to_insert)
        session.commit()
        return len(readings_to_insert)


def finalize_device_config(node_source: str, api_tag: str, data_table):
    """
    Busca la configuración activa y le asigna el end_time actual.
    """
    with Session(engine) as session:
        statement = select(DataCompaign).where(
            DataCompaign.node_source == node_source,
            DataCompaign.api_tag == api_tag,
            DataCompaign.data_table == data_table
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


# Instancia global que vivirá en tu API
session_state = GlobalSessionState()

# --- Endpoints ---

@router.post("/token")
def login_for_access_token(node_source: str, secret: str):
    if secret != settings.secret_key:
        raise credentials_exception
    access_token = create_access_token(data={"sub": node_source})
    return {"access_token": access_token, "token_type": "bearer"}
    

@router.post("/config")
async def receive_config(payload: dict, token: str = Depends(auth_scheme)):
    #Inserta mapping en base de datos
    insert_mapping(payload['modbus_config'])

    try:
        new_config = get_or_create_config(payload)
        # Crear sesión DeviceSessionManager
        session_state.add_or_update_session(
            node_source=new_config.node_source,
            api_tag=new_config.api_tag,
            config_id=new_config.id,
            data_table=payload.get('data_table')
        )
        return {"status": "success", "id": new_config.id}
    except Exception as e:
        print(f"Insert Device Error: {e}")
        return {"status": "error", "detail": str(e)}


@router.post("/data/{node_source}")
async def receive_data(node_source: str, payload: dict, token: str = Depends(auth_scheme)):
    data_table = payload.get('data_table')
    if not data_table:
        raise HTTPException(status_code=400, detail="El payload debe incluir 'data_table'")

    SensorReadingModel = get_sensor_reading_model(data_table)

    # Verificamos cuántos registros se insertaron
    config_id = session_state.get_config_id(
        node_source=node_source,
        api_tag=payload['api_tag'],
        data_table=data_table
    )
    if config_id is None:
        recovered_config = get_config(payload)
        # Update sesión DeviceSessionManager, API restored...
        session_state.add_or_update_session(
            node_source=recovered_config.node_source,
            api_tag=recovered_config.api_tag,
            config_id=recovered_config.id
        )
        config_id = recovered_config.id

    count = insert_batch_readings(payload, config_id, model=SensorReadingModel)

    return {
        "status": "success",
        "inserted": count,
        "device": payload["node_source"]
    }


@router.post("/stop_reading/{node_source}")
def stop_reading(node_source, payload: dict, token: str = Depends(auth_scheme)):
    api_tag = payload["api_tag"]
    data_table = payload["data_table"]

    # 1. Actualizar Base de Datos (Persistencia)
    closed_config = finalize_device_config(node_source, api_tag, data_table)

    if closed_config:
        # 2. Limpiar Memoria (Caché en tiempo de ejecución)
        # Suponiendo que añadimos un método 'remove' a tu clase GlobalSessionState
        session_state.remove_session(node_source, api_tag)

        return {"status": "success", "message": f"Config {closed_config.id} cerrada a las {closed_config.end_time}"}
    return {"status": "error", "message": "No se encontró sesión activa para cerrar"}


@router.post("/coil_command/{node_source}", response_model=CommandOut)
async def send_command(
    node_source: str,
    cmd: CommandIn,
    token: str = Depends(auth_scheme),
):
    try:
        await asyncio.wait_for(
            send_command_coil(cmd.value, URL_OPCUA, cmd.ns, cmd.i),
            timeout=5,
        )
    except asyncio.TimeoutError:
        raise HTTPException(504, "OPC UA server did not respond in time")
    except ua.UaStatusCodeError as exc:
        # BadNodeIdUnknown, BadNotWritable, BadTypeMismatch...
        raise HTTPException(400, f"OPC UA rejected the command: {exc}")
    except (ConnectionError, OSError) as exc:
        logger.exception("Cannot reach the OPC UA server")
        raise HTTPException(502, f"OPC UA server unreachable: {exc}")

    return CommandOut(node_id=f"ns={cmd.ns};i={cmd.i}", value=cmd.value)


@router.get("/get_configs/{node_source}")
def get_trials(node_source, token: str = Depends(auth_scheme)):
        
    with Session(engine) as session:
        # 1. Creamos la sentencia de selección
        statement = select(DataCompaign).where(DataCompaign.node_source==node_source)

        # 2. Ejecutamos y obtenemos los resultados
        results = session.exec(statement)

        # 3. Convertimos a una lista de objetos DataCompaign
        configs = results.all()
        return configs


@router.delete("/delete_config/{config_id}")
async def delete_config(
    config_id: UUID,
    token: str = Depends(auth_scheme)
):
    """
    Elimina una configuración de dispositivo y sus lecturas asociadas.
    """
    with Session(engine) as session:
        # 1. Buscar el recurso
        device = session.get(DataCompaign, config_id)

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
