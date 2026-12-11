from fastapi import APIRouter, Depends, HTTPException, status

from loatiendo_api.api.dependencies import get_seguimiento_service
from loatiendo_api.schemas.seguimiento import SeguimientoPublicoResponse
from loatiendo_api.services.seguimiento_service import SeguimientoService

router = APIRouter(prefix="/seguimiento", tags=["Seguimiento Público"])


@router.get(
    "/{token}",
    response_model=SeguimientoPublicoResponse,
    status_code=status.HTTP_200_OK,
)
async def consultar_seguimiento_vecino(
    token: str,
    service: SeguimientoService = Depends(get_seguimiento_service),
) -> SeguimientoPublicoResponse:
    resultado = await service.obtener_por_token(token)
    if not resultado:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Enlace de seguimiento no válido o caducado",
        )
    return resultado