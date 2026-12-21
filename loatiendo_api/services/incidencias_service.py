from datetime import date, datetime, time, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from loatiendo_api.config import Settings
from loatiendo_api.models import UsuarioActual
from loatiendo_api.schemas.common import (
    AccionHITL,
    CanalEntrada,
    DestinoParte,
    EstadoIncidencia,
    EstadoParte,
    OrigenEvento,
    TipoEvidencia,
)
from loatiendo_api.schemas.incidencias import (
    AccionHITLRequest,
    AccionHITLResponse,
    ComunidadIncidenciasGrupoDTO,
    EvidenciaDTO,
    HistorialEventoDTO,
    IncidenciaDetalleResponse,
    IncidenciaResumenDTO,
    LecturaPolizaDTO,
    ListadoIncidenciasAgrupadoResponse,
    ParteGeneradoDTO,
)
from loatiendo_api.services.agent_bridge import AgentBridge

ESTADOS_ABIERTOS: tuple[str, ...] = (
    EstadoIncidencia.ABIERTA.value,
    EstadoIncidencia.ANALIZADA_IA.value,
    EstadoIncidencia.EN_REVISION_HUMANA.value,
    EstadoIncidencia.TRAMITADA_SEGURO.value,
    EstadoIncidencia.GREMIO_SOLICITADO.value,
)


class IncidenciasService:
    def __init__(
        self,
        session: AsyncSession,
        usuario: UsuarioActual,
        agent_bridge: AgentBridge | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.db = session
        self.usuario = usuario
        self.agent_bridge = agent_bridge
        self.settings = settings

    async def listar_agrupadas(
        self,
        fecha_desde: date | None = None,
        fecha_hasta: date | None = None,
        comunidad_id: UUID | None = None,
        estado: EstadoIncidencia | None = None,
    ) -> ListadoIncidenciasAgrupadoResponse:
        condiciones: list[str] = ["c.activa = TRUE"]
        params: dict[str, Any] = {}

        if comunidad_id is not None:
            condiciones.append("i.comunidad_id = :comunidad_id")
            params["comunidad_id"] = str(comunidad_id)

        if estado is not None:
            condiciones.append("i.estado = CAST(:estado AS estado_incidencia)")
            params["estado"] = estado.value
        else:
            condiciones.append("i.estado = ANY(CAST(:estados_abiertos AS estado_incidencia[]))")
            params["estados_abiertos"] = list(ESTADOS_ABIERTOS)

        if fecha_desde is not None:
            dt_desde = datetime.combine(fecha_desde, time.min, tzinfo=timezone.utc)
            condiciones.append("i.registrada_at >= :fecha_desde")
            params["fecha_desde"] = dt_desde

        if fecha_hasta is not None:
            dt_hasta = datetime.combine(fecha_hasta, time.max, tzinfo=timezone.utc)
            condiciones.append("i.registrada_at <= :fecha_hasta")
            params["fecha_hasta"] = dt_hasta

        where_sql = " AND ".join(condiciones)

        rows = (
            await self.db.execute(
                text(
                    f"""
                    SELECT
                        c.id AS comunidad_id,
                        c.nombre AS comunidad_nombre,
                        c.direccion,
                        i.id AS incidencia_id,
                        i.codigo_visible,
                        i.titulo,
                        i.canal::text AS canal,
                        i.estado::text AS estado,
                        i.prioridad,
                        i.categoria_ia,
                        i.subcategoria_ia,
                        i.confianza_ia,
                        i.paso_seguimiento_vecino,
                        i.registrada_at
                    FROM comunidades c
                    JOIN incidencias i ON i.comunidad_id = c.id
                    WHERE {where_sql}
                    ORDER BY c.nombre ASC, i.prioridad ASC, i.registrada_at DESC
                    """
                ),
                params,
            )
        ).mappings().all()

        grupos_map: dict[UUID, dict[str, Any]] = {}
        total_incidencias = 0

        for r in rows:
            cid: UUID = r["comunidad_id"]
            if cid not in grupos_map:
                grupos_map[cid] = {
                    "comunidad_id": cid,
                    "comunidad_nombre": r["comunidad_nombre"],
                    "direccion": r["direccion"],
                    "incidencias": [],
                }

            grupos_map[cid]["incidencias"].append(
                IncidenciaResumenDTO(
                    id=r["incidencia_id"],
                    codigo_visible=r["codigo_visible"],
                    titulo=r["titulo"],
                    canal=CanalEntrada(r["canal"]),
                    estado=EstadoIncidencia(r["estado"]),
                    prioridad=r["prioridad"],
                    categoria_ia=r["categoria_ia"],
                    subcategoria_ia=r["subcategoria_ia"],
                    confianza_ia=(
                        Decimal(str(r["confianza_ia"]))
                        if r["confianza_ia"] is not None
                        else None
                    ),
                    paso_seguimiento_vecino=r["paso_seguimiento_vecino"],
                    registrada_at=r["registrada_at"],
                )
            )
            total_incidencias += 1

        grupos = [
            ComunidadIncidenciasGrupoDTO(
                comunidad_id=g["comunidad_id"],
                comunidad_nombre=g["comunidad_nombre"],
                direccion=g["direccion"],
                total_incidencias=len(g["incidencias"]),
                incidencias=g["incidencias"],
            )
            for g in grupos_map.values()
        ]

        return ListadoIncidenciasAgrupadoResponse(
            total_comunidades=len(grupos),
            total_incidencias=total_incidencias,
            comunidades=grupos,
        )

    async def obtener_ficha(self, incidencia_id: UUID) -> IncidenciaDetalleResponse | None:
        inc_row = (
            await self.db.execute(
                text(
                    """
                    SELECT
                        i.id,
                        i.codigo_visible,
                        i.despacho_id,
                        i.comunidad_id,
                        c.nombre AS comunidad_nombre,
                        i.canal::text AS canal,
                        i.vecino_nombre,
                        i.vecino_contacto,
                        i.vecino_vivienda,
                        i.zona_afectada,
                        i.titulo,
                        i.descripcion,
                        i.categoria_ia,
                        i.subcategoria_ia,
                        i.confianza_ia,
                        i.resumen_ia,
                        i.clausula_poliza_detectada,
                        i.paso_seguimiento_vecino,
                        i.estado::text AS estado,
                        i.prioridad,
                        i.token_seguimiento,
                        i.registrada_at,
                        i.resuelta_at
                    FROM incidencias i
                    JOIN comunidades c ON c.id = i.comunidad_id
                    WHERE i.id = :incidencia_id
                    """
                ),
                {"incidencia_id": str(incidencia_id)},
            )
        ).mappings().first()

        if not inc_row:
            return None

        ev_rows = (
            await self.db.execute(
                text(
                    """
                    SELECT
                        id, tipo::text AS tipo, storage_key, url_publica_o_firmada,
                        nombre_archivo, mime_type, tamano_bytes, duracion_segundos,
                        analisis_ia_json, subida_por::text AS subida_por, created_at
                    FROM evidencias
                    WHERE incidencia_id = :incidencia_id
                    ORDER BY created_at ASC
                    """
                ),
                {"incidencia_id": str(incidencia_id)},
            )
        ).mappings().all()

        evidencias = [
            EvidenciaDTO(
                id=r["id"],
                tipo=TipoEvidencia(r["tipo"]),
                storage_key=r["storage_key"],
                url_publica_o_firmada=r["url_publica_o_firmada"],
                nombre_archivo=r["nombre_archivo"],
                mime_type=r["mime_type"],
                tamano_bytes=r["tamano_bytes"],
                duracion_segundos=r["duracion_segundos"],
                analisis_ia_json=r["analisis_ia_json"] or {},
                subida_por=OrigenEvento(r["subida_por"]),
                created_at=r["created_at"],
            )
            for r in ev_rows
        ]

        partes_rows = (
            await self.db.execute(
                text(
                    """
                    SELECT
                        id, destino::text AS destino, estado::text AS estado,
                        destinatario_nombre, destinatario_canal, referencia_externa,
                        asunto, cuerpo_texto, payload_estructurado, error_detalle,
                        generado_por::text AS generado_por, enviado_at, created_at
                    FROM partes_generados
                    WHERE incidencia_id = :incidencia_id
                    ORDER BY created_at DESC
                    """
                ),
                {"incidencia_id": str(incidencia_id)},
            )
        ).mappings().all()

        partes = [
            ParteGeneradoDTO(
                id=r["id"],
                destino=DestinoParte(r["destino"]),
                estado=EstadoParte(r["estado"]),
                destinatario_nombre=r["destinatario_nombre"],
                destinatario_canal=r["destinatario_canal"],
                referencia_externa=r["referencia_externa"],
                asunto=r["asunto"],
                cuerpo_texto=r["cuerpo_texto"],
                payload_estructurado=r["payload_estructurado"] or {},
                error_detalle=r["error_detalle"],
                generado_por=OrigenEvento(r["generado_por"]),
                enviado_at=r["enviado_at"],
                created_at=r["created_at"],
            )
            for r in partes_rows
        ]

        poliza_row = (
            await self.db.execute(
                text(
                    """
                    SELECT id, aseguradora_nombre, numero_poliza, ramo, telefono_asistencia_24h
                    FROM polizas
                    WHERE comunidad_id = :comunidad_id AND vigente = TRUE
                    ORDER BY created_at DESC
                    LIMIT 1
                    """
                ),
                {"comunidad_id": str(inc_row["comunidad_id"])},
            )
        ).mappings().first()

        chunks_rows = (
            await self.db.execute(
                text(
                    """
                    SELECT id, chunk_index, referencia_doc, contenido, metadata_json
                    FROM poliza_chunks
                    WHERE comunidad_id = :comunidad_id
                    ORDER BY chunk_index ASC
                    LIMIT 5
                    """
                ),
                {"comunidad_id": str(inc_row["comunidad_id"])},
            )
        ).mappings().all()

        lectura_poliza = LecturaPolizaDTO(
            poliza_id=poliza_row["id"] if poliza_row else None,
            aseguradora_nombre=poliza_row["aseguradora_nombre"] if poliza_row else None,
            numero_poliza=poliza_row["numero_poliza"] if poliza_row else None,
            ramo=poliza_row["ramo"] if poliza_row else None,
            telefono_asistencia_24h=(
                poliza_row["telefono_asistencia_24h"] if poliza_row else None
            ),
            clausula_poliza_detectada=inc_row["clausula_poliza_detectada"],
            chunks_recuperados=[
                {
                    "id": str(c["id"]),
                    "chunk_index": c["chunk_index"],
                    "referencia_doc": c["referencia_doc"],
                    "contenido": c["contenido"],
                    "metadata": c["metadata_json"] or {},
                }
                for c in chunks_rows
            ],
        )

        hist_rows = (
            await self.db.execute(
                text(
                    """
                    SELECT
                        id, origen::text AS origen, actor_identificador, accion,
                        estado_anterior::text AS estado_anterior,
                        estado_nuevo::text AS estado_nuevo,
                        detalle_interno, mensaje_publico_vecino,
                        visible_para_vecino, ocurrido_at
                    FROM historial_auditoria
                    WHERE incidencia_id = :incidencia_id
                    ORDER BY ocurrido_at ASC
                    """
                ),
                {"incidencia_id": str(incidencia_id)},
            )
        ).mappings().all()

        historial = [
            HistorialEventoDTO(
                id=r["id"],
                origen=OrigenEvento(r["origen"]),
                actor_identificador=r["actor_identificador"],
                accion=r["accion"],
                estado_anterior=(
                    EstadoIncidencia(r["estado_anterior"])
                    if r["estado_anterior"]
                    else None
                ),
                estado_nuevo=(
                    EstadoIncidencia(r["estado_nuevo"]) if r["estado_nuevo"] else None
                ),
                detalle_interno=r["detalle_interno"],
                mensaje_publico_vecino=r["mensaje_publico_vecino"],
                visible_para_vecino=r["visible_para_vecino"],
                ocurrido_at=r["ocurrido_at"],
            )
            for r in hist_rows
        ]

        estado_actual = EstadoIncidencia(inc_row["estado"])
        acciones_disponibles = self._acciones_para_estado(estado_actual)

        return IncidenciaDetalleResponse(
            id=inc_row["id"],
            codigo_visible=inc_row["codigo_visible"],
            despacho_id=inc_row["despacho_id"],
            comunidad_id=inc_row["comunidad_id"],
            comunidad_nombre=inc_row["comunidad_nombre"],
            canal=CanalEntrada(inc_row["canal"]),
            vecino_nombre=inc_row["vecino_nombre"],
            vecino_contacto=inc_row["vecino_contacto"],
            vecino_vivienda=inc_row["vecino_vivienda"],
            zona_afectada=inc_row["zona_afectada"],
            titulo=inc_row["titulo"],
            descripcion=inc_row["descripcion"],
            categoria_ia=inc_row["categoria_ia"],
            subcategoria_ia=inc_row["subcategoria_ia"],
            confianza_ia=(
                Decimal(str(inc_row["confianza_ia"]))
                if inc_row["confianza_ia"] is not None
                else None
            ),
            resumen_ia=inc_row["resumen_ia"],
            paso_seguimiento_vecino=inc_row["paso_seguimiento_vecino"],
            estado=estado_actual,
            prioridad=inc_row["prioridad"],
            token_seguimiento=inc_row["token_seguimiento"],
            registrada_at=inc_row["registrada_at"],
            resuelta_at=inc_row["resuelta_at"],
            evidencias=evidencias,
            partes_generados=partes,
            lectura_poliza=lectura_poliza,
            historial=historial,
            acciones_hitl_disponibles=acciones_disponibles,
        )

    def _acciones_para_estado(self, estado: EstadoIncidencia) -> list[AccionHITL]:
        if estado in (EstadoIncidencia.CERRADA, EstadoIncidencia.CANCELADA):
            return []
        if estado in (
            EstadoIncidencia.ABIERTA,
            EstadoIncidencia.ANALIZADA_IA,
            EstadoIncidencia.EN_REVISION_HUMANA,
        ):
            return [
                AccionHITL.VALIDAR_AVANZAR,
                AccionHITL.APROBAR,
                AccionHITL.CANCELAR,
            ]
        return [AccionHITL.APROBAR, AccionHITL.CANCELAR]

    async def ejecutar_hitl(
        self,
        incidencia_id: UUID,
        payload: AccionHITLRequest,
        ip_origen: str | None = None,
        user_agent: str | None = None,
    ) -> AccionHITLResponse:
        if self.usuario.rol == "lectura":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="El rol de lectura no puede ejecutar acciones HITL",
            )

        inc_row = (
            await self.db.execute(
                text(
                    """
                    SELECT id, estado::text AS estado, paso_seguimiento_vecino
                    FROM incidencias
                    WHERE id = :incidencia_id
                    FOR UPDATE
                    """
                ),
                {"incidencia_id": str(incidencia_id)},
            )
        ).mappings().first()

        if not inc_row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Incidencia no encontrada",
            )

        estado_anterior = EstadoIncidencia(inc_row["estado"])
        if estado_anterior in (EstadoIncidencia.CERRADA, EstadoIncidencia.CANCELADA):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"No se pueden ejecutar acciones sobre una incidencia en estado '{estado_anterior.value}'",
            )

        datos_adicionales = payload.datos_adicionales or {}

        if payload.accion == AccionHITL.CANCELAR:
            estado_nuevo = EstadoIncidencia.CANCELADA
            nuevo_paso = inc_row["paso_seguimiento_vecino"]
            mensaje_vecino = "La incidencia ha sido cancelada por el despacho."
            mensaje_sistema = "Incidencia cancelada mediante acción HITL."
        elif payload.accion == AccionHITL.VALIDAR_AVANZAR:
            estado_nuevo = EstadoIncidencia.TRAMITADA_SEGURO
            nuevo_paso = max(inc_row["paso_seguimiento_vecino"], 4)
            mensaje_vecino = "El despacho ha validado el expediente y avanzado con la tramitación."
            mensaje_sistema = "Expediente validado y avanzado a tramitación."
        else:
            estado_nuevo = EstadoIncidencia.TRAMITADA_PROVEEDOR
            nuevo_paso = max(inc_row["paso_seguimiento_vecino"], 4)
            mensaje_vecino = "El despacho ha aprobado la actuación y solicitado la intervención."
            mensaje_sistema = "Actuación aprobada y parte marcado como enviado."

            destino_raw = str(datos_adicionales.get("destino", DestinoParte.PROVEEDOR.value))
            try:
                destino = DestinoParte(destino_raw)
            except ValueError:
                destino = DestinoParte.PROVEEDOR

            parte_existente = (
                await self.db.execute(
                    text(
                        """
                        SELECT id
                        FROM partes_generados
                        WHERE incidencia_id = :incidencia_id
                          AND destino = CAST(:destino AS destino_parte)
                        ORDER BY created_at DESC
                        LIMIT 1
                        """
                    ),
                    {
                        "incidencia_id": str(incidencia_id),
                        "destino": destino.value,
                    },
                )
            ).mappings().first()

            if parte_existente:
                await self.db.execute(
                    text(
                        """
                        UPDATE partes_generados
                        SET estado = 'enviado'::estado_parte,
                            cuerpo_texto = COALESCE(:cuerpo_texto, cuerpo_texto),
                            aprobado_por_usuario_id = :usuario_id,
                            enviado_at = COALESCE(enviado_at, NOW())
                        WHERE id = :parte_id
                        """
                    ),
                    {
                        "parte_id": str(parte_existente["id"]),
                        "cuerpo_texto": datos_adicionales.get("cuerpo_texto"),
                        "usuario_id": str(self.usuario.id),
                    },
                )

        resuelta_at = (
            datetime.now(timezone.utc)
            if estado_nuevo == EstadoIncidencia.CERRADA
            else None
        )

        await self.db.execute(
            text(
                """
                UPDATE incidencias
                SET estado = CAST(:estado_nuevo AS estado_incidencia),
                    paso_seguimiento_vecino = :paso_vecino,
                    asignada_a_usuario_id = COALESCE(asignada_a_usuario_id, :usuario_id),
                    resuelta_at = COALESCE(:resuelta_at, resuelta_at)
                WHERE id = :incidencia_id
                """
            ),
            {
                "incidencia_id": str(incidencia_id),
                "estado_nuevo": estado_nuevo.value,
                "paso_vecino": nuevo_paso,
                "usuario_id": str(self.usuario.id),
                "resuelta_at": resuelta_at,
            },
        )

        detalle_interno = (
            payload.comentario
            or f"Acción HITL '{payload.accion.value}' ejecutada por {self.usuario.email}."
        )

        await self.db.execute(
            text(
                """
                INSERT INTO historial_auditoria (
                    incidencia_id, despacho_id, usuario_despacho_id, origen,
                    actor_identificador, accion, estado_anterior, estado_nuevo,
                    detalle_interno, mensaje_publico_vecino, visible_para_vecino, metadatos_json
                )
                VALUES (
                    :incidencia_id, :despacho_id, :usuario_id, 'administrador'::origen_evento,
                    :actor, :accion,
                    CAST(:estado_anterior AS estado_incidencia),
                    CAST(:estado_nuevo AS estado_incidencia),
                    :detalle_interno, :mensaje_vecino, TRUE, CAST(:metadatos AS jsonb)
                )
                """
            ),
            {
                "incidencia_id": str(incidencia_id),
                "despacho_id": str(self.usuario.despacho_id),
                "usuario_id": str(self.usuario.id),
                "actor": self.usuario.email,
                "accion": f"hitl_{payload.accion.value}",
                "estado_anterior": estado_anterior.value,
                "estado_nuevo": estado_nuevo.value,
                "detalle_interno": detalle_interno,
                "mensaje_vecino": mensaje_vecino,
                "metadatos": f'{{"datos_adicionales": {bool(datos_adicionales)}}}',
            },
        )

        await self.db.execute(
            text(
                """
                INSERT INTO auditoria_sistema (
                    despacho_id, usuario_despacho_id, origen, actor_identificador,
                    entidad, entidad_id, accion, cambios_json, ip_origen, user_agent
                )
                VALUES (
                    :despacho_id, :usuario_id, 'administrador'::origen_evento, :actor,
                    'incidencias', :entidad_id, :accion,
                    jsonb_build_object(
                        'estado_anterior', :estado_anterior,
                        'estado_nuevo', :estado_nuevo,
                        'comentario', :comentario
                    ),
                    CAST(:ip_origen AS inet), :user_agent
                )
                """
            ),
            {
                "despacho_id": str(self.usuario.despacho_id),
                "usuario_id": str(self.usuario.id),
                "actor": self.usuario.email,
                "entidad_id": str(incidencia_id),
                "accion": f"hitl_{payload.accion.value}",
                "estado_anterior": estado_anterior.value,
                "estado_nuevo": estado_nuevo.value,
                "comentario": payload.comentario,
                "ip_origen": ip_origen,
                "user_agent": user_agent,
            },
        )

        return AccionHITLResponse(
            incidencia_id=incidencia_id,
            accion_ejecutada=payload.accion,
            estado_anterior=estado_anterior,
            estado_nuevo=estado_nuevo,
            mensaje=mensaje_sistema,
            ejecutada_en=datetime.now(timezone.utc),
        )