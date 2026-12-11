# loatiendo_api/schemas/auth.py
from uuid import UUID
from pydantic import BaseModel, EmailStr


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    usuario_id: UUID
    despacho_id: UUID
    nombre_completo: str
    rol: str