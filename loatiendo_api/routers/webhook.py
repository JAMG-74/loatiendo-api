# loatiendo_api/routers/webhook.py
from fastapi import APIRouter, Depends, status

from loatiendo_api.dependencies import get_webhook_service
from loatiendo_api.schemas.webhook import WebhookEntradaRequest, WebhookSalidaResponse
from loatiendo_api.services.webhook_service import WebhookService

router = APIRouter(prefix="/webhook", tags=["Webhook Unificado"])


@router.post(
    "",
    response_model=WebhookSalidaResponse,
    status_code=status.HTTP_200_OK,
)
async def recibir_entrada_multicanal(
    payload: WebhookEntradaRequest,
    service: WebhookService = Depends(get_webhook_service),
) -> WebhookSalidaResponse:
    return await service.procesar(payload)