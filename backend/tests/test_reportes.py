"""Reportes oficiales — Acta de Entrega y Acta de Consumo (XLSX).

REQ-P2-REP-001..008 / REQ-P2-CON-005.

  * GET /api/v1/reportes/entrega  (hito A: TEAMS confirmado -> CONFIRMADO).
  * GET /api/v1/reportes/consumo  (hito B: cierre de seguimiento).
  * formato=json|normal|extenso; CSV legacy DESCARTADO.

Las actas son snapshots jsonb escritos por PostgreSQL en la transacción del
evento (trigger tg_acta_entrega / fn_cerrar_seguimiento); el XLSX se genera
bajo demanda inyectando datos sobre las plantillas corporativas.
"""

import io
import re
from datetime import date, timedelta
from typing import Any, cast

from sqlalchemy import select

from app.models import AuditoriaEvento
from app.auth.permissions import Permission
from tests.helpers.authenticated import AuthenticatedClient

import pytest
from httpx import AsyncClient
from openpyxl import load_workbook
from openpyxl.worksheet.worksheet import Worksheet

from app.services.plantilla_reporte import MEDIA_TYPE_XLSX
from tests.helpers.fabrica import (
    borrador_devol,
    borrador_teams,
    carga_inicial,
    crear_equipo,
    crear_material,
    procesar,
)


async def _entrega(
    client: AsyncClient,
    *,
    equipo_nombre: str = "Equipo Reportes",
    integrantes: list[str] | None = None,
    descripcion: str = "CABLE FIBRA OPTICA ADSS 12 HILOS",
    u_m: str = "METRO (M)",
    cantidad: int = 50,
) -> tuple[dict, dict, dict]:
    """TEAMS confirmado (Inventario General -> equipo): PostgreSQL registra
    el Acta de Entrega en la misma transacción de la confirmación."""
    if not isinstance(client, AuthenticatedClient):
        raise TypeError("S01 authenticated scenario required")
    async with AuthenticatedClient(client.context, "admin-qa") as admin:
        material = await crear_material(
            admin, descripcion=descripcion, u_m=u_m, nueva_categoria="Cables"
        )
        equipo = await crear_equipo(
            admin, nombre=equipo_nombre, integrantes=integrantes
        )
        await carga_inicial(admin, material_id=material["id_lista"], cantidad=200)
    if client.identity.role == "SZ":
        client.context.assign_unit(client.identity.login, equipo["equipo_id"])
        client.context.grant(client.identity.login, Permission.TRANSFERENCIAS_OPERAR)
    borrador = await borrador_teams(
        client,
        almacen_id=1,
        equipo_id=equipo["equipo_id"],
        material_id=material["id_lista"],
        cantidad=cantidad,
    )
    await procesar(client, borrador["id"])
    return material, equipo, borrador


async def _consumo(
    client: AsyncClient, material: dict, equipo: dict, *, tomada=20, consumido=15
) -> dict:
    if not isinstance(client, AuthenticatedClient):
        raise TypeError("S01 authenticated scenario required")
    if client.identity.role == "SZ":
        client.context.grant(client.identity.login, Permission.CONSUMO_OPERAR)
    resp = await client.post(
        f"/api/v1/equipos/{equipo['equipo_id']}/seguimientos",
        json={"items": [{"material_id": material["id_lista"], "cantidad_tomada": tomada}]},
    )
    assert resp.status_code == 201, resp.text
    seguimiento = resp.json()
    resp = await client.post(
        f"/api/v1/equipos/{equipo['equipo_id']}/seguimientos/"
        f"{seguimiento['id']}/cerrar",
        json={
            "consumidos": [
                {"material_id": material["id_lista"], "cantidad_consumida": consumido}
            ]
        },
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _eventos_acta(session, tipo: str) -> list[AuditoriaEvento]:
    return list(
        (
            await session.execute(
                select(AuditoriaEvento)
                .where(AuditoriaEvento.tipo_accion == tipo)
                .order_by(AuditoriaEvento.id)
            )
        ).scalars()
    )


def _xlsx(resp) -> Worksheet:
    assert resp.status_code == 200, resp.text
    return cast(Worksheet, load_workbook(io.BytesIO(resp.content)).active)


# ── Hito A: Acta de Entrega ────────────────────────────────────────────────


@pytest.mark.critical
async def test_REQ_P2_REP_003_confirmar_teams_registra_acta_de_entrega(
    client: AsyncClient,
) -> None:
    """Al confirmar TEAMS (estado CONFIRMADO) el acta queda registrada y
    consultable, con snapshot del equipo destino y las líneas entregadas."""
    material, equipo, borrador = await _entrega(client)

    resp = await client.get("/api/v1/reportes/entrega")
    assert resp.status_code == 200
    actas = resp.json()["actas"]
    assert len(actas) == 1
    acta = actas[0]
    assert acta["tipo"] == "ENTREGA"
    assert acta["movimiento_id"] == borrador["id"]
    assert acta["equipo_id"] == equipo["equipo_id"]
    assert acta["equipo_nombre"] == "Equipo Reportes"
    assert acta["usuario"] == "qa"
    item = acta["items"][0]
    assert item["material_id"] == material["id_lista"]
    assert item["descripcion"] == "CABLE FIBRA OPTICA ADSS 12 HILOS"
    assert item["u_m"] == "METRO (M)"
    assert item["categoria"] == "Cables"
    assert item["cantidad"] == 50


async def test_borrador_sin_confirmar_no_genera_acta(
    client: AsyncClient, client_admin: AsyncClient, auth_context,
) -> None:
    material = await crear_material(client_admin, descripcion="Sin confirmar")
    equipo = await crear_equipo(client_admin, nombre="Equipo Borrador")
    await carga_inicial(client_admin, material_id=material["id_lista"], cantidad=10)
    auth_context.assign_unit("qa", equipo["equipo_id"])
    auth_context.grant("qa", Permission.TRANSFERENCIAS_OPERAR)
    await borrador_teams(
        client,
        almacen_id=1,
        equipo_id=equipo["equipo_id"],
        material_id=material["id_lista"],
        cantidad=5,
    )
    resp = await client.get("/api/v1/reportes/entrega")
    assert resp.json()["actas"] == []


async def test_devol_no_genera_acta_de_entrega(client: AsyncClient) -> None:
    material, equipo, _ = await _entrega(client, cantidad=30)
    devol = await borrador_devol(
        client,
        equipo_id=equipo["equipo_id"],
        almacen_id=1,
        material_id=material["id_lista"],
        cantidad=10,
    )
    await procesar(client, devol["id"])
    actas = (await client.get("/api/v1/reportes/entrega")).json()["actas"]
    assert [a["tipo"] for a in actas] == ["ENTREGA"]  # solo la del TEAMS


@pytest.mark.critical
@pytest.mark.parametrize(
    "formato,titulo,primera_fila,celda_titulo,celda_fecha",
    [
        # RF-3: título en A2 (Normal) / B2 (Extenso).
        # RF-2: fecha en A6 (Normal) / A5 (Extenso).
        ("normal", "ACTA DE ENTREGA DE EQUIPOS Y MATERIALES", 10, "A2", "A6"),
        ("extenso", "ACTA DE ENTREGA DE MATERIALES", 9, "B2", "A5"),
    ],
)
async def test_REQ_P2_REP_002_entrega_xlsx_sobre_plantilla_corporativa(
    client: AsyncClient,
    formato: str,
    titulo: str,
    primera_fila: int,
    celda_titulo: str,
    celda_fecha: str,
) -> None:
    """RF-1/RF-2/RF-3: A=CANT., B=U.M. (combinada B:D), E=DESCRIPCIÓN;
    fecha y título en la celda propia de cada plantilla."""
    await _entrega(client)

    resp = await client.get(f"/api/v1/reportes/entrega?formato={formato}")
    assert resp.headers["content-type"].startswith(MEDIA_TYPE_XLSX)
    disposicion = resp.headers["content-disposition"]
    assert re.fullmatch(
        rf'attachment; filename="acta-entrega-{formato}-\d{{4}}-\d{{2}}-\d{{2}}\.xlsx"',
        disposicion,
    )
    ws = _xlsx(resp)
    assert ws[celda_titulo].value == titulo
    if formato == "extenso":
        # La plantilla Extenso combina el título B2:E2.
        assert "B2:E2" in {str(r) for r in ws.merged_cells.ranges}
    assert ws[celda_fecha].value.startswith("FECHA: ")
    assert ws.cell(row=primera_fila, column=1).value == 50  # A = CANT.
    assert ws.cell(row=primera_fila, column=2).value == "METRO (M)"  # B = U.M.
    assert ws.cell(row=primera_fila, column=5).value == "CABLE FIBRA OPTICA ADSS 12 HILOS"
    # RF-1: la U.M. ocupa la celda combinada B:D de la fila de datos.
    merge_um = f"B{primera_fila}:D{primera_fila}"
    assert merge_um in {str(r) for r in ws.merged_cells.ranges}
    assert len(cast(Any, ws)._images) == 1  # logo corporativo conservado


async def test_entrega_xlsx_por_acta_individual(client: AsyncClient) -> None:
    await _entrega(client, equipo_nombre="Equipo Uno", descripcion="Material Uno")
    material2, _, _ = await _entrega(
        client, equipo_nombre="Equipo Dos", descripcion="Material Dos", cantidad=7
    )
    actas = (await client.get("/api/v1/reportes/entrega")).json()["actas"]
    assert len(actas) == 2
    segunda = next(a for a in actas if a["equipo_nombre"] == "Equipo Dos")

    ws = _xlsx(
        await client.get(
            f"/api/v1/reportes/entrega?formato=normal&acta_id={segunda['acta_id']}"
        )
    )
    assert ws["E10"].value == "Material Dos"  # E = DESCRIPCIÓN
    assert ws["A10"].value == 7  # A = CANT.
    assert ws["B10"].value == "METRO (M)"  # B = U.M.
    assert ws["E11"].value is None  # solo esa acta
    assert ws["B11"].value is None  # solo esa acta


# ── Hito B: Acta de Consumo ────────────────────────────────────────────────


@pytest.mark.critical
async def test_REQ_P2_CON_005_cerrar_seguimiento_genera_acta_de_consumo(
    client: AsyncClient,
) -> None:
    material, equipo, _ = await _entrega(client)
    await _consumo(client, material, equipo, tomada=20, consumido=15)

    resp = await client.get("/api/v1/reportes/consumo")
    actas = resp.json()["actas"]
    assert len(actas) == 1
    acta = actas[0]
    assert acta["tipo"] == "CONSUMO"
    assert acta["equipo_id"] == equipo["equipo_id"]
    assert acta["seguimiento_id"] is not None
    item = acta["items"][0]
    # tomada y consumida las registra fn_cerrar_seguimiento (sin sobrante).
    assert item["cantidad_tomada"] == 20
    assert item["cantidad_consumida"] == 15
    assert "cantidad_sobrante" not in item


async def test_seguimiento_abierto_no_genera_acta_de_consumo(
    client: AsyncClient, auth_context,
) -> None:
    material, equipo, _ = await _entrega(client)
    auth_context.grant("qa", Permission.CONSUMO_OPERAR)
    resp = await client.post(
        f"/api/v1/equipos/{equipo['equipo_id']}/seguimientos",
        json={"items": [{"material_id": material["id_lista"], "cantidad_tomada": 10}]},
    )
    assert resp.status_code == 201
    assert (await client.get("/api/v1/reportes/consumo")).json()["actas"] == []


@pytest.mark.critical
@pytest.mark.parametrize(
    "formato,primera_fila,celda_titulo,celda_fecha,celda_obsoleta",
    [
        # RF-3: título en A2 (Normal) / B2 (Extenso).
        # RF-2: fecha en A6 (Normal) / A5 (Extenso). La celda obsoleta es la
        # que usaba el mapeo anterior (A5 en Normal, A2 en Extenso).
        ("normal", 10, "A2", "A6", "A5"),
        ("extenso", 9, "B2", "A5", "A2"),
    ],
)
async def test_REQ_P2_REP_004_consumo_xlsx_titulo_y_cantidad_consumida(
    client: AsyncClient,
    formato: str,
    primera_fila: int,
    celda_titulo: str,
    celda_fecha: str,
    celda_obsoleta: str,
) -> None:
    """RF-1/RF-2/RF-3: el acta de CONSUMO reemplaza el título en la celda
    propia del formato, escribe la fecha en su celda y usa A=CANT.,
    B=U.M. (B:D), E=DESCRIPCIÓN."""
    material, equipo, _ = await _entrega(client)
    await _consumo(client, material, equipo, tomada=20, consumido=15)

    resp = await client.get(f"/api/v1/reportes/consumo?formato={formato}")
    assert re.fullmatch(
        rf'attachment; filename="acta-consumo-{formato}-[\d-]+\.xlsx"',
        resp.headers["content-disposition"],
    )
    ws = _xlsx(resp)
    assert ws[celda_titulo].value == "ACTA DE CONSUMO"
    assert ws[celda_fecha].value.startswith("FECHA: ")
    assert ws[celda_obsoleta].value is None  # nada en la celda del otro formato
    assert ws.cell(row=primera_fila, column=1).value == 15  # A = CANT. consumida
    assert ws.cell(row=primera_fila, column=2).value == "METRO (M)"  # B = U.M.
    assert ws.cell(row=primera_fila, column=5).value == "CABLE FIBRA OPTICA ADSS 12 HILOS"
    assert len(cast(Any, ws)._images) == 1


async def test_consumo_xlsx_omite_lineas_sin_consumo(client: AsyncClient) -> None:
    """Una línea sin consumo (consumida = 0) no certifica consumo."""
    material, equipo, _ = await _entrega(client)
    await _consumo(client, material, equipo, tomada=20, consumido=0)
    assert (await client.get("/api/v1/reportes/consumo")).json()["actas"]
    ws = _xlsx(await client.get("/api/v1/reportes/consumo?formato=normal"))
    assert ws["B10"].value is None  # B = U.M.
    assert ws["E10"].value is None  # E = DESCRIPCIÓN


# ── Contrato: CSV descartado, ruta legacy eliminada, errores ───────────────


@pytest.mark.parametrize("ruta", ["entrega", "consumo"])
async def test_REQ_P2_REP_001_formato_csv_descartado(
    client: AsyncClient, ruta: str
) -> None:
    resp = await client.get(f"/api/v1/reportes/{ruta}?formato=csv")
    assert resp.status_code == 422


async def test_ruta_legacy_reportes_despliegues_eliminada(
    client: AsyncClient,
) -> None:
    assert (await client.get("/api/v1/reportes/despliegues")).status_code == 404
    assert (
        await client.get("/api/v1/reportes/despliegues?format=csv")
    ).status_code == 404


@pytest.mark.parametrize("ruta", ["entrega", "consumo"])
async def test_xlsx_sin_actas_devuelve_404(client: AsyncClient, ruta: str) -> None:
    resp = await client.get(f"/api/v1/reportes/{ruta}?formato=normal")
    assert resp.status_code == 404
    assert resp.json()["error"]["message"] == "No hay actas para los filtros indicados"


# ── Aislamiento por equipo y filtros ───────────────────────────────────────


@pytest.mark.critical
async def test_aislamiento_actor_regular_solo_ve_sus_equipos(
    client: AsyncClient, client_admin: AsyncClient
) -> None:
    await _entrega(client, equipo_nombre="Equipo Propio")
    # El equipo ajeno lo opera el administrador (qa no es integrante).
    _, ajeno, _ = await _entrega(
        client_admin,
        equipo_nombre="Equipo Ajeno",
        integrantes=["otro"],
        descripcion="Ajeno",
    )

    propios = (await client.get("/api/v1/reportes/entrega")).json()["actas"]
    assert [a["equipo_nombre"] for a in propios] == ["Equipo Propio"]

    # Equipo ajeno explícito -> 403 (pertenencia exigida).
    resp = await client.get(f"/api/v1/reportes/entrega?equipo_id={ajeno['equipo_id']}")
    assert resp.status_code == 403
    # El XLSX tampoco filtra datos ajenos.
    ws = _xlsx(await client.get("/api/v1/reportes/entrega?formato=normal"))
    assert ws["E10"].value != "Ajeno"  # E = DESCRIPCIÓN

    # El administrador ve todos los equipos.
    todos = (await client_admin.get("/api/v1/reportes/entrega")).json()["actas"]
    assert {a["equipo_nombre"] for a in todos} == {"Equipo Propio", "Equipo Ajeno"}


async def test_acta_id_de_equipo_ajeno_no_es_exportable(
    client: AsyncClient, client_admin: AsyncClient
) -> None:
    """El aislamiento aplica también al exportar un acta por id: un actor
    regular no puede obtener (ni listar) el acta de un equipo ajeno."""
    await _entrega(client, equipo_nombre="Equipo Propio")
    await _entrega(
        client_admin,
        equipo_nombre="Equipo Ajeno",
        integrantes=["otro"],
        descripcion="Ajeno",
    )
    ajena = next(
        a
        for a in (await client_admin.get("/api/v1/reportes/entrega")).json()["actas"]
        if a["equipo_nombre"] == "Equipo Ajeno"
    )
    base = f"/api/v1/reportes/entrega?acta_id={ajena['acta_id']}"
    assert (await client.get(base)).json()["actas"] == []
    assert (await client.get(base + "&formato=normal")).status_code == 404
    # El administrador sí puede exportarla.
    ws = _xlsx(await client_admin.get(base + "&formato=normal"))
    assert ws["E10"].value == "Ajeno"  # E = DESCRIPCIÓN


async def test_actor_sin_equipos_ve_reporte_vacio(
    client: AsyncClient, client_factory
) -> None:
    await _entrega(client)
    extraño = client_factory("extrano")
    try:
        resp = await extraño.get("/api/v1/reportes/consumo")
        assert resp.status_code == 200
        assert resp.json()["actas"] == []
        assert (await extraño.get("/api/v1/reportes/entrega")).json()["actas"] == []
    finally:
        await extraño.aclose()


async def test_filtros_equipo_y_rango_de_fechas(client: AsyncClient) -> None:
    _, e1, _ = await _entrega(client, equipo_nombre="Equipo A", descripcion="Mat A")
    _, e2, _ = await _entrega(client, equipo_nombre="Equipo B", descripcion="Mat B")

    solo_b = (
        await client.get(f"/api/v1/reportes/entrega?equipo_id={e2['equipo_id']}")
    ).json()["actas"]
    assert [a["equipo_nombre"] for a in solo_b] == ["Equipo B"]

    hoy = date.today()
    en_rango = (
        await client.get(
            f"/api/v1/reportes/entrega?desde={hoy.isoformat()}&hasta={hoy.isoformat()}"
        )
    ).json()["actas"]
    assert len(en_rango) == 2
    futuro = (
        await client.get(
            f"/api/v1/reportes/entrega?desde={(hoy + timedelta(days=1)).isoformat()}"
        )
    ).json()["actas"]
    assert futuro == []
    pasado = (
        await client.get(
            f"/api/v1/reportes/entrega?hasta={(hoy - timedelta(days=1)).isoformat()}"
        )
    ).json()["actas"]
    assert pasado == []
    assert e1["equipo_id"] != e2["equipo_id"]


async def test_documento_consolidado_concatena_lineas_sin_agregar(
    client: AsyncClient,
) -> None:
    """Varias actas en un mismo XLSX: las líneas se concatenan sin sumar ni
    recalcular cantidades (cero aritmética en Python)."""
    await _entrega(client, equipo_nombre="Equipo A", descripcion="Mat A", cantidad=3)
    await _entrega(client, equipo_nombre="Equipo B", descripcion="Mat B", cantidad=4)
    ws = _xlsx(await client.get("/api/v1/reportes/entrega?formato=normal"))
    filas = {
        (ws.cell(row=r, column=5).value, ws.cell(row=r, column=1).value)  # E, A
        for r in (10, 11)
    }
    assert filas == {("Mat A", 3), ("Mat B", 4)}


async def test_REQ_P2_REP_001_cap_de_lineas_xlsx_422(
    client: AsyncClient, client_admin: AsyncClient, monkeypatch, auth_context,
) -> None:
    """B-1: el documento XLSX tiene un límite defensivo de líneas; al
    excederse responde 422 sin generar el workbook."""
    from app.services import reportes as reportes_svc

    # Un movimiento TEAMS con 3 líneas -> acta con 3 items.
    materiales = [
        await crear_material(client_admin, descripcion=f"Cap linea {i}")
        for i in range(3)
    ]
    for m in materiales:
        await carga_inicial(client_admin, material_id=m["id_lista"], cantidad=100)
    equipo = await crear_equipo(client_admin, nombre="Equipo Cap")
    auth_context.assign_unit("qa", equipo["equipo_id"])
    auth_context.grant("qa", Permission.TRANSFERENCIAS_OPERAR)
    resp = await client.post(
        "/api/v1/movimientos",
        json={
            "tipo_movimiento": "TEAMS",
            "origen_almacen_id": 1,
            "destino_equipo_id": equipo["equipo_id"],
            "detalle": [
                {"material_id": m["id_lista"], "cantidad": 10}
                for m in materiales
            ],
        },
    )
    assert resp.status_code == 201, resp.text
    await procesar(client, resp.json()["id"])

    monkeypatch.setattr(reportes_svc, "MAX_LINEAS_XLSX", 2)
    resp = await client.get("/api/v1/reportes/entrega?formato=normal")
    assert resp.status_code == 422, resp.text
    assert "límite de líneas" in resp.json()["error"]["message"]
    monkeypatch.undo()
    assert (await client.get("/api/v1/reportes/entrega?formato=normal")).status_code == 200


# ── Atribución de los eventos de acta (auditoría final) ─────────────────────


async def test_acta_entrega_atribuida_a_quien_confirma(
    client: AsyncClient, client_admin: AsyncClient, session, auth_context,
) -> None:
    """El evento ACTA_ENTREGA_GENERADA queda atribuido al actor que
    CONFIRMA (set_config('app.actor')), no al creador del borrador."""
    material = await crear_material(client_admin, descripcion="Atribucion entrega")
    equipo = await crear_equipo(client_admin, nombre="Equipo Atribucion")
    await carga_inicial(client_admin, material_id=material["id_lista"], cantidad=100)
    auth_context.assign_unit("qa", equipo["equipo_id"])
    auth_context.grant("qa", Permission.TRANSFERENCIAS_OPERAR)
    b = await borrador_teams(
        client,
        almacen_id=1,
        equipo_id=equipo["equipo_id"],
        material_id=material["id_lista"],
        cantidad=10,
    )
    await procesar(client_admin, b["id"])

    eventos = await _eventos_acta(session, "ACTA_ENTREGA_GENERADA")
    assert len(eventos) == 1
    evento = eventos[0]
    assert evento.usuario == "admin-qa"  # quien confirma, no 'qa'
    detalles = evento.detalles or {}
    assert detalles["movimiento_id"] == b["id"]
    assert isinstance(detalles["acta_id"], int)
    assert evento.equipo_destino_id == equipo["equipo_id"]


async def test_acta_consumo_atribuida_al_actor_del_cierre(
    client: AsyncClient, session
) -> None:
    """El evento ACTA_CONSUMO_GENERADA queda atribuido al actor que cierra
    el seguimiento, con la referencia del acta y del seguimiento."""
    material, equipo, _ = await _entrega(client)
    await _consumo(client, material, equipo, tomada=20, consumido=15)

    eventos = await _eventos_acta(session, "ACTA_CONSUMO_GENERADA")
    assert len(eventos) == 1
    evento = eventos[0]
    assert evento.usuario == "qa"
    detalles = evento.detalles or {}
    assert isinstance(detalles["acta_id"], int)
    assert isinstance(detalles["seguimiento_id"], int)
    assert detalles["equipo_id"] == equipo["equipo_id"]


async def test_descripcion_maliciosa_no_se_escribe_como_formula(
    client: AsyncClient,
) -> None:
    await _entrega(client, descripcion="=cmd|' /C calc'!A0")
    ws = _xlsx(await client.get("/api/v1/reportes/entrega?formato=normal"))
    assert ws["E10"].data_type == "s"  # E = DESCRIPCIÓN
    assert ws["E10"].value.startswith("'=")
