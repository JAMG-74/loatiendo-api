from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from loatiendo_api.dependencies import get_incidencias_service
from loatiendo_api.schemas.common import EstadoIncidencia
from loatiendo_api.schemas.incidencias import (
    AccionHITLRequest,
    AccionHITLResponse,
    IncidenciaDetalleResponse,
    ListadoIncidenciasAgrupadoResponse,
)
from loatiendo_api.services.incidencias_service import IncidenciasService

router = APIRouter(
    prefix="/incidencias",
    tags=["Panel del Despacho"],
)


@router.get(
    "",
    response_model=ListadoIncidenciasAgrupadoResponse,
)
async def listar_incidencias(
    fecha_desde: date | None = Query(default=None),
    fecha_hasta: date | None = Query(default=None),
    comunidad_id: UUID | None = Query(default=None),
    estado: EstadoIncidencia | None = Query(default=None),
    service: IncidenciasService = Depends(get_incidencias_service),
) -> ListadoIncidenciasAgrupadoResponse:
    return await service.listar_agrupadas(
        fecha_desde=fecha_desde,
        fecha_hasta=fecha_hasta,
        comunidad_id=comunidad_id,
        estado=estado,
    )


@router.get(
    "/{incidencia_id}",
    response_model=IncidenciaDetalleResponse,
)
async def obtener_incidencia(
    incidencia_id: UUID,
    service: IncidenciasService = Depends(get_incidencias_service),
) -> IncidenciaDetalleResponse:
    ficha = await service.obtener_ficha(incidencia_id)
    if not ficha:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Incidencia no encontrada",
        )
    return ficha


@router.post(
    "/{incidencia_id}/accion",
    response_model=AccionHITLResponse,
)
async def ejecutar_accion_incidencia(
    incidencia_id: UUID,
    body: AccionHITLRequest,
    request: Request,
    service: IncidenciasService = Depends(get_incidencias_service),
) -> AccionHITLResponse:
    return await service.ejecutar_hitl(
        incidencia_id=incidencia_id,
        payload=body,
        ip_origen=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )