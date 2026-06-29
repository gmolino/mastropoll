# database.py
import os
from sqlmodel import create_engine, Session, SQLModel
from src.core.config import settings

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

def get_session():
    """Generador para usar con Dependency Injection en FastAPI"""
    with Session(engine) as session:
        yield session