from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class UsuarioActual:
    id: UUID
    despacho_id: UUID
    nombre_completo: str
    email: str
    rol: str