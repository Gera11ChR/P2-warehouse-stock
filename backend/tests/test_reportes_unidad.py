"""Reportes de Inventario y Referencia por Unidad — RF-2/3/7/8/9/10/12/13
(T5 + T7, paquete 2026-10-28-reportes-inventario-referencia).

Pruebas de integración de `app.services.reportes_unidad` (solo lectura):
orden `descripcion`/`material_id`, filtro `stock_actual > 0`, exclusión de
materiales inactivos, U.M. efectiva de la Unidad y ausencia absoluta de
escrituras (snapshot de las tablas de negocio antes/después), más las
pruebas HTTP del router (`GET /api/v1/reportes/inventario|referencia`):
validación, aislamiento, precedencia, límite de líneas y cabeceras.
"""

import io
import re
from decimal import Decimal
from typing import Any, cast

import pytest
from httpx import ASGITransport, AsyncClient
from openpyxl import load_workbook
from openpyxl.worksheet.worksheet import Worksheet
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.services import reportes_unidad
from tests.helpers.fabrica import (
    borrador_teams,
    carga_inicial,
    crear_equipo,
    crear_material,
    procesar,
)
from tests.helpers.authenticated import AuthenticatedClient

# Tablas de negocio que las consultas de reportes no pueden alterar
# (RF-12); misma lista que `tests/test_referencia.py` más el ledger de
# auditoría.
TABLAS_NEGOCIO = (
    "inventario_equipos",
    "inventario_almacen",
    "inventario_fibra",
    "catalogo_materiales",
    "equipo_material_config",
    "movimientos_cabecera",
    "movimientos_detalle",
    "seguimientos",
    "seguimiento_items",
    "actividades_reportes",
    "actas_reportes",
    "auditoria_eventos",
)


async def _snapshot_negocio(session: AsyncSession) -> dict[str, Any]:
    """Conteo + checksum por tabla de negocio (determinista, comparable
    antes/después)."""
    async with session.begin():
        out: dict[str, Any] = {}
        for tabla in TABLAS_NEGOCIO:
            out[tabla] = (
                await session.execute(
                    text(
                        f"SELECT count(*), "
                        f"coalesce(md5(string_agg(md5(t::text), '' "
                        f"ORDER BY md5(t::text))), md5('')) FROM {tabla} t"
                    )
                )
            ).one()
        return out


async def _um_id(client: AsyncClient, nombre: str) -> int:
    resp = await client.get("/api/v1/catalogo/um")
    assert resp.status_code == 200, resp.text
    return next(u["id"] for u in resp.json() if u["nombre"] == nombre)


async def _transferir(
    client: AsyncClient, equipo_id: int, material_id: int, cantidad: int | float
) -> None:
    """Carga inicial en el almacén general + TEAMS procesado hacia la
    Unidad: inventario autónomo con `stock_actual` real."""
    await carga_inicial(
        client, material_id=material_id, cantidad=100
    )
    b = await borrador_teams(
        client,
        almacen_id=1,
        equipo_id=equipo_id,
        material_id=material_id,
        cantidad=cantidad,
    )
    await procesar(client, b["id"])


async def test_lineas_inventario_orden_filtro_y_um_efectiva(
    client_admin: AsyncClient, session: AsyncSession
) -> None:
    """RF-2/RF-7: solo materiales activos con stock > 0, ordenados por
    `descripcion`/`material_id`, con la U.M. efectiva de la Unidad (la
    local de `equipo_material_config` pisa la del catálogo)."""
    client = client_admin  # OA arranges data; the service queries remain read-only.
    zeta = await crear_material(client, descripcion="Zeta Cable")
    alfa = await crear_material(client, descripcion="Alfa Conector")
    beta = await crear_material(client, descripcion="Beta Fusión")
    gama = await crear_material(client, descripcion="Gama Splice")
    equipo = await crear_equipo(client, nombre="Unidad INV")
    eid = equipo["equipo_id"]

    # Stock: Alfa 5.5, Beta 0 (excluido), Zeta 10, Gama 3 (luego inactivo).
    await _transferir(client, eid, alfa["id_lista"], 5.5)
    await _transferir(client, eid, zeta["id_lista"], 10)
    await _transferir(client, eid, gama["id_lista"], 3)

    # U.M. local de Alfa: METRO (M) en lugar de la del catálogo.
    um_metro = await _um_id(client, "METRO (M)")
    resp = await client.patch(
        f"/api/v1/equipos/{eid}/inventario/{alfa['id_lista']}",
        json={"um_local_id": um_metro},
    )
    assert resp.status_code == 200, resp.text

    # Gama pasa a inactivo por SQL (no hay endpoint de desactivación).
    async with session.begin():
        await session.execute(
            text("UPDATE catalogo_materiales SET is_active = false "
                 "WHERE id_lista = :m"),
            {"m": gama["id_lista"]},
        )

    lineas = await reportes_unidad.lineas_inventario(session, eid)

    assert [(l.descripcion, Decimal(str(l.cantidad)), l.u_m) for l in lineas] == [
        ("Alfa Conector", Decimal("5.5"), "METRO (M)"),
        ("Zeta Cable", Decimal("10"), "PZ"),
    ]
    assert [l.material_id for l in lineas] == [
        alfa["id_lista"], zeta["id_lista"],
    ]


async def test_lineas_inventario_unidad_vacia_devuelve_lista_vacia(
    client_admin: AsyncClient, session: AsyncSession
) -> None:
    """RF-2: una Unidad sin movimientos devuelve [] (200 en el router)."""
    client = client_admin
    equipo = await crear_equipo(client, nombre="Unidad Vacía")
    assert await reportes_unidad.lineas_inventario(
        session, equipo["equipo_id"]
    ) == []


async def test_lineas_inventario_no_incluye_stock_del_almacen(
    client_admin: AsyncClient, session: AsyncSession
) -> None:
    """RF-2: el stock del almacén general NO forma parte del inventario
    autónomo de la Unidad."""
    client = client_admin
    material = await crear_material(client, descripcion="Solo Almacén")
    await carga_inicial(client, material_id=material["id_lista"], cantidad=50)
    equipo = await crear_equipo(client, nombre="Unidad SIN stock")
    lineas = await reportes_unidad.lineas_inventario(
        session, equipo["equipo_id"]
    )
    assert material["id_lista"] not in [l.material_id for l in lineas]


async def test_lineas_referencia_cantidad_semanal_y_orden(
    client_admin: AsyncClient, session: AsyncSession
) -> None:
    """RF-3/RF-7: líneas de Referencia con CANT. = `cantidad_semanal`,
    orden `descripcion`/`material_id`; la línea de un material inactivo no
    se lista (pero se conserva en BD)."""
    client = client_admin
    m_z = await crear_material(client, descripcion="Zapata")
    m_a = await crear_material(client, descripcion="Abrazadera")
    m_b = await crear_material(client, descripcion="Bota")
    equipo = await crear_equipo(client, nombre="Unidad REF")
    eid = equipo["equipo_id"]

    resp = await client.post(
        f"/api/v1/equipos/{eid}/referencia",
        json={
            "lineas": [
                {"material_id": m_z["id_lista"], "cantidad_semanal": 7},
                {"material_id": m_a["id_lista"], "cantidad_semanal": 2.5},
                {"material_id": m_b["id_lista"], "cantidad_semanal": 1},
            ]
        },
    )
    assert resp.status_code == 201, resp.text

    # Bota pasa a inactivo: su línea no se lista.
    async with session.begin():
        await session.execute(
            text("UPDATE catalogo_materiales SET is_active = false "
                 "WHERE id_lista = :m"),
            {"m": m_b["id_lista"]},
        )

    lineas = await reportes_unidad.lineas_referencia(session, eid)

    assert [(l.descripcion, Decimal(str(l.cantidad))) for l in lineas] == [
        ("Abrazadera", Decimal("2.5")),
        ("Zapata", Decimal("7")),
    ]


async def test_consultas_no_escriben_nada(
    client_admin: AsyncClient, session: AsyncSession
) -> None:
    """RF-12: invocar las dos consultas deja intactas las 11 tablas de
    negocio (snapshot con conteo + checksum)."""
    client = client_admin
    material = await crear_material(client, descripcion="Material Snapshot")
    equipo = await crear_equipo(client, nombre="Unidad Snapshot")
    eid = equipo["equipo_id"]
    await _transferir(client, eid, material["id_lista"], 4)
    resp = await client.post(
        f"/api/v1/equipos/{eid}/referencia",
        json={"lineas": [{"material_id": material["id_lista"],
                          "cantidad_semanal": 3}]},
    )
    assert resp.status_code == 201, resp.text

    antes = await _snapshot_negocio(session)
    await reportes_unidad.lineas_inventario(session, eid)
    await reportes_unidad.lineas_referencia(session, eid)
    # Las consultas dejan su transacción de lectura abierta: se revierte
    # antes del segundo snapshot (solo lectura, nada que persistir).
    await session.rollback()
    despues = await _snapshot_negocio(session)

    assert despues == antes


# ============================================================================
# Pruebas de API (T7) — GET /api/v1/reportes/inventario|referencia
# ============================================================================

RUTA_INV = "/api/v1/reportes/inventario"
RUTA_REF = "/api/v1/reportes/referencia"
RUTAS = (RUTA_INV, RUTA_REF)

_FILENAME = re.compile(
    r'^attachment; filename="acta-(inventario|referencia)-unidad-\d+-\d{4}-\d{2}-\d{2}\.xlsx"$'
)


async def _setup_stock(
    client: AsyncClient, *, descripciones: list[str]
) -> tuple[int, dict[str, int]]:
    """Unidad con stock de los materiales indicados (1 unidad cada uno) y
    una línea de Referencia por material (cantidad semanal 1)."""
    if not isinstance(client, AuthenticatedClient):
        raise TypeError("S01 authenticated scenario required")
    async with AuthenticatedClient(client.context, "admin-qa") as admin:
        equipo = await crear_equipo(admin, nombre="Unidad API")
        eid = equipo["equipo_id"]
        ids: dict[str, int] = {}
        for desc in descripciones:
            m = await crear_material(admin, descripcion=desc)
            ids[desc] = m["id_lista"]
            await _transferir(admin, eid, m["id_lista"], 1)
        resp = await admin.post(
            f"/api/v1/equipos/{eid}/referencia", json={
                "lineas": [{"material_id": mid, "cantidad_semanal": 1} for mid in ids.values()]
            },
        )
    client.context.assign_unit(client.identity.login, eid)
    assert resp.status_code == 201, resp.text
    return eid, ids


@pytest.mark.parametrize("ruta", RUTAS)
async def test_api_x_actor_ausente_o_invalido_422(ruta: str, tenant_access_spy: Any) -> None:
    """A11 / REQ-AUTHN-008: a missing session yields canonical 401 before
    tenant access, regardless of a forged legacy header."""
    from app.main import app

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as sin_actor:
        resp = await sin_actor.get(f"{ruta}?equipo_id=1")
    assert resp.status_code == 401, resp.text
    assert set(resp.json()) == {"error"}
    assert resp.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"X-Actor": "   "},
    ) as actor_invalido:
        resp = await actor_invalido.get(f"{ruta}?equipo_id=1")
    assert resp.status_code == 401, resp.text
    assert resp.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"
    assert tenant_access_spy.checkouts == 0


@pytest.mark.parametrize("ruta", RUTAS)
@pytest.mark.parametrize(
    "query,esperado",
    [
        ("", 422),                      # equipo_id requerido
        ("?equipo_id=0", 422),          # no positivo
        ("?equipo_id=-1", 422),
        ("?equipo_id=9999999999999", 422),  # fuera de INT4
        ("?equipo_id=1&formato=csv", 422),  # formato inválido
        ("?equipo_id=1&acta_id=3", 422),    # campo desconocido (extra_forbid)
    ],
)
async def test_api_422_validacion_de_parametros(
    client: AsyncClient, ruta: str, query: str, esperado: int
) -> None:
    resp = await client.get(f"{ruta}{query}")
    assert resp.status_code == esperado, resp.text
    assert set(resp.json()) == {"detail"}


@pytest.mark.parametrize("ruta", RUTAS)
async def test_api_404_unidad_inexistente(
    client: AsyncClient, ruta: str
) -> None:
    """RF-8: Unidad inexistente → 404 con cuerpo canónico de negocio."""
    resp = await client.get(f"{ruta}?equipo_id=999999")
    assert resp.status_code == 404, resp.text
    assert resp.json()["error"]["message"] == "Unidad no encontrada"


@pytest.mark.parametrize("ruta", RUTAS)
async def test_api_404_unidad_inactiva(
    client: AsyncClient, session: AsyncSession, ruta: str
) -> None:
    """RF-8: Unidad inactiva → 404 en json y xlsx (antes que 403)."""
    eid, _ = await _setup_stock(client, descripciones=["Mat Inactiva"])
    async with session.begin():
        await session.execute(
            text("UPDATE equipos SET is_active = false WHERE equipo_id = :e"),
            {"e": eid},
        )
    resp = await client.get(f"{ruta}?equipo_id={eid}")
    assert resp.status_code == 404, resp.text
    resp = await client.get(f"{ruta}?equipo_id={eid}&formato=xlsx")
    assert resp.status_code == 404, resp.text


@pytest.mark.parametrize("ruta", RUTAS)
async def test_api_404_sin_lineas_solo_en_xlsx(
    client: AsyncClient, ruta: str, client_admin: AsyncClient, auth_context,
) -> None:
    """RF-9: sin líneas, json devuelve 200 con lista vacía y xlsx 404."""
    equipo = await crear_equipo(client_admin, nombre="Unidad Vacía API")
    eid = equipo["equipo_id"]
    auth_context.assign_unit("qa", eid)
    resp = await client.get(f"{ruta}?equipo_id={eid}")
    assert resp.status_code == 200, resp.text
    assert resp.json()["lineas"] == []
    resp = await client.get(f"{ruta}?equipo_id={eid}&formato=xlsx")
    assert resp.status_code == 404, resp.text
    assert resp.json()["error"]["message"] == (
        "No hay líneas para el reporte indicado"
    )


@pytest.mark.parametrize("ruta", RUTAS)
async def test_api_403_actor_ajeno_y_precedencia_404_antes_403(
    client: AsyncClient, client_factory: Any, session: AsyncSession, ruta: str
) -> None:
    """RF-8: actor con scope pero sin membresía → 403 con el cuerpo de
    autorización vigente; la Unidad inexistente sigue siendo 404 antes."""
    eid, _ = await _setup_stock(client, descripciones=["Mat Ajeno"])
    # The real ajeno SZ has report permission initially but no Unit assignment.
    async with client_factory("ajeno") as ajeno:
        resp = await ajeno.get(f"{ruta}?equipo_id={eid}")
        assert resp.status_code == 403, resp.text
        error = resp.json()["error"]
        assert error["code"] == "AUTHORIZATION_FAILED"
        assert error["message"] == "El actor no tiene acceso a esta unidad"
        assert error["actor"] == "ajeno"

        resp = await ajeno.get(f"{ruta}?equipo_id=999999")
        assert resp.status_code == 404, resp.text


@pytest.mark.parametrize("ruta", RUTAS)
async def test_api_administrador_transversal(
    client: AsyncClient, client_admin: AsyncClient, ruta: str
) -> None:
    """RF-8: el administrador ve cualquier Unidad sin ser integrante."""
    eid, _ = await _setup_stock(client, descripciones=["Mat Admin"])
    resp = await client_admin.get(f"{ruta}?equipo_id={eid}")
    assert resp.status_code == 200, resp.text
    assert resp.json()["lineas"][0]["descripcion"] == "Mat Admin"


@pytest.mark.parametrize("ruta", RUTAS)
async def test_api_json_y_xlsx_mismas_lineas_mismo_orden(
    client: AsyncClient, ruta: str
) -> None:
    """RF-7/RF-5: json y xlsx comparten líneas y orden; el xlsx escribe
    CANT. (A), U.M. (B) y DESCRIPCION (E)."""
    eid, ids = await _setup_stock(
        client, descripciones=["Zeta", "Alfa", "Beta"]
    )
    resp = await client.get(f"{ruta}?equipo_id={eid}")
    assert resp.status_code == 200, resp.text
    lineas = resp.json()["lineas"]
    orden_json = [(l["descripcion"], l["u_m"]) for l in lineas]
    assert [d for d, _ in orden_json] == ["Alfa", "Beta", "Zeta"]

    resp = await client.get(f"{ruta}?equipo_id={eid}&formato=xlsx")
    assert resp.status_code == 200, resp.text
    ws = cast(Worksheet, load_workbook(io.BytesIO(resp.content)).active)
    filas = []
    for i in range(len(lineas)):
        fila = 10 + i
        filas.append(
            (ws.cell(fila, 5).value, ws.cell(fila, 2).value)
        )
    assert filas == orden_json
    assert ws.cell(10, 1).value == 1
    # Cabeceras rotuladas de la plantilla (RF-5).
    assert ws["A9"].value == "CANT." and ws["B9"].value == "U.M."
    assert ws["E9"].value == "DESCRIPCION"


@pytest.mark.parametrize("ruta", RUTAS)
async def test_api_cabeceras_de_descarga(
    client: AsyncClient, ruta: str
) -> None:
    """RF-13: Content-Disposition con nombre canónico y Cache-Control
    no-store."""
    eid, _ = await _setup_stock(client, descripciones=["Mat Cabecera"])
    resp = await client.get(f"{ruta}?equipo_id={eid}&formato=xlsx")
    assert resp.status_code == 200, resp.text
    assert resp.headers["cache-control"] == "no-store"
    assert _FILENAME.match(resp.headers["content-disposition"]), resp.headers[
        "content-disposition"
    ]
    assert f"-unidad-{eid}-" in resp.headers["content-disposition"]


async def test_api_limite_1000_lineas_422(
    client: AsyncClient, session: AsyncSession, client_admin: AsyncClient, auth_context,
) -> None:
    """RF-10: más de 1000 líneas → 422 solo para xlsx (json sigue 200)."""
    equipo = await crear_equipo(client_admin, nombre="Unidad Límite API")
    eid = equipo["equipo_id"]
    auth_context.assign_unit("qa", eid)
    async with session.begin():
        await session.execute(
            text(
                "INSERT INTO catalogo_materiales (descripcion, u_m) "
                "SELECT 'LIMITE ' || g, 'PZ' FROM generate_series(1, 1001) g"
            )
        )
        await session.execute(
            text(
                "INSERT INTO inventario_equipos "
                "(equipo_id, material_id, stock_actual) "
                "SELECT :e, id_lista, 1 FROM catalogo_materiales "
                "WHERE descripcion LIKE 'LIMITE %'"
            ),
            {"e": eid},
        )
    resp = await client.get(f"{RUTA_INV}?equipo_id={eid}&formato=xlsx")
    assert resp.status_code == 422, resp.text
    assert "límite" in resp.json()["error"]["message"]
    resp = await client.get(f"{RUTA_INV}?equipo_id={eid}")
    assert resp.status_code == 200, resp.text
    assert len(resp.json()["lineas"]) == 1001


async def test_api_ciclo_completo_no_escribe_nada(
    client: AsyncClient, session: AsyncSession
) -> None:
    """RF-12: un ciclo completo GET json + GET xlsx de ambos reportes deja
    intactas las tablas de negocio y el ledger de auditoría."""
    eid, _ = await _setup_stock(
        client, descripciones=["Mat Snapshot API"]
    )

    antes = await _snapshot_negocio(session)
    for ruta in RUTAS:
        resp = await client.get(f"{ruta}?equipo_id={eid}")
        assert resp.status_code == 200, resp.text
        resp = await client.get(f"{ruta}?equipo_id={eid}&formato=xlsx")
        assert resp.status_code == 200, resp.text
    despues = await _snapshot_negocio(session)

    assert despues == antes


async def test_t8_contrato_openapi_congelado(client: AsyncClient) -> None:
    """T8: el OpenAPI vivo expone ambos endpoints con el contrato congelado
    (`equipo_id` requerido INT4, `formato` json|xlsx, DTOs sin categoría y
    con `extra=forbid`)."""
    from app.main import app

    o = app.openapi()
    for ruta in RUTAS:
        op = o["paths"][ruta]["get"]
        params = {p["name"]: p for p in op["parameters"]}
        assert params["equipo_id"]["required"] is True
        assert params["equipo_id"]["schema"]["exclusiveMinimum"] == 0
        assert params["equipo_id"]["schema"]["maximum"] == 2147483647
        assert params["formato"]["schema"]["enum"] == ["json", "xlsx"]
        assert params["formato"]["schema"]["default"] == "json"
        assert "X-Actor" not in params
        ref = op["responses"]["200"]["content"]["application/json"]["schema"][
            "$ref"
        ]
        assert ref.endswith("/ReporteUnidadOut")

    schemas = o["components"]["schemas"]
    out = schemas["ReporteUnidadOut"]
    assert out["additionalProperties"] is False
    assert set(out["properties"]) == {
        "equipo_id",
        "equipo_nombre",
        "fecha",
        "lineas",
    }
    linea = schemas["LineaReporteUnidadOut"]
    assert linea["additionalProperties"] is False
    assert set(linea["properties"]) == {
        "material_id",
        "cantidad",
        "u_m",
        "descripcion",
    }
    assert "categoria" not in linea["properties"]


@pytest.mark.parametrize("ruta", RUTAS)
async def test_t8_log_estructurado_con_correlacion(
    client: AsyncClient, caplog: pytest.LogCaptureFixture, ruta: str
) -> None:
    """Constitución §6.1 (plan §4): cada consulta/exportación emite un log
    estructurado con `trace_id` de correlación, actor, Unidad y nº de líneas."""
    eid, _ = await _setup_stock(client, descripciones=["Mat Log"])
    with caplog.at_level("INFO", logger="p2.inventory"):
        resp = await client.get(
            f"{ruta}?equipo_id={eid}&formato=xlsx",
            headers={"X-Trace-Id": "trace-t8"},
        )
    assert resp.status_code == 200, resp.text
    registros = [
        r for r in caplog.records if r.getMessage() == "REPORTE_UNIDAD_EXPORTADO"
    ]
    assert len(registros) == 1
    r = registros[0]
    assert getattr(r, "trace_id") == "trace-t8"
    assert getattr(r, "actor") == "qa"
    assert getattr(r, "equipo_id") == eid
    assert getattr(r, "lineas") == 1


@pytest.mark.parametrize("zona", ["Pacific/Kiritimati", "Pacific/Pago_Pago"])
async def test_api_fecha_del_documento_usa_reportes_tz(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch, zona: str
) -> None:
    """RF-4: la fecha del documento (json y A6 del xlsx) es la fecha actual en
    `REPORTES_TZ`. Kiritimati (UTC+14) y Pago Pago (UTC-11) difieren siempre
    en un día, así que la prueba es determinista y no depende de la hora."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from app.api.v1 import reportes_unidad as router_mod

    eid, _ = await _setup_stock(client, descripciones=["Mat TZ"])
    monkeypatch.setattr(router_mod, "REPORTES_TZ", zona)

    antes = datetime.now(ZoneInfo(zona)).date()
    resp = await client.get(f"{RUTA_INV}?equipo_id={eid}")
    despues = datetime.now(ZoneInfo(zona)).date()
    assert resp.status_code == 200, resp.text
    fecha_json = resp.json()["fecha"]
    assert fecha_json in {antes.isoformat(), despues.isoformat()}

    resp = await client.get(f"{RUTA_INV}?equipo_id={eid}&formato=xlsx")
    assert resp.status_code == 200, resp.text
    ws = cast(Worksheet, load_workbook(io.BytesIO(resp.content)).active)
    assert ws["A6"].value.startswith("FECHA: ")
    dia = int(ws["A6"].value.split(" / ")[0].split(": ")[1])
    assert dia in {antes.day, despues.day}
    assert f"-{antes.isoformat()}.xlsx" in resp.headers["content-disposition"] or (
        f"-{despues.isoformat()}.xlsx" in resp.headers["content-disposition"]
    )


async def test_api_zonas_extremas_dan_fechas_distintas(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Control de la prueba anterior: la zona realmente cambia la fecha."""
    from app.api.v1 import reportes_unidad as router_mod

    eid, _ = await _setup_stock(client, descripciones=["Mat TZ2"])
    fechas = {}
    for zona in ("Pacific/Kiritimati", "Pacific/Pago_Pago"):
        monkeypatch.setattr(router_mod, "REPORTES_TZ", zona)
        resp = await client.get(f"{RUTA_INV}?equipo_id={eid}")
        fechas[zona] = resp.json()["fecha"]
    assert fechas["Pacific/Kiritimati"] != fechas["Pacific/Pago_Pago"]
