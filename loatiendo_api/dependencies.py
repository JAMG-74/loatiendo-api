from collections.abc import AsyncGenerator
from dataclasses import dataclass
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from loatiendo_api.db import public_session, rls_session
from loatiendo_api.security import TokenPayload, decodificar_access_token
from loatiendo_api.services.agent_bridge import AgentBridge
from loatiendo_api.services.incidencias_service import IncidenciasService
from loatiendo_api.services.seguimiento_service import SeguimientoService
from loatiendo_api.services.webhook_service import WebhookService

bearer_scheme = HTTPBearer(auto_error=True)


@dataclass(frozen=True)
class UsuarioActual:
    id: UUID
    despacho_id: UUID
    nombre_completo: str
    email: str
    rol: str


async def get_token_payload(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
) -> TokenPayload:
    try:
        return decodificar_access_token(credentials.credentials)
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token expirado",
        )
    except (jwt.InvalidTokenError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token inválido",
        )


async def get_rls_db(
    token: TokenPayload = Depends(get_token_payload),
) -> AsyncGenerator[AsyncSession, None]:
    async with rls_session(
        despacho_id=token.despacho_id,
        usuario_id=token.sub,
    ) as session:
        yield session


async def get_current_user(
    token: TokenPayload = Depends(get_token_payload),
    db: AsyncSession = Depends(get_rls_db),
) -> UsuarioActual:
    row = (
        await db.execute(
            text(
                """
                SELECT u.id, u.despacho_id, u.nombre_completo, u.email, u.rol::text AS rol
                FROM usuarios_despacho u
                JOIN despachos d ON d.id = u.despacho_id
                WHERE u.id = :usuario_id
                  AND u.activo = TRUE
                  AND d.licencia_activa = TRUE
                """
            ),
            {"usuario_id": str(token.sub)},
        )
    ).mappings().first()

    if not row:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuario inactivo o licencia de despacho suspendida",
        )

    return UsuarioActual(
        id=row["id"],
        despacho_id=row["despacho_id"],
        nombre_completo=row["nombre_completo"],
        email=row["email"],
        rol=row["rol"],
    )


async def get_public_db() -> AsyncGenerator[AsyncSession, None]:
    async with public_session() as session:
        yield session


async def get_seguimiento_service(
    db: AsyncSession = Depends(get_public_db),
) -> SeguimientoService:
    return SeguimientoService(db)


async def get_incidencias_service(
    db: AsyncSession = Depends(get_rls_db),
    usuario: UsuarioActual = Depends(get_current_user),
) -> IncidenciasService:
    return IncidenciasService(db=db, usuario=usuario)


async def get_agent_bridge(request: Request) -> AgentBridge:
    bridge: AgentBridge | None = getattr(request.app.state, "agent_bridge", None)
    if bridge is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="El grafo de LangGraph (loatiendo_agent) no está inicializado",
        )
    return bridge


async def get_webhook_service(
    bridge: AgentBridge = Depends(get_agent_bridge),
) -> WebhookService:
    return WebhookService(bridge)