# database.py
import os
from sqlmodel import create_engine, Session


user = os.getenv("PGSQL_USER", "postgres")
password = os.getenv("PGSQL_PASSWORD", "timescalespass")
server = os.getenv("PGSQL_HOST", "172.21.0.5")
port = os.getenv("PGSQL_PORT", "5432")
db = os.getenv("PGSQL_DATABASE", "oven_noblejas")

# Puedes usar variables de entorno para no hardcodear credenciales
DB_URL = os.getenv(
    "DATABASE_URL", 
    f"postgresql+psycopg://{user}:{password}@{server}:{port}/{db}"
)

engine = create_engine(DB_URL, echo=False)

def get_session():
    """Generador para usar con Dependency Injection en FastAPI"""
    with Session(engine) as session:
        yield session