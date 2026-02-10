import jwt
from datetime import datetime, timezone
from typing import Dict, Optional
from pydantic import BaseModel, HttpUrl
import httpx
from src.core.config import settings


class AuthClient(BaseModel):
    token: Optional[str] = None

    async def _is_token_expired(self) -> bool:
        """Comprueba si el token actual ha expirado o está cerca de hacerlo"""
        if not self.token:
            return True
        try:
            # decode sin verificar firma solo para leer la expiración (exp)
            payload = jwt.decode(self.token, options={"verify_signature": False})
            exp = payload.get("exp")
            if not exp:
                return True
            
            # Margen de seguridad de 30 segundos
            return datetime.now(timezone.utc).timestamp() > (exp - 30)
        except Exception:
            return True

    async def get_auth_header(self) -> Dict[str, str]:

        if await self._is_token_expired():
            await self.login()

        if self.token:
            return {
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json",
                "X-Device-ID": settings.device_source
            }
        return {}
    

    async def login(self):
        """Solicita un nuevo token usando un cliente asíncrono"""
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{settings.api_url}/token", 
                params={"device_source": settings.device_source, "secret": settings.secret_key}
            )
            if response.status_code == 200:
                self.token = response.json()["access_token"]
            else:
                print ("401 Client Error: Unauthorized")
                self.token = None
