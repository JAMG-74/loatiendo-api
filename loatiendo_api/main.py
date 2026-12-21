from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
import os
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from loatiendo_api.config import settings
from loatiendo_api.db import engine
from loatiendo_api.routers import auth, incidencias, seguimiento, webhook
from loatiendo_api.services.agent_bridge import AgentBridge


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    agent_url = (
        getattr(settings, "agent_service_url", None)
        or os.getenv("AGENT_SERVICE_URL", "http://agent:8001")
    ).strip()
    app.state.agent_bridge = AgentBridge(agent_url) if agent_url else None
    try:
        yield
    finally:
        await engine.dispose()


def create_app() -> FastAPI:
    es_produccion = settings.environment.strip().lower() in {"production", "prod"}

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None if es_produccion else "/docs",
        redoc_url=None if es_produccion else "/redoc",
        openapi_url=None if es_produccion else "/openapi.json",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health", tags=["Salud"])
    async def healthcheck() -> dict[str, Any]:
        return {
            "status": "ok",
            "app": settings.app_name,
            "environment": settings.environment,
            "agent_loaded": app.state.agent_bridge is not None,
        }

    app.include_router(auth.router, prefix=settings.api_v1_prefix)
    app.include_router(webhook.router, prefix=settings.api_v1_prefix)
    app.include_router(seguimiento.router, prefix=settings.api_v1_prefix)
    app.include_router(incidencias.router, prefix=settings.api_v1_prefix)

    return app


app = create_app()