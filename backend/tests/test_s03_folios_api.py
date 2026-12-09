"""T04 contra la API autenticada y los tenants descartables de pytest."""

from datetime import date, datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

import psycopg
from psycopg.sql import Identifier, SQL
import pytest
from sqlalchemy.engine import make_url

from app.auth.permissions import Permission, ROLE_DEFAULT_PERMISSIONS, ROLE_TC
from app.config import REPORTES_TZ
from app.provisioning.grants import apply_tenant_runtime_grants
from tests.helpers.migraciones import alembic, esquema_en, sql


@pytest.fixture
def unidad(auth_context):
    [(equipo,)] = sql("INSERT INTO equipos (nombre) VALUES ('Unidad T04') RETURNING equipo_id")
    auth_context.assign_unit("tc-qa", equipo)
    return equipo


@pytest.fixture
def material(unidad):
    [(material,)] = sql("""
        INSERT INTO catalogo_materiales (codigo, descripcion, u_m, valor_unitario)
        VALUES ('T04-A', 'Material T04', 'PZ', 12.50) RETURNING id_lista
        """)
    sql("""
        INSERT INTO inventario_equipos (equipo_id, material_id, stock_actual) VALUES (%s, %s, 10)
        """, (unidad, material),
    )
    return material


def _folios(unidad):
    return f"/api/v1/equipos/{unidad}/folios"


async def _cerrar(client, unidad, material, *, cantidad, clave):
    resp = await client.post(f"/api/v1/equipos/{unidad}/consumos", json={
        "items": [{"material_id": material, "cantidad_consumida": cantidad}],
        "clave_idempotencia": clave,
    })
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _actividad(client, unidad, seguimiento):
    return await client.post(f"/api/v1/equipos/{unidad}/actividades", json={
        "seguimiento_id": seguimiento, "vehiculo": "Unidad 4", "clientes": "Solicitante",
        "direcciones": "Calle 4", "actividades": ["Instalación"], "comentarios": "Prueba T04",
    })


async def test_lista_en_orden_con_fecha_local_y_actividad_previo_backfill(
    unidad, material, client_factory,
):
    tc = client_factory("tc-qa")
    cierre_historico = datetime.fromisoformat("2020-01-03T05:30:00+00:00")
    with esquema_en("0032"):
        [(seguimiento,)] = sql("""
            INSERT INTO seguimientos (equipo_id, fecha, usuario, estado, closed_at)
            VALUES (%s, '2020-01-02', 'qa', 'CERRADA', %s) RETURNING id
            """, (unidad, cierre_historico),
        )
        sql("""
            INSERT INTO seguimiento_items (seguimiento_id, material_id, cantidad_tomada, cantidad_consumida)
            VALUES (%s, %s, 3, 2)
            """, (seguimiento, material),
        )
        alembic("upgrade", "0033")

        # REQ-ACTV-002: el folio conserva NULL y la actividad usa el catálogo.
        sql("UPDATE catalogo_materiales SET valor_unitario = 37 WHERE id_lista = %s", (material,))
        detalle = await tc.get(f"{_folios(unidad)}/1")
        assert detalle.status_code == 200, detalle.text
        historico = detalle.json()
        assert historico["acta_id"] is None and historico["actividad"] is None
        assert historico["materiales"] == [{
            "material_id": material, "codigo": "T04-A", "descripcion": "Material T04",
            "u_m": "PZ", "cantidad_consumida": 2.0, "valor_unitario": None,
        }]
        confirmada = await _actividad(tc, unidad, seguimiento)
        assert confirmada.status_code == 201, confirmada.text
        actividad = confirmada.json()
        assert actividad["folio"] == "R0001"
        assert actividad["seguimiento_id"] == seguimiento
        assert actividad["materiales"] == [{**historico["materiales"][0], "valor_unitario": 37}]

        nuevo = await _cerrar(tc, unidad, material, cantidad=1, clave="t04-a")
        ultimo = await _cerrar(tc, unidad, material, cantidad=2, clave="t04-b")
        listado = await tc.get(_folios(unidad))
        assert listado.status_code == 200, listado.text
        filas = listado.json()
        assert [(f["folio"], f["folio_num"], f["seguimiento_id"], f["acta_id"]) for f in filas] == [
            ("C-0003", 3, ultimo["seguimiento_id"], ultimo["acta_id"]),
            ("C-0002", 2, nuevo["seguimiento_id"], nuevo["acta_id"]),
            ("C-0001", 1, seguimiento, None),
        ]
        assert [f["actividad"] for f in filas] == [None, None, {
            "actividad_id": actividad["actividad_id"], "folio": "R0001",
        }]
        assert all(set(f) == {"folio", "folio_num", "seguimiento_id", "acta_id", "fecha_cierre", "fecha", "actividad"}
                   for f in filas)
        assert datetime.fromisoformat(filas[-1]["fecha_cierre"]) == cierre_historico
        assert filas[-1]["fecha"] == "2020-01-02"
        assert [date.fromisoformat(f["fecha"]) for f in filas] == [
            datetime.fromisoformat(f["fecha_cierre"]).astimezone(ZoneInfo(REPORTES_TZ)).date() for f in filas
        ]
        detalle_final = await tc.get(f"{_folios(unidad)}/1")
        assert detalle_final.status_code == 200, detalle_final.text
        assert detalle_final.json() == {**filas[-1], "materiales": historico["materiales"]}


async def test_detalle_conserva_snapshot_y_actividad_usa_precio_congelado(unidad, material, client_factory):
    tc = client_factory("tc-qa")
    cierre = await _cerrar(tc, unidad, material, cantidad=3, clave="congelado")
    ruta = f"{_folios(unidad)}/{cierre['folio_num']}"
    original = await tc.get(ruta)
    assert original.status_code == 200, original.text
    assert original.json()["materiales"] == cierre["materiales"]
    sql("""
        UPDATE catalogo_materiales SET descripcion = 'Material renombrado', valor_unitario = 80 WHERE id_lista = %s
        """, (material,),
    )
    await _cerrar(tc, unidad, material, cantidad=2, clave="cambia-stock")
    assert sql("SELECT stock_actual FROM inventario_equipos WHERE equipo_id = %s", (unidad,)) == [(5,)]
    despues = await tc.get(ruta)
    assert despues.status_code == 200 and despues.json() == original.json()

    confirmada = await _actividad(tc, unidad, cierre["seguimiento_id"])
    assert confirmada.status_code == 201, confirmada.text
    actividad = confirmada.json()
    assert [(i["material_id"], i["cantidad_consumida"], i["valor_unitario"]) for i in actividad["materiales"]] == [
        (material, 3, 12.50),
    ]
    repetida = await _actividad(tc, unidad, cierre["seguimiento_id"])
    assert repetida.status_code == 409, repetida.text
    assert repetida.json()["error"]["code"] == "ACTIVIDAD_DUPLICADA"
    assert sql("SELECT id, seguimiento_id FROM actividades_reportes") == [(actividad["actividad_id"], cierre["seguimiento_id"])]


async def test_otro_folio_y_cierre_de_otra_unidad_dan_404(unidad, material, client_factory, auth_context):
    tc = client_factory("tc-qa")
    cierre = await _cerrar(tc, unidad, material, cantidad=1, clave="unidad-a")
    [(otra,)] = sql("INSERT INTO equipos (nombre) VALUES ('Otra Unidad T04') RETURNING equipo_id")
    auth_context.assign_unit("tc-qa", otra)
    assert (await tc.get(_folios(otra))).json() == []
    ajeno = await tc.get(f"{_folios(otra)}/{cierre['folio_num']}")
    inexistente = await tc.get(f"{_folios(otra)}/9999")
    assert ajeno.status_code == inexistente.status_code == 404
    assert ajeno.json() == inexistente.json()

    resp = await _actividad(tc, otra, cierre["seguimiento_id"])
    assert resp.status_code == 404, resp.text
    assert resp.json()["error"]["code"] == "SEGUIMIENTO_NO_ENCONTRADO"
    assert sql("SELECT id FROM actividades_reportes") == []
    assert sql("SELECT id FROM auditoria_eventos WHERE tipo_accion = 'ACTIVIDAD_CONFIRMADA'") == []


async def test_no_integrante_no_puede_leer_folios(unidad, material, client_factory):
    tc = client_factory("tc-qa")
    cierre = await _cerrar(tc, unidad, material, cantidad=1, clave="solo-integrantes")
    ajeno = client_factory("intruso")
    for ruta in (_folios(unidad), f"{_folios(unidad)}/{cierre['folio_num']}"):
        resp = await ajeno.get(ruta)
        assert resp.status_code == 403, resp.text
        assert resp.json()["error"]["code"] == "AUTHORIZATION_FAILED"


async def test_integrante_sin_actividades_ver_denegado_antes_del_tenant(
    unidad, client_factory, tenant_access_spy, monkeypatch,
):
    # Los roles operativos tienen actividades.ver por defecto. Simula su ausencia
    # en la resolución real del principal, sin cambiar ningún permiso del producto.
    monkeypatch.setitem(ROLE_DEFAULT_PERMISSIONS, ROLE_TC,
                        ROLE_DEFAULT_PERMISSIONS[ROLE_TC] - {Permission.ACTIVIDADES_VER})
    tc = client_factory("tc-qa")
    assert (await tc.get(f"/api/v1/equipos/{unidad}")).status_code == 200
    antes = tenant_access_spy.checkouts
    for ruta in (_folios(unidad), f"{_folios(unidad)}/1"):
        resp = await tc.get(ruta)
        assert resp.status_code == 403, resp.text
        assert resp.json()["error"]["code"] == "PERMISSION_DENIED"
    assert tenant_access_spy.checkouts == antes


@pytest.fixture
async def otro_tenant(auth_context):
    # Un clon propio evita sembrar filas inmutables en el tenant B compartido por la suite.
    database = f"dms_t04_{uuid4().hex}"
    org = auth_context.organizations["b"]
    with psycopg.connect(auth_context.info["admin_url"], autocommit=True) as admin:
        admin.execute(SQL("CREATE DATABASE {} TEMPLATE dms_t_tpl").format(Identifier(database)))
        try:
            url = make_url(auth_context.info["tenant_b_native_url"]).set(database=database)
            with psycopg.connect(url.render_as_string(hide_password=False)) as tenant:
                apply_tenant_runtime_grants(tenant, "dms_suite_b_rt", "p2admin")
                equipo = tenant.execute("""
                    INSERT INTO equipos (equipo_id, nombre) VALUES (100004, 'Unidad tenant B T04') RETURNING equipo_id
                    """).fetchone()[0]
                material = tenant.execute("""
                    INSERT INTO catalogo_materiales (descripcion, u_m)
                    VALUES ('Material tenant B', 'PZ') RETURNING id_lista
                    """).fetchone()[0]
                tenant.execute("""
                    INSERT INTO inventario_equipos (equipo_id, material_id, stock_actual) VALUES (%s, %s, 8)
                    """, (equipo, material),
                )
            auth_context.execute("UPDATE organizations SET db_name = %s WHERE id = %s", (database, org))
            auth_context.account("admin-b-t04", role="OA", tenant="b")
            yield database, equipo, material
        finally:
            await auth_context.resolver.cache.evict(org)
            admin.execute(SQL("DROP DATABASE {}").format(Identifier(database)))


async def test_folios_no_consultan_otro_tenant(otro_tenant, client_factory, auth_context, monkeypatch):
    database, equipo, material = otro_tenant
    admin_b = client_factory("admin-b-t04")
    cierre = await _cerrar(admin_b, equipo, material, cantidad=1, clave="propio-b")
    rutas = (_folios(equipo), f"{_folios(equipo)}/{cierre['folio_num']}")
    assert (await admin_b.get(rutas[1])).json()["materiales"] == cierre["materiales"]

    cache = auth_context.resolver.cache
    get_original = cache.get
    bases = []

    async def registrar(entry, secret):
        bases.append(entry.database)
        return await get_original(entry, secret)

    monkeypatch.setattr(cache, "get", registrar)
    admin_a = client_factory("admin-qa")
    for ruta in rutas:
        resp = await admin_a.get(ruta, headers={"X-Database": database}, params={"tenant": "suite-b"})
        assert resp.status_code == 404, resp.text
        assert resp.json()["error"]["message"] == "Unidad no encontrada"
    assert bases == ["p2_test", "p2_test"]
