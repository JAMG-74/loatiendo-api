from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from loatiendo_api.config import settings
from loatiendo_api.dependencies import (
    UsuarioActual,
    get_current_user,
    get_incidencias_service,
    get_seguimiento_service,
    get_webhook_service,
)
from loatiendo_api.main import app
from loatiendo_api.schemas.common import (
    AccionHITL,
    CanalEntrada,
    EstadoIncidencia,
    EventoVecinoDTO,
)
from loatiendo_api.schemas.incidencias import (
    AccionHITLResponse,
    ComunidadIncidenciasGrupoDTO,
    IncidenciaDetalleResponse,
    IncidenciaResumenDTO,
    LecturaPolizaDTO,
    ListadoIncidenciasAgrupadoResponse,
)
from loatiendo_api.schemas.seguimiento import SeguimientoPublicoResponse
from loatiendo_api.schemas.webhook import WebhookSalidaResponse


class FakeSeguimientoService:
    async def obtener_por_token(self, token: str):
        if token != "token-valido-123":
            return None
        return SeguimientoPublicoResponse(
            codigo_visible="#45821",
            titulo="Humedad en techo",
            zona_afectada="Techo baño principal · 3º B",
            categoria_ia="Fontanería / Humedad",
            estado=EstadoIncidencia.EN_REVISION_HUMANA,
            paso_seguimiento_vecino=3,
            registrada_at=datetime(2026, 10, 25, 10, 30, tzinfo=timezone.utc),
            comunidad_nombre="Comunidad C/ Mayor 4",
            despacho_nombre="Administración Ortega",
            despacho_logo_url="https://example.com/logo.png",
            despacho_color_hex="#4F46E5",
            eventos_vecino=[
                EventoVecinoDTO(
                    accion="incidencia_creada",
                    estado_nuevo=EstadoIncidencia.ABIERTA,
                    mensaje="Incidencia recibida",
                    ocurrido_at=datetime(2026, 10, 25, 10, 30, tzinfo=timezone.utc),
                )
            ],
        )


class FakeIncidenciasService:
    def __init__(self) -> None:
        self.incidencia_id = uuid4()
        self.comunidad_id = uuid4()

    async def listar_agrupadas(self, **kwargs):
        item = IncidenciaResumenDTO(
            id=self.incidencia_id,
            codigo_visible="#45821",
            titulo="Humedad en techo",
            canal=CanalEntrada.WHATSAPP,
            estado=EstadoIncidencia.EN_REVISION_HUMANA,
            prioridad=2,
            categoria_ia="Mantenimiento",
            subcategoria_ia="Filtración",
            confianza_ia=Decimal("0.920"),
            paso_seguimiento_vecino=3,
            registrada_at=datetime(2026, 10, 25, 10, 30, tzinfo=timezone.utc),
        )
        grupo = ComunidadIncidenciasGrupoDTO(
            comunidad_id=self.comunidad_id,
            comunidad_nombre="Comunidad C/ Mayor 4",
            direccion="C/ Mayor, 4, Madrid",
            total_incidencias=1,
            incidencias=[item],
        )
        return ListadoIncidenciasAgrupadoResponse(
            total_comunidades=1,
            total_incidencias=1,
            comunidades=[grupo],
        )

    async def obtener_ficha(self, incidencia_id):
        if incidencia_id != self.incidencia_id:
            return None
        return IncidenciaDetalleResponse(
            id=self.incidencia_id,
            codigo_visible="#45821",
            despacho_id=uuid4(),
            comunidad_id=self.comunidad_id,
            comunidad_nombre="Comunidad C/ Mayor 4",
            canal=CanalEntrada.WHATSAPP,
            vecino_nombre="Vecino 3º B",
            vecino_contacto="+34600000000",
            vecino_vivienda="3º B",
            zona_afectada="Techo baño principal",
            titulo="Humedad en techo",
            descripcion="Filtración activa en techo",
            categoria_ia="Mantenimiento",
            subcategoria_ia="Filtración",
            confianza_ia=Decimal("0.920"),
            resumen_ia="Filtración desde bajante comunitaria",
            paso_seguimiento_vecino=3,
            estado=EstadoIncidencia.EN_REVISION_HUMANA,
            prioridad=2,
            token_seguimiento="token-valido-123",
            registrada_at=datetime(2026, 10, 25, 10, 30, tzinfo=timezone.utc),
            resuelta_at=None,
            lectura_poliza=LecturaPolizaDTO(
                aseguradora_nombre="Mapfre Comunidades",
                numero_poliza="8842-091",
                clausula_poliza_detectada="Pág. 14 · Art. 4.2",
            ),
            acciones_hitl_disponibles=[AccionHITL.VALIDAR_AVANZAR, AccionHITL.APROBAR, AccionHITL.CANCELAR],
        )

    async def ejecutar_hitl(self, incidencia_id, payload, **kwargs):
        return AccionHITLResponse(
            incidencia_id=incidencia_id,
            accion_ejecutada=payload.accion,
            estado_anterior=EstadoIncidencia.EN_REVISION_HUMANA,
            estado_nuevo=EstadoIncidencia.TRAMITADA_SEGURO,
            mensaje="Validado y avanzado",
            ejecutada_en=datetime.now(timezone.utc),
        )


class FakeWebhookService:
    async def procesar(self, payload):
        inc_id = uuid4()
        token = "tok-abc-999"
        return WebhookSalidaResponse(
            thread_id=payload.thread_id or "hilo-1",
            incidencia_id=inc_id,
            codigo_visible="#45822",
            estado_actual=EstadoIncidencia.ANALIZADA_IA,
            respuesta_conversacional="Hemos registrado tu incidencia y analizado la póliza.",
            token_seguimiento=token,
            url_seguimiento=f"{settings.frontend_base_url}/seguimiento/{token}",
            requiere_revision_humana=True,
        )


@pytest.fixture
async def client():
    fake_inc = FakeIncidenciasService()
    app.dependency_overrides[get_seguimiento_service] = lambda: FakeSeguimientoService()
    app.dependency_overrides[get_incidencias_service] = lambda: fake_inc
    app.dependency_overrides[get_webhook_service] = lambda: FakeWebhookService()
    app.dependency_overrides[get_current_user] = lambda: UsuarioActual(
        id=uuid4(),
        despacho_id=uuid4(),
        nombre_completo="Elena Ortega",
        email="admin@ortegafincas.es",
        rol="admin",
    )

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac, fake_inc

    app.dependency_overrides.clear()


async def test_seguimiento_publico_ok_y_404(client):
    ac, _ = client
    ok_resp = await ac.get(f"{settings.api_v1_prefix}/seguimiento/token-valido-123")
    assert ok_resp.status_code == 200
    data = ok_resp.json()
    assert data["codigo_visible"] == "#45821"
    assert "vecino_contacto" not in data

    bad_resp = await ac.get(f"{settings.api_v1_prefix}/seguimiento/no-existe")
    assert bad_resp.status_code == 404


async def test_panel_incidencias_listado_ficha_y_hitl(client):
    ac, fake_inc = client

    list_resp = await ac.get(f"{settings.api_v1_prefix}/incidencias")
    assert list_resp.status_code == 200
    assert list_resp.json()["total_incidencias"] == 1

    ficha_resp = await ac.get(f"{settings.api_v1_prefix}/incidencias/{fake_inc.incidencia_id}")
    assert ficha_resp.status_code == 200
    assert ficha_resp.json()["lectura_poliza"]["clausula_poliza_detectada"] == "Pág. 14 · Art. 4.2"

    hitl_resp = await ac.post(
        f"{settings.api_v1_prefix}/incidencias/{fake_inc.incidencia_id}/accion",
        json={"accion": "validar_avanzar", "comentario": "OK"},
    )
    assert hitl_resp.status_code == 200
    assert hitl_resp.json()["estado_nuevo"] == "tramitada_seguro"


async def test_webhook_unificado(client):
    ac, _ = client
    resp = await ac.post(
        f"{settings.api_v1_prefix}/webhook",
        json={
            "canal": "whatsapp",
            "mensaje_texto": "Hay una humedad en el techo del 3º B",
            "remitente_contacto": "+34600111222",
            "timestamp_recepcion": "2026-12-11T10:00:00Z",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["url_seguimiento"].endswith("/seguimiento/tok-abc-999")