from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from loatiendo_api.schemas.common import (
    AccionHITL,
    CanalEntrada,
    DestinoParte,
    EstadoIncidencia,
    EstadoParte,
    OrigenEvento,
    TipoEvidencia,
)


class EvidenciaDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tipo: TipoEvidencia
    url: str
    nombre_archivo: str | None = None
    mime_type: str | None = None
    tamano_bytes: int | None = None
    descripcion_ia: str | None = None
    subida_at: datetime


class ParteGeneradoDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    destino: DestinoParte
    estado: EstadoParte
    titulo: str | None = None
    resumen: str | None = None
    payload: dict[str, object] = Field(default_factory=dict)
    creado_at: datetime
    actualizado_at: datetime


class LecturaPolizaDTO(BaseModel):
    aseguradora_nombre: str | None = None
    numero_poliza: str | None = None
    vigente_desde: datetime | None = None
    vigente_hasta: datetime | None = None
    clausula_poliza_detectada: str | None = None
    cobertura_resumen: str | None = None
    chunks_relevantes: list[str] = Field(default_factory=list)


class HistorialEventoDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    origen: OrigenEvento
    accion: str
    estado_anterior: EstadoIncidencia | None = None
    estado_nuevo: EstadoIncidencia | None = None
    mensaje: str | None = None
    visible_para_vecino: bool = False
    metadata: dict[str, object] = Field(default_factory=dict)
    ocurrido_at: datetime


class IncidenciaResumenDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    codigo_visible: str
    titulo: str
    canal: CanalEntrada
    estado: EstadoIncidencia
    prioridad: int
    categoria_ia: str | None = None
    subcategoria_ia: str | None = None
    confianza_ia: Decimal | None = None
    paso_seguimiento_vecino: int = Field(default=1, ge=1, le=5)
    registrada_at: datetime


class ComunidadIncidenciasGrupoDTO(BaseModel):
    comunidad_id: UUID
    comunidad_nombre: str
    direccion: str | None = None
    total_incidencias: int
    incidencias: list[IncidenciaResumenDTO] = Field(default_factory=list)


class ListadoIncidenciasAgrupadoResponse(BaseModel):
    total_comunidades: int
    total_incidencias: int
    comunidades: list[ComunidadIncidenciasGrupoDTO] = Field(default_factory=list)


class IncidenciaDetalleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    codigo_visible: str
    despacho_id: UUID
    comunidad_id: UUID
    comunidad_nombre: str
    canal: CanalEntrada
    vecino_nombre: str | None = None
    vecino_contacto: str | None = None
    vecino_vivienda: str | None = None
    zona_afectada: str | None = None
    titulo: str
    descripcion: str | None = None
    categoria_ia: str | None = None
    subcategoria_ia: str | None = None
    confianza_ia: Decimal | None = None
    resumen_ia: str | None = None
    paso_seguimiento_vecino: int = Field(default=1, ge=1, le=5)
    estado: EstadoIncidencia
    prioridad: int
    token_seguimiento: str
    registrada_at: datetime
    resuelta_at: datetime | None = None
    evidencias: list[EvidenciaDTO] = Field(default_factory=list)
    partes_generados: list[ParteGeneradoDTO] = Field(default_factory=list)
    lectura_poliza: LecturaPolizaDTO | None = None
    historial_auditoria: list[HistorialEventoDTO] = Field(default_factory=list)
    acciones_hitl_disponibles: list[AccionHITL] = Field(default_factory=list)


class AccionHITLRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    accion: AccionHITL
    comentario: str | None = Field(default=None, max_length=1000)
    visible_para_vecino: bool = False
    proveedor_id: UUID | None = None
    datos_adicionales: dict[str, object] = Field(default_factory=dict)


class AccionHITLResponse(BaseModel):
    incidencia_id: UUID
    accion_ejecutada: AccionHITL
    estado_anterior: EstadoIncidencia
    estado_nuevo: EstadoIncidencia
    mensaje: str
    ejecutada_en: datetime