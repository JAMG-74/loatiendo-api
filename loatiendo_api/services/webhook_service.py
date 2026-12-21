from sqlalchemy.ext.asyncio import AsyncSession

from loatiendo_api.config import Settings, settings as default_settings
from loatiendo_api.schemas.webhook import WebhookEntradaRequest, WebhookSalidaResponse
from loatiendo_api.services.agent_bridge import AgentBridge


class WebhookService:
    def __init__(
        self,
        agent_bridge: AgentBridge,
        session: AsyncSession | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.agent_bridge = agent_bridge
        self.session = session
        self.settings = settings or default_settings

    async def procesar(self, payload: WebhookEntradaRequest) -> WebhookSalidaResponse:
        thread_id = (
            payload.thread_id
            or f"{payload.despacho_id or 'public'}:{payload.canal.value}:{payload.remitente_contacto}"
        )

        resultado = await self.agent_bridge.ejecutar_turno_webhook(
            payload=payload,
            thread_id=thread_id,
        )

        base_url = self.settings.frontend_base_url.rstrip("/")
        url_seguimiento = resultado.tracking_url or (
            f"{base_url}/seguimiento/{resultado.token_seguimiento}"
            if resultado.token_seguimiento
            else None
        )

        return WebhookSalidaResponse(
            thread_id=resultado.thread_id,
            incidencia_id=resultado.incidencia_id,
            codigo_visible=resultado.codigo_visible,
            estado_actual=resultado.estado_actual,
            respuesta_conversacional=resultado.respuesta_conversacional,
            token_seguimiento=resultado.token_seguimiento,
            url_seguimiento=url_seguimiento,
            requiere_revision_humana=resultado.requiere_revision_humana,
        )