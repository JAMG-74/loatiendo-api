from datetime import datetime
from enum import Enum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class CanalEntrada(str, Enum):
    WHATSAPP = "whatsapp"
    EMAIL = "email"
    TELEFONO = "telefono"
    WEB = "web"


class EstadoIncidencia(str, Enum):
    ABIERTA = "abierta"
    ANALIZADA_IA = "analizada_ia"
    EN_REVISION_HUMANA = "en_revision_humana"
    TRAMITADA_SEGURO = "tramitada_seguro"
    TRAMITADA_PROVEEDOR = "tramitada_proveedor"
    RESUELTA = "resuelta"
    CERRADA = "cerrada"
    CANCELADA = "cancelada"


class TipoEvidencia(str, Enum):
    FOTO = "foto"
    VIDEO = "video"
    AUDIO = "audio"
    DOCUMENTO_PDF = "documento_pdf"
    OTRO = "otro"


class DestinoParte(str, Enum):
    SEGURO = "seguro"
    PROVEEDOR = "proveedor"
    AMBOS = "ambos"


class EstadoParte(str, Enum):
    BORRADOR = "borrador"
    PENDIENTE_REVISION = "pendiente_revision"
    ENVIADO = "enviado"
    ACEPTADO = "aceptado"
    RECHAZADO = "rechazado"


class OrigenEvento(str, Enum):
    AGENTE_IA = "agente_ia"
    USUARIO_DESPACHO = "usuario_despacho"
    SISTEMA = "sistema"
    VECINO = "vecino"


class AccionHITL(str, Enum):
    VALIDAR_AVANZAR = "validar_avanzar"
    APROBAR = "aprobar"
    RECHAZAR = "rechazar"
    ASIGNAR_PROVEEDOR = "asignar_proveedor"
    TRAMITAR_SEGURO = "tramitar_seguro"
    SOLICITAR_INFO = "solicitar_info"
    MARCAR_RESUELTA = "marcar_resuelta"
    CANCELAR = "cancelar"


class AdjuntoEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tipo: TipoEvidencia
    url: str = Field(..., min_length=1, max_length=2048)
    nombre_archivo: str | None = Field(default=None, max_length=255)
    mime_type: str | None = Field(default=None, max_length=120)
    tamano_bytes: int | None = Field(default=None, ge=0)
    metadata: dict[str, object] = Field(default_factory=dict)


class EventoVecinoDTO(BaseModel):
    id: UUID | None = None
    accion: str
    estado_anterior: EstadoIncidencia | None = None
    estado_nuevo: EstadoIncidencia | None = None
    mensaje: str | None = None
    ocurrido_at: datetime