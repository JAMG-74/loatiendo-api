from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from loatiendo_api.schemas.common import AdjuntoEntrada, CanalEntrada, EstadoIncidencia


class WebhookEntradaRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    canal: CanalEntrada
    mensaje_texto: str = Field(..., min_length=1, max_length=8000)
    remitente_contacto: str = Field(..., min_length=1, max_length=320)
    remitente_nombre: str | None = Field(default=None, max_length=200)
    despacho_id: UUID | None = None
    comunidad_id: UUID | None = None
    thread_id: str | None = Field(default=None, max_length=255)
    adjuntos: list[AdjuntoEntrada] = Field(default_factory=list)
    timestamp_recepcion: datetime


class WebhookSalidaResponse(BaseModel):
    thread_id: str
    incidencia_id: UUID | None = None
    codigo_visible: str | None = None
    estado_actual: EstadoIncidencia
    respuesta_conversacional: str
    token_seguimiento: str | None = None
    url_seguimiento: str | None = None
    requiere_revision_humana: bool = False