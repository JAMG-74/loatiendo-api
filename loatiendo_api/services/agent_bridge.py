from dataclasses import dataclass
from typing import Any
from uuid import UUID

from loatiendo_api.schemas.common import AccionHITL, EstadoIncidencia
from loatiendo_api.schemas.webhook import WebhookEntradaRequest


@dataclass
class ResultadoGrafo:
    thread_id: str
    incidencia_id: UUID | None
    codigo_visible: str | None
    estado_actual: EstadoIncidencia
    respuesta_conversacional: str
    token_seguimiento: str | None = None
    tracking_url: str | None = None
    requiere_revision_humana: bool = False


def _construir_mensaje_usuario(texto: str) -> Any:
    try:
        from langchain_core.messages import HumanMessage

        return HumanMessage(content=texto)
    except ImportError:
        return {"role": "user", "content": texto}


def _extraer_texto_mensaje(mensaje: Any) -> str:
    if isinstance(mensaje, dict):
        contenido = mensaje.get("content", "")
    else:
        contenido = getattr(mensaje, "content", "")

    if isinstance(contenido, str):
        return contenido.strip()
    if isinstance(contenido, list):
        partes: list[str] = []
        for bloque in contenido:
            if isinstance(bloque, str):
                partes.append(bloque)
            elif isinstance(bloque, dict) and isinstance(bloque.get("text"), str):
                partes.append(bloque["text"])
        return "".join(partes).strip()
    return str(contenido).strip()


class AgentBridge:
    def __init__(self, compiled_graph: Any) -> None:
        self.graph = compiled_graph

    async def ejecutar_turno_webhook(
        self,
        payload: WebhookEntradaRequest,
        thread_id: str,
    ) -> ResultadoGrafo:
        estado_entrada: dict[str, Any] = {
            "messages": [_construir_mensaje_usuario(payload.mensaje_texto)],
            "canal": payload.canal.value,
            "remitente_contacto": payload.remitente_contacto,
            "remitente_nombre": payload.remitente_nombre,
            "adjuntos": [adj.model_dump(mode="json") for adj in payload.adjuntos],
            "timestamp_recepcion": payload.timestamp_recepcion.isoformat(),
        }
        if payload.despacho_id is not None:
            estado_entrada["despacho_id"] = str(payload.despacho_id)
        if payload.comunidad_id is not None:
            estado_entrada["comunidad_id"] = str(payload.comunidad_id)

        config = {"configurable": {"thread_id": thread_id}}
        estado_salida = await self.graph.ainvoke(estado_entrada, config=config)

        mensajes = estado_salida.get("messages") or []
        respuesta = ""
        for msg in reversed(mensajes):
            rol = msg.get("role") if isinstance(msg, dict) else getattr(msg, "type", None)
            if rol in ("assistant", "ai", None):
                texto = _extraer_texto_mensaje(msg)
                if texto:
                    respuesta = texto
                    break

        estado_raw = estado_salida.get("estado_incidencia") or estado_salida.get("estado_actual")
        try:
            estado_actual = EstadoIncidencia(estado_raw) if estado_raw else EstadoIncidencia.ABIERTA
        except ValueError:
            estado_actual = EstadoIncidencia.ABIERTA

        incidencia_raw = estado_salida.get("incidencia_id")
        incidencia_id = UUID(str(incidencia_raw)) if incidencia_raw else None

        return ResultadoGrafo(
            thread_id=thread_id,
            incidencia_id=incidencia_id,
            codigo_visible=estado_salida.get("codigo_visible"),
            estado_actual=estado_actual,
            respuesta_conversacional=respuesta or "Hemos recibido tu mensaje y estamos procesándolo.",
            token_seguimiento=estado_salida.get("token_seguimiento"),
            tracking_url=estado_salida.get("tracking_url"),
            requiere_revision_humana=bool(estado_salida.get("requiere_revision_humana", False)),
        )

    async def notificar_accion_hitl(
        self,
        incidencia_id: UUID,
        accion: AccionHITL,
        comentario: str | None = None,
        thread_id: str | None = None,
    ) -> None:
        if not hasattr(self.graph, "aupdate_state"):
            return
        config = {"configurable": {"thread_id": thread_id or str(incidencia_id)}}
        await self.graph.aupdate_state(
            config,
            {
                "ultima_accion_hitl": accion.value,
                "comentario_hitl": comentario,
            },
        )