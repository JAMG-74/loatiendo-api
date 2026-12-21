from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import text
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


async def _verificar_estado_sesion(
    usuario_id: UUID,
    despacho_id: UUID,
) -> tuple[str, str, bool, bool]:
    async with public_session() as db:
        await db.execute(
            text("SELECT set_config('app.current_despacho_id', :despacho_id, true)"),
            {"despacho_id": str(despacho_id)},
        )
        row = (
            await db.execute(
                text(
                    """
                    SELECT
                        u.nombre_completo,
                        u.email,
                        u.activo AS usuario_activo,
                        d.licencia_activa
                    FROM usuarios_despacho u
                    JOIN despachos d ON d.id = u.despacho_id
                    WHERE u.id = :usuario_id
                      AND u.despacho_id = :despacho_id
                    """
                ),
                {
                    "usuario_id": str(usuario_id),
                    "despacho_id": str(despacho_id),
                },
            )
        ).mappings().first()

    if not row:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuario o despacho no encontrado",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return (
        str(row["nombre_completo"]),
        str(row["email"]),
        bool(row["usuario_activo"]),
        bool(row["licencia_activa"]),
    )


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

    nombre_completo, email, usuario_activo, licencia_activa = await _verificar_estado_sesion(
        usuario_id=payload.sub,
        despacho_id=payload.despacho_id,
    )

    if not usuario_activo:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuario inactivo o revocado",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not licencia_activa:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="La licencia del despacho no está activa",
        )

    return UsuarioActual(
        id=payload.sub,
        despacho_id=payload.despacho_id,
        nombre_completo=nombre_completo,
        email=email,
        rol=payload.rol,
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


def get_optional_agent_bridge(request: Request) -> AgentBridge | None:
    return getattr(request.app.state, "agent_bridge", None)


async def get_seguimiento_service(
    session: AsyncSession = Depends(get_public_db),
    settings: Settings = Depends(get_settings),
) -> SeguimientoService:
    return SeguimientoService(session=session, settings=settings)


async def get_incidencias_service(
    session: AsyncSession = Depends(get_db),
    usuario: UsuarioActual = Depends(get_current_user),
    agent_bridge: AgentBridge | None = Depends(get_optional_agent_bridge),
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
