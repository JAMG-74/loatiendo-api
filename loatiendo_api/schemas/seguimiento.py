from datetime import datetime

from pydantic import BaseModel

from loatiendo_api.schemas.common import EstadoIncidencia, EventoVecinoDTO


class SeguimientoPublicoResponse(BaseModel):
    codigo_visible: str
    titulo: str
    zona_afectada: str | None = None
    categoria_ia: str | None = None
    estado: EstadoIncidencia
    paso_seguimiento_vecino: int
    registrada_at: datetime
    comunidad_nombre: str
    despacho_nombre: str
    despacho_logo_url: str | None = None
    despacho_color_hex: str | None = None
    eventos_vecino: list[EventoVecinoDTO] = []