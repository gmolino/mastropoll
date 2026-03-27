# database.py
import os
from sqlmodel import create_engine, Session, SQLModel
from src.core.config import settings
from src.models.models import SensorReading

# Puedes usar variables de entorno para no hardcodear credenciales
DB_URL = os.getenv(
    "DATABASE_URL",
    f"postgresql+psycopg://{settings.user}:{settings.password}@{settings.server}:{settings.port}/{settings.db}"
)

engine = create_engine(
    DB_URL,
    echo=False,
    pool_size=5,    # Mantiene 5 conexiones abiertas para mayor velocidad
    max_overflow=10 # Permite hasta 10 conexiones extra en picos de carga
)

# Crea la tabla de valores con el nombre en el config si no existe
SensorReading.__table__.create(engine, checkfirst=True)


def get_session():
    """Generador para usar con Dependency Injection en FastAPI"""
    with Session(engine) as session:
        yield session