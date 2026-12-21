import ipaddress
import json
import logging
from uuid import UUID

import bcrypt
from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import text

from loatiendo_api.db import public_session, rls_session
from loatiendo_api.schemas.auth import LoginRequest, LoginResponse
from loatiendo_api.security import crear_access_token

router = APIRouter(prefix="/auth", tags=["Autenticación"])
logger = logging.getLogger("loatiendo_api.auth")


def _verificar_password(password_plano: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(
            password_plano.encode("utf-8"),
            password_hash.encode("utf-8"),
        )
    except ValueError:
        return False


def _extraer_ip(request: Request) -> str | None:
    forwarded_for = request.headers.get("x-forwarded-for")
    candidata = (
        forwarded_for.split(",")[0].strip()
        if forwarded_for
        else (request.client.host if request.client else None)
    )
    if not candidata:
        return None
    try:
        ipaddress.ip_address(candidata)
        return candidata
    except ValueError:
        return None


async def _registrar_auditoria_login_fallido(
    *,
    despacho_id: UUID,
    usuario_id: UUID,
    email_intentado: str,
    ip_origen: str | None,
    user_agent: str,
) -> None:
    cambios = json.dumps(
        {
            "motivo": "credenciales_invalidas_o_usuario_inactivo",
            "email_intentado": email_intentado,
        }
    )
    async with rls_session(despacho_id=despacho_id, usuario_id=usuario_id) as audit_db:
        await audit_db.execute(
            text(
                """
                INSERT INTO auditoria_sistema (
                    despacho_id,
                    usuario_despacho_id,
                    origen,
                    actor_identificador,
                    entidad,
                    entidad_id,
                    accion,
                    cambios_json,
                    ip_origen,
                    user_agent
                )
                VALUES (
                    :despacho_id,
                    :usuario_despacho_id,
                    CAST(:origen AS origen_evento),
                    :actor_identificador,
                    :entidad,
                    :entidad_id,
                    :accion,
                    CAST(:cambios_json AS jsonb),
                    CAST(:ip_origen AS inet),
                    :user_agent
                )
                """
            ),
            {
                "despacho_id": str(despacho_id),
                "usuario_despacho_id": str(usuario_id),
                "origen": "sistema",
                "actor_identificador": email_intentado,
                "entidad": "usuarios_despacho",
                "entidad_id": str(usuario_id),
                "accion": "LOGIN_FALLIDO",
                "cambios_json": cambios,
                "ip_origen": ip_origen,
                "user_agent": user_agent,
            },
        )


@router.post("/login", response_model=LoginResponse)
async def login_despacho(body: LoginRequest, request: Request) -> LoginResponse:
    ip_origen = _extraer_ip(request)
    user_agent = (request.headers.get("user-agent") or "unknown")[:512]

    async with public_session() as db:
        user_row = (
            await db.execute(
                text("SELECT * FROM autenticar_usuario_despacho(:email)"),
                {"email": body.email},
            )
        ).mappings().first()

    password_ok = bool(
        user_row and _verificar_password(body.password, user_row["password_hash"])
    )

    if not user_row or not user_row["usuario_activo"] or not password_ok:
        logger.warning(
            "Login fallido para email=%s desde ip=%s ua=%s",
            body.email,
            ip_origen or "unknown",
            user_agent,
        )
        if user_row and user_row.get("despacho_id") and user_row.get("id"):
            await _registrar_auditoria_login_fallido(
                despacho_id=user_row["despacho_id"],
                usuario_id=user_row["id"],
                email_intentado=body.email,
                ip_origen=ip_origen,
                user_agent=user_agent,
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales inválidas o usuario inactivo",
        )

    if not user_row["licencia_activa"]:
        logger.warning(
            "Login bloqueado por licencia inactiva usuario_id=%s despacho_id=%s ip=%s",
            user_row["id"],
            user_row["despacho_id"],
            ip_origen or "unknown",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="La licencia del despacho no está activa",
        )

    usuario_id = user_row["id"]
    despacho_id = user_row["despacho_id"]
    cambios_ok = json.dumps({"email": str(user_row["email"]), "rol": str(user_row["rol"])})

    async with rls_session(despacho_id=despacho_id, usuario_id=usuario_id) as db:
        await db.execute(
            text("UPDATE usuarios_despacho SET ultimo_acceso_at = NOW() WHERE id = :id"),
            {"id": str(usuario_id)},
        )
        await db.execute(
            text(
                """
                INSERT INTO auditoria_sistema (
                    despacho_id,
                    usuario_despacho_id,
                    origen,
                    actor_identificador,
                    entidad,
                    entidad_id,
                    accion,
                    cambios_json,
                    ip_origen,
                    user_agent
                )
                VALUES (
                    :despacho_id,
                    :usuario_despacho_id,
                    CAST(:origen AS origen_evento),
                    :actor_identificador,
                    :entidad,
                    :entidad_id,
                    :accion,
                    CAST(:cambios_json AS jsonb),
                    CAST(:ip_origen AS inet),
                    :user_agent
                )
                """
            ),
            {
                "despacho_id": str(despacho_id),
                "usuario_despacho_id": str(usuario_id),
                "origen": "sistema",
                "actor_identificador": str(user_row["email"]),
                "entidad": "usuarios_despacho",
                "entidad_id": str(usuario_id),
                "accion": "LOGIN_EXITOSO",
                "cambios_json": cambios_ok,
                "ip_origen": ip_origen,
                "user_agent": user_agent,
            },
        )

    token = crear_access_token(
        usuario_id=usuario_id,
        despacho_id=despacho_id,
        rol=str(user_row["rol"]),
    )

    return LoginResponse(
        access_token=token,
        usuario_id=usuario_id,
        despacho_id=despacho_id,
        nombre_completo=user_row["nombre_completo"],
        rol=str(user_row["rol"]),
    )