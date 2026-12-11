import bcrypt
from fastapi import APIRouter, HTTPException, status
from sqlalchemy import text

from loatiendo_api.db import public_session
from loatiendo_api.schemas.auth import LoginRequest, LoginResponse
from loatiendo_api.security import crear_access_token

router = APIRouter(prefix="/auth", tags=["Autenticación"])


def _verificar_password(password_plano: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(
            password_plano.encode("utf-8"),
            password_hash.encode("utf-8"),
        )
    except ValueError:
        return False


@router.post("/login", response_model=LoginResponse)
async def login_despacho(body: LoginRequest) -> LoginResponse:
    async with public_session() as db:
        user_row = (
            await db.execute(
                text("SELECT * FROM autenticar_usuario_despacho(:email)"),
                {"email": body.email},
            )
        ).mappings().first()

        if (
            not user_row
            or not user_row["usuario_activo"]
            or not _verificar_password(body.password, user_row["password_hash"])
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Credenciales inválidas o usuario inactivo",
            )

        if not user_row["licencia_activa"]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="La licencia del despacho no está activa",
            )

        await db.execute(
            text("SELECT set_config('app.current_despacho_id', :despacho_id, true)"),
            {"despacho_id": str(user_row["despacho_id"])},
        )
        await db.execute(
            text("UPDATE usuarios_despacho SET ultimo_acceso_at = NOW() WHERE id = :id"),
            {"id": str(user_row["id"])},
        )

    token = crear_access_token(
        usuario_id=user_row["id"],
        despacho_id=user_row["despacho_id"],
        rol=str(user_row["rol"]),
    )

    return LoginResponse(
        access_token=token,
        usuario_id=user_row["id"],
        despacho_id=user_row["despacho_id"],
        nombre_completo=user_row["nombre_completo"],
        rol=str(user_row["rol"]),
    )