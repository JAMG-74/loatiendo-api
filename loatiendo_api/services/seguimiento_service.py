from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from loatiendo_api.config import Settings
from loatiendo_api.schemas.common import EstadoIncidencia, EventoVecinoDTO
from loatiendo_api.schemas.seguimiento import SeguimientoPublicoResponse


class SeguimientoService:
    def __init__(self, session: AsyncSession, settings: Settings | None = None) -> None:
        self.db = session
        self.settings = settings

    async def obtener_por_token(self, token: str) -> SeguimientoPublicoResponse | None:
        token_limpio = token.strip()
        if not token_limpio:
            return None

        row = (
            await self.db.execute(
                text("SELECT * FROM obtener_seguimiento_publico(:token)"),
                {"token": token_limpio},
            )
        ).mappings().first()

        if not row:
            return None

        raw_eventos = row["eventos_vecino"] or []
        eventos = [
            EventoVecinoDTO(
                accion=ev["accion"],
                estado_anterior=(
                    EstadoIncidencia(ev["estado_anterior"])
                    if ev.get("estado_anterior")
                    else None
                ),
                estado_nuevo=(
                    EstadoIncidencia(ev["estado_nuevo"])
                    if ev.get("estado_nuevo")
                    else None
                ),
                mensaje=ev.get("mensaje"),
                ocurrido_at=ev["ocurrido_at"],
            )
            for ev in raw_eventos
        ]

        return SeguimientoPublicoResponse(
            codigo_visible=row["codigo_visible"],
            titulo=row["titulo"],
            zona_afectada=row["zona_afectada"],
            categoria_ia=row["categoria_ia"],
            estado=EstadoIncidencia(row["estado"]),
            paso_seguimiento_vecino=row["paso_seguimiento_vecino"],
            registrada_at=row["registrada_at"],
            comunidad_nombre=row["comunidad_nombre"],
            despacho_nombre=row["despacho_nombre"],
            despacho_logo_url=row["despacho_logo_url"],
            despacho_color_hex=row["despacho_color_hex"],
            eventos_vecino=eventos,
        )