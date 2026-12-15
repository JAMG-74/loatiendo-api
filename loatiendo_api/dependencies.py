from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from loatiendo_api.config import Settings, get_settings
from loatiendo_api.db import AsyncSessionLocal, public_session, rls_session
from loatiendo_api.models import UsuarioActual
from loatiendo_api.security import decodificar_access_token
from loatiendo_api.services.agent_bridge import AgentBridge
from loatiendo_api.services.incidencias_service import IncidenciasService
from loatiendo_api.services.seguimiento_service import SeguimientoService
from loatiendo_api.services.webhook_service import WebhookService

_bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    settings: Settings = Depends(get_settings),
) -> UsuarioActual:
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales de autenticación ausentes",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decodificar_access_token(credentials.credentials, settings=settings)
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token inválido o expirado",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        usuario_id = UUID(str(payload["sub"]))
        despacho_id = UUID(str(payload["despacho_id"]))
        rol = str(payload["rol"])
        nombre_completo = str(payload.get("nombre_completo") or payload.get("email") or "Usuario")
        email = str(payload.get("email") or "")
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Payload de token incompleto",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    return UsuarioActual(
        id=usuario_id,
        despacho_id=despacho_id,
        nombre_completo=nombre_completo,
        email=email,
        rol=rol,
    )


async def get_db(
    usuario: UsuarioActual = Depends(get_current_user),
) -> AsyncIterator[AsyncSession]:
    async with rls_session(despacho_id=usuario.despacho_id, usuario_id=usuario.id) as session:
        yield session


async def get_public_db() -> AsyncIterator[AsyncSession]:
    async with public_session() as session:
        yield session


async def get_system_db() -> AsyncIterator[AsyncSession]:
    async with AsyncSessionLocal() as session:
        async with session.begin():
            yield session


def get_agent_bridge(request: Request) -> AgentBridge:
    bridge = getattr(request.app.state, "agent_bridge", None)
    if bridge is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Motor de agente no inicializado",
        )
    return bridge


async def get_seguimiento_service(
    session: AsyncSession = Depends(get_public_db),
    settings: Settings = Depends(get_settings),
) -> SeguimientoService:
    return SeguimientoService(session=session, settings=settings)


async def get_incidencias_service(
    session: AsyncSession = Depends(get_db),
    usuario: UsuarioActual = Depends(get_current_user),
    agent_bridge: AgentBridge = Depends(get_agent_bridge),
    settings: Settings = Depends(get_settings),
) -> IncidenciasService:
    return IncidenciasService(
        session=session,
        usuario=usuario,
        agent_bridge=agent_bridge,
        settings=settings,
    )


async def get_webhook_service(
    session: AsyncSession = Depends(get_system_db),
    agent_bridge: AgentBridge = Depends(get_agent_bridge),
    settings: Settings = Depends(get_settings),
) -> WebhookService:
    return WebhookService(
        session=session,
        agent_bridge=agent_bridge,
        settings=settings,
    )


def build_agent_bridge_from_graph(compiled_graph: Any) -> AgentBridge:
    return AgentBridge(compiled_graph=compiled_graph)