from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
import importlib
import inspect
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from loatiendo_api.config import settings
from loatiendo_api.db import engine
from loatiendo_api.routers import auth, incidencias, seguimiento, webhook
from loatiendo_api.services.agent_bridge import AgentBridge


async def _cargar_grafo_loatiendo_agent() -> Any | None:
    """Intenta construir y compilar el grafo de loatiendo_agent si está disponible."""
    candidatos = [
        ("loatiendo_agent.graph", ("build_graph", "create_graph", "compile_graph", "get_graph")),
        ("loatiendo_agent", ("build_graph", "create_graph", "compile_graph", "get_graph")),
    ]
    for module_name, attr_names in candidatos:
        try:
            mod = importlib.import_module(module_name)
        except ImportError:
            continue

        for attr_name in attr_names:
            factory = getattr(mod, attr_name, None)
            if callable(factory):
                result = factory()
                if inspect.isawaitable(result):
                    result = await result
                return result

        graph_obj = getattr(mod, "graph", None)
        if graph_obj is not None:
            return graph_obj

    return None


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    grafo = await _cargar_grafo_loatiendo_agent()
    app.state.agent_bridge = AgentBridge(grafo) if grafo is not None else None
    try:
        yield
    finally:
        await engine.dispose()


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        lifespan=lifespan,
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