"""Flujo SEGUIMIENTO de campo (0014) — REQ-DEPLOY-001..006.

Cubre el ciclo ABIERTA -> CERRADA delegado íntegramente a las stored
functions fn_crear_seguimiento / fn_cerrar_seguimiento: apertura con ítems y
cantidades tomadas, registro de observaciones, cierre con consumidos, ajuste
atómico del stock del equipo, auditoría inmutable (SEGUIMIENTO_CREADO /
SEGUIMIENTO_CERRADO), rollback total ante stock insuficiente, máquina de
estados 404/409, aislamiento por integrante de equipo y serialización de
cierres concurrentes por bloqueos FOR UPDATE.
"""

import asyncio
from datetime import date

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import select, text

from app.models import AuditoriaEvento, InventarioEquipo
from app.auth.permissions import Permission
from tests.helpers.authenticated import AuthenticatedClient
from tests.helpers.fabrica import (
    borrador_teams,
    carga_inicial,
    crear_equipo,
    crear_material,
    inventario_equipo,
    procesar,
)


async def _setup_equipo_stock(
    client: AsyncClient,
    *,
    cantidad: int = 50,
    stock_minimo: int | None = None,
) -> tuple[dict, dict]:
    """OA prepares real stock; SZ receives only consumo.operar on this Unit.

    The tested requests remain the genuine qa SZ session, preserving its
    author/audit assertions. No General/FO write or catalog grant is given.
    """
    if not isinstance(client, AuthenticatedClient):
        raise TypeError("This scenario requires the S01 authenticated fixture")
    async with AuthenticatedClient(client.context, "admin-qa") as admin:
        material = await crear_material(
            admin, descripcion="Material Seguimiento", stock_minimo=stock_minimo,
        )
        equipo = await crear_equipo(admin, nombre="Equipo Seguimiento")
        await carga_inicial(admin, material_id=material["id_lista"], cantidad=100)
        b = await borrador_teams(
            admin, almacen_id=1, equipo_id=equipo["equipo_id"],
            material_id=material["id_lista"], cantidad=cantidad,
        )
        await procesar(admin, b["id"])
    client.context.grant(client.identity.login, Permission.CONSUMO_OPERAR)
    client.context.assign_unit(client.identity.login, equipo["equipo_id"])
    return material, equipo


async def _crear_seguimiento(
    client: AsyncClient,
    equipo_id: int,
    items: list[dict],
    observaciones: str | None = None,
    expect: int = 201,
) -> Response:
    payload: dict = {"items": items}
    if observaciones is not None:
        payload["observaciones"] = observaciones
    resp = await client.post(
        f"/api/v1/equipos/{equipo_id}/seguimientos", json=payload
    )
    assert resp.status_code == expect, resp.text
    return resp


async def _cerrar_seguimiento(
    client: AsyncClient,
    equipo_id: int,
    seguimiento_id: int,
    consumidos: list[dict] | None = None,
    expect: int = 200,
) -> Response:
    resp = await client.post(
        f"/api/v1/equipos/{equipo_id}/seguimientos/{seguimiento_id}/cerrar",
        json={"consumidos": consumidos or []},
    )
    assert resp.status_code == expect, resp.text
    return resp


@pytest.mark.critical
async def test_REQ_DEPLOY_001_002_crear_seguimiento_201_estado_abierta_con_items(
    client: AsyncClient,
) -> None:
    """REQ-DEPLOY-001/002: la apertura devuelve 201 con estado ABIERTA,
    fecha del día, usuario del actor y las líneas con su cantidad_tomada
    registrada (consumida aún NULL)."""
    material, equipo = await _setup_equipo_stock(client)

    resp = await _crear_seguimiento(
        client,
        equipo["equipo_id"],
        [{"material_id": material["id_lista"], "cantidad_tomada": 20}],
    )
    body = resp.json()
    assert body["estado"] == "ABIERTA"
    assert body["fecha"] == date.today().isoformat()
    assert body["usuario"] == "qa"
    assert body["closed_at"] is None
    assert len(body["items"]) == 1
    item = body["items"][0]
    assert item["material_id"] == material["id_lista"]
    assert item["cantidad_tomada"] == 20
    assert item["cantidad_consumida"] is None


@pytest.mark.critical
async def test_REQ_DEPLOY_003_observaciones_registradas_y_devueltas(
    client: AsyncClient, session
) -> None:
    """REQ-DEPLOY-003: las observaciones operativas del seguimiento se
    registran en la cabecera, se devuelven en el payload y quedan
    inmutables en el evento SEGUIMIENTO_CREADO."""
    material, equipo = await _setup_equipo_stock(client)

    resp = await _crear_seguimiento(
        client,
        equipo["equipo_id"],
        [{"material_id": material["id_lista"], "cantidad_tomada": 5}],
        observaciones="Corte en Av. Central — 3 cuadrillas",
    )
    body = resp.json()
    assert body["observaciones"] == "Corte en Av. Central — 3 cuadrillas"

    evento = (
        await session.execute(
            select(AuditoriaEvento).where(
                AuditoriaEvento.tipo_accion == "SEGUIMIENTO_CREADO"
            )
        )
    ).scalars().one()
    detalles = evento.detalles or {}
    assert detalles["seguimiento_id"] == body["id"]
    assert detalles["observaciones"] == "Corte en Av. Central — 3 cuadrillas"
    assert detalles["cantidad_items"] == 1
    assert evento.usuario == "qa"


async def test_REQ_DEPLOY_001_segundo_seguimiento_abierto_mismo_equipo_409(
    client: AsyncClient,
) -> None:
    """REQ-DEPLOY-001: UN SOLO seguimiento abierto por equipo — la segunda
    apertura es rechazada con 409 por fn_crear_seguimiento (índice único
    parcial como red de seguridad)."""
    material, equipo = await _setup_equipo_stock(client)
    await _crear_seguimiento(
        client,
        equipo["equipo_id"],
        [{"material_id": material["id_lista"], "cantidad_tomada": 5}],
    )

    resp = await _crear_seguimiento(
        client,
        equipo["equipo_id"],
        [{"material_id": material["id_lista"], "cantidad_tomada": 3}],
        expect=409,
    )
    assert "ya posee un seguimiento abierto" in resp.json()["error"]["message"]


@pytest.mark.critical
async def test_REQ_DEPLOY_004_005_cierre_con_consumidos_200_estado_cerrada(
    client: AsyncClient,
) -> None:
    """REQ-DEPLOY-004/005: el cierre con consumidos devuelve 200, transiciona
    a CERRADA con closed_at y registra cantidad_consumida en cada línea del
    ledger."""
    material, equipo = await _setup_equipo_stock(client)
    creado = await _crear_seguimiento(
        client,
        equipo["equipo_id"],
        [{"material_id": material["id_lista"], "cantidad_tomada": 20}],
    )
    seguimiento_id = creado.json()["id"]

    resp = await _cerrar_seguimiento(
        client,
        equipo["equipo_id"],
        seguimiento_id,
        [{"material_id": material["id_lista"], "cantidad_consumida": 15}],
    )
    body = resp.json()
    assert body["estado"] == "CERRADA"
    assert body["closed_at"] is not None
    item = next(
        i for i in body["items"] if i["material_id"] == material["id_lista"]
    )
    assert item["cantidad_consumida"] == 15


@pytest.mark.critical
async def test_REQ_DEPLOY_005_stock_equipo_ajustado_y_auditoria_por_linea(
    client: AsyncClient, session
) -> None:
    """REQ-DEPLOY-005: el cierre descuenta el consumido del inventario del
    equipo (50 - 15 = 35) y audita SEGUIMIENTO_CERRADO por línea con
    tomada/consumida/stock_remanente y el actor del header."""
    material, equipo = await _setup_equipo_stock(client, cantidad=50)
    creado = await _crear_seguimiento(
        client,
        equipo["equipo_id"],
        [{"material_id": material["id_lista"], "cantidad_tomada": 20}],
    )
    await _cerrar_seguimiento(
        client,
        equipo["equipo_id"],
        creado.json()["id"],
        [{"material_id": material["id_lista"], "cantidad_consumida": 15}],
    )

    filas = await inventario_equipo(client, equipo["equipo_id"])
    assert filas[material["id_lista"]]["stock_actual"] == 35

    evento = (
        await session.execute(
            select(AuditoriaEvento).where(
                AuditoriaEvento.tipo_accion == "SEGUIMIENTO_CERRADO"
            )
        )
    ).scalars().one()
    assert evento.usuario == "qa"
    assert evento.material_id == material["id_lista"]
    assert evento.cantidad == 15
    detalles = evento.detalles or {}
    assert detalles["seguimiento_id"] == creado.json()["id"]
    assert detalles["cantidad_tomada"] == 20
    assert "cantidad_sobrante" not in detalles
    assert detalles["cantidad_consumida"] == 15
    assert detalles["stock_remanente_equipo"] == 35


async def test_REQ_DEPLOY_006_seguimiento_creado_auditado(
    client: AsyncClient, session
) -> None:
    """REQ-DEPLOY-006: la apertura emite el evento inmutable
    SEGUIMIENTO_CREADO capturando actor, equipo, materiales y cantidades."""
    material, equipo = await _setup_equipo_stock(client)
    creado = await _crear_seguimiento(
        client,
        equipo["equipo_id"],
        [{"material_id": material["id_lista"], "cantidad_tomada": 8}],
    )

    evento = (
        await session.execute(
            select(AuditoriaEvento).where(
                AuditoriaEvento.tipo_accion == "SEGUIMIENTO_CREADO"
            )
        )
    ).scalars().one()
    assert evento.usuario == "qa"
    assert evento.resultado == "EXITO"
    assert evento.equipo_destino_id == equipo["equipo_id"]
    detalles = evento.detalles or {}
    assert detalles["seguimiento_id"] == creado.json()["id"]
    assert detalles["cantidad_items"] == 1


async def test_REQ_DEPLOY_005_doble_cierre_409_sin_doble_ajuste(
    client: AsyncClient,
) -> None:
    """REQ-DEPLOY-005 (máquina de estados): el segundo cierre es 409 y el
    stock NO se descuenta dos veces."""
    material, equipo = await _setup_equipo_stock(client, cantidad=50)
    creado = await _crear_seguimiento(
        client,
        equipo["equipo_id"],
        [{"material_id": material["id_lista"], "cantidad_tomada": 20}],
    )
    await _cerrar_seguimiento(
        client,
        equipo["equipo_id"],
        creado.json()["id"],
        [{"material_id": material["id_lista"], "cantidad_consumida": 15}],
    )

    resp = await _cerrar_seguimiento(
        client,
        equipo["equipo_id"],
        creado.json()["id"],
        [{"material_id": material["id_lista"], "cantidad_consumida": 0}],
        expect=409,
    )
    assert "no se encuentra en estado ABIERTA" in resp.json()["error"]["message"]

    filas = await inventario_equipo(client, equipo["equipo_id"])
    assert filas[material["id_lista"]]["stock_actual"] == 35


async def test_REQ_DEPLOY_004_cierre_seguimiento_inexistente_404(
    client: AsyncClient,
) -> None:
    """REQ-DEPLOY-004: cerrar un seguimiento inexistente clasifica 404 antes
    de tocar la stored function."""
    _, equipo = await _setup_equipo_stock(client)
    resp = await _cerrar_seguimiento(
        client,
        equipo["equipo_id"],
        9999,
        [{"material_id": 1, "cantidad_consumida": 1}],
        expect=404,
    )
    assert resp.json()["error"]["code"] == "BUSINESS_RULE_VIOLATION"


async def test_REQ_DEPLOY_004_consumido_mayor_tomada_400(
    client: AsyncClient,
) -> None:
    """REQ-DEPLOY-004: consumido > cantidad tomada es rechazado por
    fn_cerrar_seguimiento con 400 (validación autoritativa en PostgreSQL)."""
    material, equipo = await _setup_equipo_stock(client)
    creado = await _crear_seguimiento(
        client,
        equipo["equipo_id"],
        [{"material_id": material["id_lista"], "cantidad_tomada": 20}],
    )
    resp = await _cerrar_seguimiento(
        client,
        equipo["equipo_id"],
        creado.json()["id"],
        [{"material_id": material["id_lista"], "cantidad_consumida": 21}],
        expect=400,
    )
    assert "Consumo inválido" in resp.json()["error"]["message"]


async def test_REQ_DEPLOY_004_consumido_negativo_422(client: AsyncClient) -> None:
    """REQ-DEPLOY-004: consumido negativo viola el esquema (ge=0) → 422."""
    material, equipo = await _setup_equipo_stock(client)
    creado = await _crear_seguimiento(
        client,
        equipo["equipo_id"],
        [{"material_id": material["id_lista"], "cantidad_tomada": 20}],
    )
    resp = await _cerrar_seguimiento(
        client,
        equipo["equipo_id"],
        creado.json()["id"],
        [{"material_id": material["id_lista"], "cantidad_consumida": -1}],
        expect=422,
    )


async def test_REQ_DEPLOY_004_consumido_material_ajeno_400(
    client: AsyncClient, client_admin: AsyncClient,
) -> None:
    """REQ-DEPLOY-004: un consumo de un material que no pertenece al
    seguimiento es rechazado con 400."""
    material, equipo = await _setup_equipo_stock(client)
    ajeno = await crear_material(client_admin, descripcion="Material ajeno")
    creado = await _crear_seguimiento(
        client,
        equipo["equipo_id"],
        [{"material_id": material["id_lista"], "cantidad_tomada": 20}],
    )
    resp = await _cerrar_seguimiento(
        client,
        equipo["equipo_id"],
        creado.json()["id"],
        [{"material_id": ajeno["id_lista"], "cantidad_consumida": 1}],
        expect=400,
    )
    assert "no pertenece a este seguimiento" in resp.json()["error"]["message"]


async def test_REQ_DEPLOY_004_consumido_duplicado_422(
    client: AsyncClient,
) -> None:
    """REQ-DEPLOY-004: líneas de consumo duplicadas violan el validator del
    esquema → 422."""
    material, equipo = await _setup_equipo_stock(client)
    creado = await _crear_seguimiento(
        client,
        equipo["equipo_id"],
        [{"material_id": material["id_lista"], "cantidad_tomada": 20}],
    )
    resp = await client.post(
        f"/api/v1/equipos/{equipo['equipo_id']}/seguimientos/"
        f"{creado.json()['id']}/cerrar",
        json={
            "consumidos": [
                {"material_id": material["id_lista"], "cantidad_consumida": 2},
                {"material_id": material["id_lista"], "cantidad_consumida": 3},
            ]
        },
    )
    assert resp.status_code == 422


async def test_REQ_DEPLOY_002_items_duplicados_422(client: AsyncClient) -> None:
    """REQ-DEPLOY-002: duplicar un material en la lista de seguimiento viola
    el validator del esquema → 422."""
    material, equipo = await _setup_equipo_stock(client)
    resp = await _crear_seguimiento(
        client,
        equipo["equipo_id"],
        [
            {"material_id": material["id_lista"], "cantidad_tomada": 5},
            {"material_id": material["id_lista"], "cantidad_tomada": 7},
        ],
        expect=422,
    )


async def test_REQ_DEPLOY_005_cierre_stock_insuficiente_400_rollback_total(
    client: AsyncClient,
) -> None:
    """REQ-DEPLOY-005 + Constitución 4.1: si el consumido supera el stock
    del equipo, fn_cerrar_seguimiento hace RAISE y la transacción completa
    revierte — estado sigue ABIERTA, stock intacto y consumidos en NULL."""
    material, equipo = await _setup_equipo_stock(client, cantidad=30)
    creado = await _crear_seguimiento(
        client,
        equipo["equipo_id"],
        [{"material_id": material["id_lista"], "cantidad_tomada": 50}],
    )
    seguimiento_id = creado.json()["id"]

    resp = await _cerrar_seguimiento(
        client,
        equipo["equipo_id"],
        seguimiento_id,
        [{"material_id": material["id_lista"], "cantidad_consumida": 50}],
        expect=400,
    )
    assert "Stock insuficiente en la Unidad" in resp.json()["error"]["message"]

    detalle = await client.get(
        f"/api/v1/equipos/{equipo['equipo_id']}/seguimientos/{seguimiento_id}"
    )
    assert detalle.status_code == 200
    body = detalle.json()
    assert body["estado"] == "ABIERTA"
    assert body["closed_at"] is None
    item = next(
        i for i in body["items"] if i["material_id"] == material["id_lista"]
    )
    assert item["cantidad_consumida"] is None

    filas = await inventario_equipo(client, equipo["equipo_id"])
    assert filas[material["id_lista"]]["stock_actual"] == 30


async def test_REQ_DEPLOY_004_cierre_multilinea_consumos_por_material(
    client: AsyncClient, client_admin: AsyncClient,
) -> None:
    """REQ-DEPLOY-004: cada línea del cierre registra su propio consumo
    (la omisión de una línea se rechaza: ver REQ-CONSUMO-004)."""
    material, equipo = await _setup_equipo_stock(client)
    extra = await crear_material(client_admin, descripcion="Material extra")
    await carga_inicial(
        client_admin, material_id=extra["id_lista"], cantidad=100
    )
    b = await borrador_teams(
        client_admin,
        almacen_id=1,
        equipo_id=equipo["equipo_id"],
        material_id=extra["id_lista"],
        cantidad=40,
    )
    await procesar(client_admin, b["id"])

    creado = await _crear_seguimiento(
        client,
        equipo["equipo_id"],
        [
            {"material_id": material["id_lista"], "cantidad_tomada": 10},
            {"material_id": extra["id_lista"], "cantidad_tomada": 10},
        ],
    )
    resp = await _cerrar_seguimiento(
        client,
        equipo["equipo_id"],
        creado.json()["id"],
        [
            {"material_id": material["id_lista"], "cantidad_consumida": 7},
            {"material_id": extra["id_lista"], "cantidad_consumida": 10},
        ],
    )
    items = {i["material_id"]: i for i in resp.json()["items"]}
    assert items[material["id_lista"]]["cantidad_consumida"] == 7
    assert items[extra["id_lista"]]["cantidad_consumida"] == 10


async def test_REQ_DEPLOY_001_aislamiento_no_integrante_403(
    client: AsyncClient, client_factory, session, auth_context,
) -> None:
    """REQ-DEPLOY-001 + SEC-003: un actor con scope pero SIN membresía en el
    equipo recibe 403 en crear, listar y cerrar seguimientos."""
    material, equipo = await _setup_equipo_stock(client)
    creado = await _crear_seguimiento(
        client,
        equipo["equipo_id"],
        [{"material_id": material["id_lista"], "cantidad_tomada": 5}],
    )
    # Grant the route action, but no Unit: rejection must exercise resource scope.
    auth_context.grant("extrano", Permission.CONSUMO_OPERAR)

    ext = client_factory("extrano")
    try:
        resp = await ext.post(
            f"/api/v1/equipos/{equipo['equipo_id']}/seguimientos",
            json={
                "items": [
                    {"material_id": material["id_lista"], "cantidad_tomada": 3}
                ]
            },
        )
        assert resp.status_code == 403

        resp = await ext.get(f"/api/v1/equipos/{equipo['equipo_id']}/seguimientos")
        assert resp.status_code == 403

        resp = await ext.post(
            f"/api/v1/equipos/{equipo['equipo_id']}/seguimientos/"
            f"{creado.json()['id']}/cerrar",
            json={
                "consumidos": [
                    {"material_id": material["id_lista"], "cantidad_consumida": 1}
                ]
            },
        )
        assert resp.status_code == 403
    finally:
        await ext.aclose()


async def test_REQ_DEPLOY_001_admin_pase_transversal(
    client: AsyncClient, client_admin: AsyncClient
) -> None:
    """REQ-DEPLOY-001: el administrador opera seguimientos de cualquier
    equipo sin ser integrante (pase transversal, Constitution 3.1)."""
    material, equipo = await _setup_equipo_stock(client)

    resp = await _crear_seguimiento(
        client_admin,
        equipo["equipo_id"],
        [{"material_id": material["id_lista"], "cantidad_tomada": 10}],
    )
    assert resp.status_code == 201
    seguimiento_id = resp.json()["id"]

    resp = await client_admin.get(
        f"/api/v1/equipos/{equipo['equipo_id']}/seguimientos"
    )
    assert resp.status_code == 200
    assert resp.json()["seguimientos"][0]["id"] == seguimiento_id

    resp = await _cerrar_seguimiento(
        client_admin,
        equipo["equipo_id"],
        seguimiento_id,
        [{"material_id": material["id_lista"], "cantidad_consumida": 8}],
    )
    assert resp.json()["estado"] == "CERRADA"


@pytest.mark.critical
async def test_REQ_DEPLOY_005_concurrencia_dos_cierres_serializados(
    client: AsyncClient, client_factory, session
) -> None:
    """REQ-DEPLOY-005 + Constitución 2.3: dos cierres simultáneos del mismo
    seguimiento — el bloqueo FOR UPDATE sobre la cabecera otorga el cierre a
    UN solo request (200) y rechaza limpio al otro (409) con un ÚNICO ajuste
    de stock y una sola línea de auditoría SEGUIMIENTO_CERRADO."""
    material, equipo = await _setup_equipo_stock(client, cantidad=50)
    creado = await _crear_seguimiento(
        client,
        equipo["equipo_id"],
        [{"material_id": material["id_lista"], "cantidad_tomada": 20}],
    )
    seguimiento_id = creado.json()["id"]

    c1 = client_factory()
    c2 = client_factory()

    async def disparar(c: AsyncClient) -> int:
        resp = await c.post(
            f"/api/v1/equipos/{equipo['equipo_id']}/seguimientos/"
            f"{seguimiento_id}/cerrar",
            json={
                "consumidos": [
                    {
                        "material_id": material["id_lista"],
                        "cantidad_consumida": 15,
                    }
                ]
            },
        )
        return resp.status_code

    try:
        resultados = await asyncio.gather(disparar(c1), disparar(c2))
    finally:
        await c1.aclose()
        await c2.aclose()

    assert sorted(resultados) == [200, 409]

    filas = await inventario_equipo(client, equipo["equipo_id"])
    assert filas[material["id_lista"]]["stock_actual"] == 35

    eventos = (
        await session.execute(
            select(AuditoriaEvento).where(
                AuditoriaEvento.tipo_accion == "SEGUIMIENTO_CERRADO"
            )
        )
    ).scalars().all()
    assert len(eventos) == 1


async def test_REQ_DEPLOY_001_listado_ordenado_y_detalle_equipo_equivocado_404(
    client: AsyncClient, client_admin: AsyncClient, auth_context,
) -> None:
    """REQ-DEPLOY-001: el listado devuelve el historial más reciente primero
    y el detalle consultado bajo un equipo ajeno clasifica 404."""
    material, equipo = await _setup_equipo_stock(client)
    otro_equipo = await crear_equipo(client_admin, nombre="Equipo Vecino")
    auth_context.assign_unit("qa", otro_equipo["equipo_id"])
    creado = await _crear_seguimiento(
        client,
        equipo["equipo_id"],
        [{"material_id": material["id_lista"], "cantidad_tomada": 5}],
    )

    resp = await client.get(
        f"/api/v1/equipos/{equipo['equipo_id']}/seguimientos"
    )
    assert resp.status_code == 200
    ids = [d["id"] for d in resp.json()["seguimientos"]]
    assert ids == [creado.json()["id"]]

    resp = await client.get(
        f"/api/v1/equipos/{otro_equipo['equipo_id']}/seguimientos/"
        f"{creado.json()['id']}"
    )
    assert resp.status_code == 404


async def test_REQ_DEPLOY_005_fila_stock_cero_conservada_y_oculta_en_lectura(
    client: AsyncClient, session
) -> None:
    """REQ-DEPLOY-005: el consumo total (consumido = stock) NO elimina la fila
    física de inventario_equipos (queda en stock 0), pero GET inventario la
    oculta (filtro stock_actual > 0, cero fantasmas)."""
    material, equipo = await _setup_equipo_stock(client, cantidad=50)
    creado = await _crear_seguimiento(
        client,
        equipo["equipo_id"],
        [{"material_id": material["id_lista"], "cantidad_tomada": 50}],
    )
    await _cerrar_seguimiento(
        client,
        equipo["equipo_id"],
        creado.json()["id"],
        [{"material_id": material["id_lista"], "cantidad_consumida": 50}],
        expect=200,
    )

    fila = (
        await session.execute(
            select(InventarioEquipo).where(
                InventarioEquipo.equipo_id == equipo["equipo_id"],
                InventarioEquipo.material_id == material["id_lista"],
            )
        )
    ).scalar_one()
    assert fila.stock_actual == 0

    filas = await inventario_equipo(client, equipo["equipo_id"])
    assert material["id_lista"] not in filas
