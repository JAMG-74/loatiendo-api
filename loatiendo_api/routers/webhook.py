import hmac

from fastapi import APIRouter, Depends, Header, HTTPException, status

from loatiendo_api.config import Settings, get_settings
from loatiendo_api.dependencies import get_webhook_service
from loatiendo_api.schemas.webhook import WebhookEntradaRequest, WebhookSalidaResponse
from loatiendo_api.services.webhook_service import WebhookService

router = APIRouter(prefix="/webhook", tags=["Webhook Unificado"])


def _verificar_webhook_secret(
    x_webhook_secret: str | None = Header(default=None, alias="X-Webhook-Secret"),
    cfg: Settings = Depends(get_settings),
) -> None:
    if not cfg.webhook_secret:
        if cfg.webhook_require_auth:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Secreto de webhook no configurado",
            )
        return

    if not x_webhook_secret or not hmac.compare_digest(
        x_webhook_secret.encode("utf-8"),
        cfg.webhook_secret.encode("utf-8"),
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credencial de webhook inválida",
        )


@router.post(
    "",
    response_model=WebhookSalidaResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(_verificar_webhook_secret)],
)
async def recibir_entrada_multicanal(
    payload: WebhookEntradaRequest,
    service: WebhookService = Depends(get_webhook_service),
) -> WebhookSalidaResponse:
    return await service.procesar(payload)