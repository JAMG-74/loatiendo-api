from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from loatiendo_api.config import settings

engine = create_async_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=20,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


@asynccontextmanager
async def rls_session(
    despacho_id: UUID,
    usuario_id: UUID | None = None,
) -> AsyncGenerator[AsyncSession, None]:
    """Abre una transacción bajo el rol loatiendo_app fijando las variables RLS locales."""
    async with AsyncSessionLocal() as session:
        async with session.begin():
            await session.execute(
                text("SELECT set_config('app.current_despacho_id', :despacho_id, true)"),
                {"despacho_id": str(despacho_id)},
            )
            await session.execute(
                text("SELECT set_config('app.current_usuario_despacho_id', :usuario_id, true)"),
                {"usuario_id": str(usuario_id) if usuario_id else ""},
            )
            yield session


@asynccontextmanager
async def public_session() -> AsyncGenerator[AsyncSession, None]:
    """Sesión sin tenant activo para endpoints públicos (ej. obtener_seguimiento_publico)."""
    async with AsyncSessionLocal() as session:
        async with session.begin():
            yield session