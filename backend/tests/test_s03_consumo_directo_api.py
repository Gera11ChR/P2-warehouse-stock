"""T03 contra la API real y el tenant descartable de pytest."""

import asyncio
from datetime import date, datetime
from io import BytesIO
from zoneinfo import ZoneInfo

import pytest
from openpyxl import load_workbook
from psycopg.types.json import Jsonb

from app.auth.permissions import Permission, ROUTE_PERMISSIONS
from app.config import REPORTES_TZ
from app.services import plantilla_reporte, transaccional
from tests.helpers.fabrica import sembrar_seguimiento_legado
from tests.helpers.migraciones import sql


def _unidad(nombre="Unidad T03"):
    return sql("INSERT INTO equipos (nombre) VALUES (%s) RETURNING equipo_id", (nombre,))[0][0]


@pytest.fixture
def materiales():
    return [
        sql("""
            INSERT INTO catalogo_materiales (codigo, descripcion, u_m, valor_unitario)
            VALUES (%s, %s, 'PZ', %s) RETURNING id_lista
            """, (codigo, f"Material {codigo}", precio),
        )[0][0]
        for codigo, precio in (("T03-A", 12.5), ("T03-B", 8), ("T03-C", 6))
    ]


def _sembrar_stock(unidad, materiales):
    sql("""
        INSERT INTO inventario_equipos (equipo_id, material_id, stock_actual)
        SELECT %s, material, 10 FROM unnest(%s::int[]) AS materiales(material)
        """, (unidad, materiales),
    )


@pytest.fixture
def unidad(materiales, auth_context):
    unidad = _unidad()
    _sembrar_stock(unidad, materiales)
    auth_context.assign_unit("tc-qa", unidad)
    return unidad


def _ruta(unidad):
    return f"/api/v1/equipos/{unidad}/consumos"


def _payload(material, cantidad=2, clave="t03"):
    return {"items": [{"material_id": material, "cantidad_consumida": cantidad}],
            "clave_idempotencia": clave}


def _estado():
    return {
        tabla: sql(f"SELECT to_jsonb(t) FROM {tabla} t ORDER BY to_jsonb(t)::text")
        for tabla in (
            "inventario_equipos", "seguimientos", "seguimiento_items", "consumo_folios",
            "actas_reportes", "auditoria_eventos", "operaciones_idempotencia",
        )
    }


async def test_cierre_directo_persiste_tres_lineas_folio_y_acta(unidad, materiales, client_factory):
    tc = client_factory("tc-qa")
    cantidades = (2.125, 3, 10)
    resp = await tc.post(_ruta(unidad), json={
        "items": [{"material_id": m, "cantidad_consumida": c} for m, c in zip(materiales, cantidades)],
        "observaciones": "Prueba T03", "clave_idempotencia": "tres-lineas",
    })
    assert resp.status_code == 201, resp.text
    cierre = resp.json()
    assert set(cierre) == {"folio", "folio_num", "acta_id", "seguimiento_id", "equipo_id", "fecha_cierre", "materiales"}
    assert (cierre["folio"], cierre["folio_num"], cierre["equipo_id"]) == ("C-0001", 1, unidad)
    assert cierre["acta_id"] > 0
    assert cierre["materiales"] == [
        {"material_id": m, "codigo": codigo, "descripcion": f"Material {codigo}", "u_m": "PZ",
         "cantidad_consumida": c, "valor_unitario": precio}
        for m, c, codigo, precio in zip(materiales, cantidades, ("T03-A", "T03-B", "T03-C"), (12.5, 8, 6))
    ]
    fecha_cierre = datetime.fromisoformat(cierre["fecha_cierre"])
    assert sql("SELECT id, estado, fecha, closed_at, observaciones FROM seguimientos") == [
        (cierre["seguimiento_id"], "CERRADA", fecha_cierre.astimezone(ZoneInfo(REPORTES_TZ)).date(),
         fecha_cierre, "Prueba T03")
    ]
    assert sql("SELECT material_id, stock_actual FROM inventario_equipos ORDER BY material_id") == list(
        zip(materiales, (7.875, 7, 0))
    )
    acta = await tc.get("/api/v1/reportes/consumo", params={"acta_id": cierre["acta_id"]})
    assert acta.status_code == 200, acta.text
    assert [r["seguimiento_id"] for r in acta.json()["actas"]] == [cierre["seguimiento_id"]]


@pytest.mark.parametrize("caso", ["ausente", "vacia", "blancos", "larga", "extra", "cero", "negativa", "precision", "duplicada", "insuficiente"])
async def test_entrada_invalida_y_stock_insuficiente_no_escriben(caso, unidad, materiales, client_factory):
    tc = client_factory("tc-qa")
    material, otro, _ = materiales
    payload = _payload(material)
    if caso == "ausente":
        del payload["clave_idempotencia"]
    elif caso in {"vacia", "blancos", "larga"}:
        payload["clave_idempotencia"] = {"vacia": "", "blancos": "  ", "larga": "a" * 101}[caso]
    elif caso == "extra":
        payload["actor"] = "admin-qa"
    else:
        linea = {"material_id": material if caso == "duplicada" else otro,
                 "cantidad_consumida": {"cero": 0, "negativa": -1, "precision": 0.1234,
                                        "duplicada": 2, "insuficiente": 11}[caso]}
        payload["items"].append(linea)
    antes = _estado()
    resp = await tc.post(_ruta(unidad), json=payload)
    assert resp.status_code == (400 if caso == "insuficiente" else 422), resp.text
    assert _estado() == antes
    actas = await tc.get("/api/v1/reportes/consumo")
    assert actas.status_code == 200 and actas.json()["actas"] == []


async def test_reenvio_serial_repite_snapshot_aunque_cambie_catalogo(unidad, materiales, client_factory):
    tc = client_factory("tc-qa")
    original = await tc.post(_ruta(unidad), json=_payload(materiales[0]))
    assert original.status_code == 201, original.text
    sql("UPDATE catalogo_materiales SET valor_unitario = 99 WHERE id_lista = %s", (materiales[0],))
    antes = _estado()
    replay = await tc.post(_ruta(unidad), json=_payload(materiales[0], cantidad=8))
    assert replay.status_code == 200, replay.text
    assert replay.json() == original.json()
    assert _estado() == antes


def _assert_conflicto_sin_divulgar(resp, mensaje):
    assert resp.status_code == 409, resp.text
    assert resp.json() == {"error": {"code": "BUSINESS_RULE_VIOLATION", "message": mensaje, "coordinates": []}}


@pytest.mark.parametrize("otra_unidad", [False, True], ids=["misma-unidad", "otra-unidad"])
async def test_reenvio_concurrente_pasa_por_guarda_sql(
    otra_unidad, unidad, materiales, client_factory, auth_context, monkeypatch,
):
    destino = unidad
    if otra_unidad:
        destino = _unidad("Otra Unidad T03")
        _sembrar_stock(destino, materiales)
        auth_context.assign_unit("tc-qa", destino)
    consulta_original = transaccional.resultado_idempotente
    prechequeos = asyncio.Barrier(2)

    async def leer_resultado(*args, **kwargs):
        previo = await consulta_original(*args, **kwargs)
        if previo is None:
            await asyncio.wait_for(prechequeos.wait(), timeout=10)
        return previo

    monkeypatch.setattr(transaccional, "resultado_idempotente", leer_resultado)
    a, b = client_factory("tc-qa"), client_factory("tc-qa")
    await asyncio.gather(a.authenticate(), b.authenticate())
    respuestas = await asyncio.gather(
        a.post(_ruta(unidad), json=_payload(materiales[0])),
        b.post(_ruta(destino), json=_payload(materiales[0])),
    )
    assert sorted(r.status_code for r in respuestas) == ([201, 409] if otra_unidad else [200, 201])
    original = next(r.json() for r in respuestas if r.status_code == 201)
    repetida = next(r for r in respuestas if r.status_code != 201)
    if otra_unidad:
        _assert_conflicto_sin_divulgar(repetida, "La clave de idempotencia ya fue utilizada para otra Unidad.")
    else:
        assert repetida.json() == original
    assert sql("SELECT seguimiento_id, folio_num FROM consumo_folios") == [(original["seguimiento_id"], 1)]
    assert sql("SELECT stock_actual FROM inventario_equipos WHERE material_id = %s ORDER BY stock_actual",
               (materiales[0],)) == ([(8,), (10,)] if otra_unidad else [(8,)])


async def test_clave_de_otro_actor_u_otra_unidad_no_divulga_resultado(
    unidad, materiales, client_factory, auth_context,
):
    otra_unidad = _unidad("Otra Unidad T03")
    _sembrar_stock(otra_unidad, materiales)
    auth_context.assign_unit("tc-qa", otra_unidad)
    auth_context.account("otro-tecnico", role="TC")
    auth_context.assign_unit("otro-tecnico", unidad)
    tc, otro_tc = client_factory("tc-qa"), client_factory("otro-tecnico")
    payload = _payload(materiales[0])
    original = await tc.post(_ruta(unidad), json=payload)
    assert original.status_code == 201, original.text
    antes = _estado()
    otro_actor = await otro_tc.post(_ruta(unidad), json=payload)
    _assert_conflicto_sin_divulgar(otro_actor, "La clave de idempotencia ya fue utilizada por otro actor.")
    otra = await tc.post(_ruta(otra_unidad), json=payload)
    _assert_conflicto_sin_divulgar(otra, "La clave de idempotencia ya fue utilizada para otra Unidad.")
    assert _estado() == antes


async def test_supervisor_sin_permiso_y_tecnico_sin_membresia_denegados(
    unidad, materiales, client_factory, auth_context,
):
    auth_context.assign_unit("qa", unidad)
    auth_context.account("tecnico-ajeno", role="TC")
    precierre = _estado()
    for login in ("qa", "tecnico-ajeno"):
        resp = await client_factory(login).post(_ruta(unidad), json=_payload(materiales[0]))
        assert resp.status_code == 403, resp.text
    assert _estado() == precierre
    permitido = await client_factory("tc-qa").post(_ruta(unidad), json=_payload(materiales[0]))
    assert permitido.status_code == 201, permitido.text


async def test_apertura_y_agregar_todo_retirados_y_cierre_legado_con_folio(
    unidad, materiales, client_factory,
):
    tc = client_factory("tc-qa")
    linea = {"material_id": materiales[0], "cantidad_tomada": 4}
    seguimiento = sembrar_seguimiento_legado(unidad, [linea], observaciones="Apertura legada")
    ruta = f"/api/v1/equipos/{unidad}/seguimientos"
    antes = _estado()
    assert (await tc.post(ruta, json={"items": [linea]})).status_code == 405
    assert (await tc.post(f"{ruta}/{seguimiento}/agregar-todo")).status_code == 404
    assert _estado() == antes
    assert ("POST", "/api/v1/equipos/{equipo_id}/seguimientos") not in ROUTE_PERMISSIONS
    assert ("POST", "/api/v1/equipos/{equipo_id}/seguimientos/{seguimiento_id}/agregar-todo") not in ROUTE_PERMISSIONS
    assert ROUTE_PERMISSIONS[("POST", "/api/v1/equipos/{equipo_id}/consumos")] == {Permission.CONSUMO_OPERAR}

    resp = await tc.post(f"{ruta}/{seguimiento}/cerrar", json={"consumidos": [
        {"material_id": materiales[0], "cantidad_consumida": 3}
    ]})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert set(body) == {"id", "equipo_id", "fecha", "observaciones", "usuario", "estado", "created_at",
                         "updated_at", "closed_at", "items"}
    assert (body["id"], body["estado"], body["observaciones"]) == (seguimiento, "CERRADA", "Apertura legada")
    assert [(i["material_id"], i["cantidad_tomada"], i["cantidad_consumida"]) for i in body["items"]] == [
        (materiales[0], 4, 3)
    ]
    assert (await tc.get(f"{ruta}/{seguimiento}")).json() == body
    assert (await tc.get(ruta)).json() == {"seguimientos": [body]}
    assert sql("""
        SELECT f.folio_num, a.snapshot->>'folio' FROM consumo_folios f
        JOIN actas_reportes a ON a.id = f.acta_id WHERE f.seguimiento_id = %s
        """, (seguimiento,),
    ) == [(1, "C-0001")]


def _acta_consumo_historica(unidad, material, instante):
    fecha = instante.astimezone(ZoneInfo(REPORTES_TZ)).date()
    seguimiento = sql("""
        INSERT INTO seguimientos (equipo_id, fecha, usuario, estado, closed_at)
        VALUES (%s, %s, 'qa', 'CERRADA', %s) RETURNING id
        """, (unidad, fecha, instante),
    )[0][0]
    snapshot = {"equipo_id": unidad, "items": [{"material_id": material, "descripcion": "Material nocturno",
                                                "u_m": "PZ", "cantidad_tomada": 2, "cantidad_consumida": 2}]}
    return sql("""
        INSERT INTO actas_reportes (tipo, seguimiento_id, snapshot, created_at)
        VALUES ('CONSUMO', %s, %s, %s) RETURNING id
        """, (seguimiento, Jsonb(snapshot), instante),
    )[0][0]


@pytest.fixture
def sesion_reporte_utc():
    # Solo el rol HTTP del tenant descartable, antes de abrir sus conexiones.
    sql("ALTER ROLE dms_suite_a_rt IN DATABASE p2_test SET timezone TO 'UTC'")
    try:
        yield
    finally:
        sql("ALTER ROLE dms_suite_a_rt IN DATABASE p2_test RESET timezone")


async def test_reportes_consumo_dia_local_y_limite_exclusivo_sin_cambiar_entrega(
    unidad, materiales, client_factory, sesion_reporte_utc,
):
    tc = client_factory("tc-qa")
    instante = datetime.fromisoformat("2026-12-09T05:30:00+00:00")
    nocturno = _acta_consumo_historica(unidad, materiales[0], instante)
    medianoche = _acta_consumo_historica(
        unidad, materiales[0], datetime.fromisoformat("2026-12-09T06:00:00+00:00")
    )
    desde = {"desde": "2026-12-08", "hasta": "2026-12-08"}
    ruta = "/api/v1/reportes/consumo"
    assert [a["acta_id"] for a in (await tc.get(ruta, params=desde)).json()["actas"]] == [nocturno]
    assert [a["acta_id"] for a in (await tc.get(ruta, params={"desde": "2026-12-09"})).json()["actas"]] == [medianoche]
    excel = await tc.get(ruta, params={**desde, "acta_id": nocturno, "formato": "normal"})
    assert excel.status_code == 200, excel.text
    assert excel.headers["content-disposition"] == 'attachment; filename="acta-consumo-normal-2026-12-08.xlsx"'
    assert load_workbook(BytesIO(excel.content)).active["A6"].value == "FECHA: 08 / DICIEMBRE / 2026"

    almacen = sql("SELECT almacen_id FROM secciones WHERE nombre = 'Inventario General'")[0][0]
    mov = sql("""
        INSERT INTO movimientos_cabecera (tipo_movimiento, usuario, origen_almacen_id, destino_equipo_id)
        VALUES ('TEAMS', 'qa', %s, %s) RETURNING id
        """, (almacen, unidad),
    )[0][0]
    entrega = sql("""
        INSERT INTO actas_reportes (tipo, movimiento_id, snapshot, created_at)
        VALUES ('ENTREGA', %s, %s, %s) RETURNING id
        """, (mov, Jsonb({"destino_equipo": {"equipo_id": unidad}, "items": []}), instante),
    )[0][0]
    ruta = "/api/v1/reportes/entrega"
    assert (await tc.get(ruta, params=desde)).json()["actas"] == []
    entrega_excel = await tc.get(ruta, params={"desde": date(2026, 12, 9), "acta_id": entrega, "formato": "normal"})
    assert entrega_excel.status_code == 200, entrega_excel.text
    assert entrega_excel.headers["content-disposition"] == 'attachment; filename="acta-entrega-normal-2026-12-09.xlsx"'


async def test_exportar_acta_tres_veces_incluso_con_fallo_no_muta_cierre(
    unidad, materiales, client_factory, monkeypatch,
):
    tc = client_factory("tc-qa", raise_app_exceptions=False)
    cierre = await tc.post(_ruta(unidad), json=_payload(materiales[0]))
    assert cierre.status_code == 201, cierre.text
    params = {"acta_id": cierre.json()["acta_id"], "formato": "normal"}
    antes = _estado()
    generar_acta = plantilla_reporte.generar_acta

    def fallar(**kwargs):
        raise RuntimeError("Fallo de exportación de prueba")

    ruta = "/api/v1/reportes/consumo"
    primero = await tc.get(ruta, params=params)
    assert primero.status_code == 200, primero.text
    assert _estado() == antes
    monkeypatch.setattr(plantilla_reporte, "generar_acta", fallar)
    fallido = await tc.get(ruta, params=params)
    assert fallido.status_code == 500, fallido.text
    assert _estado() == antes
    monkeypatch.setattr(plantilla_reporte, "generar_acta", generar_acta)
    tercero = await tc.get(ruta, params=params)
    assert tercero.status_code == 200, tercero.text
    assert tercero.headers["content-disposition"] == primero.headers["content-disposition"]
    assert load_workbook(BytesIO(tercero.content)).active["A10"].value == 2
    assert _estado() == antes
