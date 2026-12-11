# loatiendo_api/services/agent_bridge.py
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from langchain_core.messages import HumanMessage

from loatiendo_api.schemas.common import AccionHITL, EstadoIncidencia
from loatiendo_api.schemas.webhook import WebhookEntradaRequest


@dataclass
class ResultadoGrafo:
    thread_id: str
    incidencia_id: UUID | None
    codigo_visible: str | None
    estado_actual: EstadoIncidencia | None
    respuesta_conversacional: str
    token_seguimiento: str | None
    tracking_url: str | None
    requiere_revision_humana: bool


class AgentBridge:
    """Puente único entre FastAPI y el grafo compilado de loatiendo_agent."""

    def __init__(self, graph: Any) -> None:
        self.graph = graph

    async def ejecutar_turno_webhook(
        self,
        payload: WebhookEntradaRequest,
        thread_id: str,
    ) -> ResultadoGrafo:
        config = {"configurable": {"thread_id": thread_id}}

        adjuntos_entrantes = [
            {
                "tipo": adj.tipo.value,
                "storage_key": adj.url,
                "url_publica_o_firmada": adj.url,
                "nombre_archivo": adj.nombre_archivo,
                "mime_type": adj.mime_type,
                "tamano_bytes": adj.tamano_bytes,
                "duracion_segundos": adj.duracion_segundos,
                "subida_por": "vecino",
            }
            for adj in payload.adjuntos
        ]

        input_state: dict[str, Any] = {
            "messages": [HumanMessage(content=payload.mensaje_texto)],
            "adjuntos_entrantes": adjuntos_entrantes,
            "despacho_id": str(payload.despacho_id) if payload.despacho_id else "",
            "usuario_despacho_id": None,
            "comunidad_id": str(payload.comunidad_id) if payload.comunidad_id else None,
            "canal": payload.canal.value,
            "vecino_nombre": payload.vecino_nombre,
            "vecino_contacto": payload.remitente_contacto,
            "vecino_vivienda": payload.vecino_vivienda,
            "descripcion": payload.mensaje_texto or None,
        }

        state_out = await self.graph.ainvoke(input_state, config=config)
        return self._mapear_estado(thread_id, state_out)

    async def reanudar_hitl(
        self,
        thread_id: str,
        accion: AccionHITL,
        usuario_id: UUID,
        comentario: str | None = None,
        ajustes_parte: dict[str, Any] | None = None,
    ) -> ResultadoGrafo:
        from langgraph.types import Command

        config = {"configurable": {"thread_id": thread_id}}
        resume_payload: dict[str, Any] = {
            "accion_humana": accion.value,
            "usuario_despacho_id": str(usuario_id),
            "notas_humanas": comentario,
        }
        if ajustes_parte:
            resume_payload["edicion_parte"] = ajustes_parte

        state_out = await self.graph.ainvoke(Command(resume=resume_payload), config=config)
        return self._mapear_estado(thread_id, state_out)

    def _extraer_ultima_respuesta(self, state: dict[str, Any]) -> str:
        messages = state.get("messages") or []
        for msg in reversed(messages):
            msg_type = getattr(msg, "type", None)
            if msg_type == "ai":
                content = getattr(msg, "content", "")
                if isinstance(content, str) and content.strip():
                    return content.strip()
        return "Hemos recibido tu aviso y lo estamos gestionando."

    def _mapear_estado(self, thread_id: str, state: dict[str, Any]) -> ResultadoGrafo:
        inc_id_raw = state.get("incidencia_id")
        estado_raw = state.get("estado")

        return ResultadoGrafo(
            thread_id=thread_id,
            incidencia_id=UUID(str(inc_id_raw)) if inc_id_raw else None,
            codigo_visible=state.get("codigo_visible"),
            estado_actual=EstadoIncidencia(estado_raw) if estado_raw else None,
            respuesta_conversacional=self._extraer_ultima_respuesta(state),
            token_seguimiento=state.get("token_seguimiento"),
            tracking_url=state.get("tracking_url"),
            requiere_revision_humana=bool(state.get("requiere_revision_humana", False)),
        )