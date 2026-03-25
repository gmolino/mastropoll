import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, IPvAnyAddress


BASE_DIR = Path(__file__).resolve().parent

class SensorSettings(BaseSettings):

    secret_key: str = Field(
        alias="SECRET_KEY") # Genera una con: openssl rand -hex 32
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24 * 7 # 1 semana para los sensores

    node_source: str = Field(alias="NODE_SOURCE")
    api_url: str = Field(alias="API_URL")
    
    user: str = Field(alias="PGSQL_USER", default="postgres")
    password: str = Field(alias="PGSQL_PASSWORD")
    server: str = Field(alias="PGSQL_HOST")
    port: int = Field(alias="PGSQL_PORT", default="5432")
    db: str = Field(alias="PGSQL_DATABASE")

    data_table: str = Field(alias="DATA_TABLE")
    model_config = SettingsConfigDict(
        # Esto construye la ruta absoluta al .env
        env_file=os.path.join(BASE_DIR, ".env"),
        env_file_encoding="utf-8",
        extra="ignore"
    )

    watchdog_command: str = "./mastropoll -a1 -r2048 -c16 192.168.2.88 -b32 --float -i10"

    decimals: int = 3

# Instanciamos la configuración
settings = SensorSettings()
