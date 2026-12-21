from dataclasses import dataclass
from typing import Any
from uuid import UUID

import httpx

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


class AgentBridge:
    def __init__(self, base_url: str, timeout_seconds: float = 60.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds

    async def ejecutar_turno_webhook(
        self,
        payload: WebhookEntradaRequest,
        thread_id: str,
    ) -> ResultadoGrafo:
        body: dict[str, Any] = {
            "thread_id": thread_id,
            "despacho_id": str(payload.despacho_id) if payload.despacho_id else "",
            "comunidad_id": str(payload.comunidad_id) if payload.comunidad_id else None,
            "canal": payload.canal.value,
            "mensaje_texto": payload.mensaje_texto,
            "remitente_contacto": payload.remitente_contacto,
            "remitente_nombre": payload.remitente_nombre,
            "adjuntos": [adj.model_dump(mode="json") for adj in payload.adjuntos],
            "timestamp_recepcion": payload.timestamp_recepcion.isoformat(),
        }
        async with httpx.AsyncClient(base_url=self.base_url, timeout=self.timeout_seconds) as client:
            resp = await client.post("/webhook/turn", json=body)
            resp.raise_for_status()
            data = resp.json()

        incidencia_raw = data.get("incidencia_id")
        estado_raw = data.get("estado_actual") or "abierta"
        try:
            estado_actual = EstadoIncidencia(estado_raw)
        except ValueError:
            estado_actual = EstadoIncidencia.ABIERTA

        return ResultadoGrafo(
            thread_id=data.get("thread_id", thread_id),
            incidencia_id=UUID(str(incidencia_raw)) if incidencia_raw else None,
            codigo_visible=data.get("codigo_visible"),
            estado_actual=estado_actual,
            respuesta_conversacional=data.get(
                "respuesta_conversacional",
                "Hemos recibido tu mensaje y estamos procesándolo.",
            ),
            token_seguimiento=data.get("token_seguimiento"),
            tracking_url=data.get("tracking_url"),
            requiere_revision_humana=bool(data.get("requiere_revision_humana", False)),
        )

    async def notificar_accion_hitl(
        self,
        incidencia_id: UUID,
        accion: AccionHITL,
        comentario: str | None = None,
        thread_id: str | None = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "incidencia_id": str(incidencia_id),
            "accion": accion.value,
            "notas": comentario,
            "thread_id": thread_id,
        }
        async with httpx.AsyncClient(base_url=self.base_url, timeout=self.timeout_seconds) as client:
            resp = await client.post("/hitl/action", json=body)
            resp.raise_for_status()
            return resp.json()