from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from pydantic import BaseModel, ValidationError

from loatiendo_api.config import Settings, settings as default_settings


class TokenPayload(BaseModel):
    sub: UUID          # usuarios_despacho.id
    despacho_id: UUID  # despachos.id
    rol: str           # admin | gestor | lectura
    exp: datetime


def crear_access_token(
    usuario_id: UUID,
    despacho_id: UUID,
    rol: str,
    expires_delta: timedelta | None = None,
    settings: Settings = default_settings,
) -> str:
    expire = datetime.now(UTC) + (
        expires_delta or timedelta(minutes=settings.jwt_access_token_expire_minutes)
    )
    payload = {
        "sub": str(usuario_id),
        "despacho_id": str(despacho_id),
        "rol": rol,
        "exp": expire,
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decodificar_access_token(
    token: str,
    settings: Settings = default_settings,
) -> TokenPayload | None:
    try:
        raw = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
        return TokenPayload(**raw)
    except (jwt.PyJWTError, ValidationError, TypeError, ValueError):
        return None