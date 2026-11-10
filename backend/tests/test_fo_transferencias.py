"""Transferencias TEAMS/DEVOL hacia y desde el Inventario FO unificado —
RF-1/RF-9 (cambio 2026-10-fo-unificado-valor-unitario).

La sección de ruteo única 'FO' enruta hacia `inventario_fibra` unificado
por `material_id` (RF-1; las secciones legacy fueron purgadas en 0028): validación de
stock, cancelaciones simétricas y aislamiento por scope/sección (SEC-002)
y por integrante de la unidad (V3). Los eventos TEAMS_TRANSFERENCIA /
DEVOL_DEVOLUCION / MOVIMIENTO_CANCELADO ya no registran `modulo_fo`.
"""

import pytest
from httpx import AsyncClient
from sqlalchemy import select, text

from app.models import AuditoriaEvento
from app.auth.permissions import Permission
from tests.helpers.authenticated import AuthenticatedClient
from tests.helpers.fabrica import (
    borrador_devol,
    borrador_teams,
    cancelar,
    crear_equipo,
    crear_material,
    fibra_carga_inicial,
    inventario_equipo,
    inventario_fo,
    procesar,
    seccion_fo,
)

# Ids de las secciones legacy purgadas (0028): solo para aseverar su ausencia.
ALMACEN_PAQUETE = 2
ALMACEN_EN_USO = 3


async def _setup_fo(
    client: AsyncClient,
    session,
    *,
    cantidad: int | float = 50,
    seccion_id: int | None = None,
    fo_read: bool = False,
) -> tuple[dict, dict, int]:
    """OA prepares stock; SZ transfers only on the explicitly assigned Unit."""
    if not isinstance(client, AuthenticatedClient):
        raise TypeError("S01 authenticated scenario required")
    async with AuthenticatedClient(client.context, "admin-qa") as admin:
        fo = await seccion_fo(admin)
        origen = seccion_id if seccion_id is not None else fo["almacen_id"]
        material = await crear_material(admin, descripcion="Cable FO QA")
        await fibra_carga_inicial(
            admin, material_id=material["id_lista"], cantidad=cantidad
        )
        equipo = await crear_equipo(admin, nombre="Equipo FO")
    if client.identity.role == "SZ":
        client.context.assign_unit(client.identity.login, equipo["equipo_id"])
        client.context.grant(client.identity.login, Permission.TRANSFERENCIAS_OPERAR)
        if fo_read:
            client.context.grant(client.identity.login, Permission.INV_FO_VER)
    return material, equipo, origen


@pytest.mark.critical
async def test_REQ_FO_001_002_teams_desde_fo_200_ajuste_y_auditoria(
    client: AsyncClient, session
) -> None:
    """RF-1: TEAMS desde "Inventario FO" (sección de ruteo única) descuenta
    `inventario_fibra` unificado, acredita la unidad y audita
    TEAMS_TRANSFERENCIA con stock_remanente_origen (sin modulo_fo)."""
    material, equipo, origen = await _setup_fo(client, session, fo_read=True)

    b = await borrador_teams(
        client,
        almacen_id=origen,
        equipo_id=equipo["equipo_id"],
        material_id=material["id_lista"],
        cantidad=30,
    )
    await procesar(client, b["id"])

    filas = await inventario_fo(client)
    assert filas[material["id_lista"]]["stock_actual"] == 20

    equipo_filas = await inventario_equipo(client, equipo["equipo_id"])
    assert equipo_filas[material["id_lista"]]["stock_actual"] == 30

    evento = (
        await session.execute(
            select(AuditoriaEvento).where(
                AuditoriaEvento.tipo_accion == "TEAMS_TRANSFERENCIA"
            )
        )
    ).scalars().one()
    detalles = evento.detalles or {}
    assert "modulo_fo" not in detalles
    assert detalles["stock_remanente_origen"] == 20
    assert evento.almacen_origen_id == origen
    assert evento.cantidad == 30


async def test_REQ_FO_002_teams_fo_stock_insuficiente_400(
    client: AsyncClient, session
) -> None:
    """RF-1/RF-6: comportamiento uniforme — stock insuficiente en el
    Inventario FO hace RAISE y mapea a 400 sin alterar inventarios."""
    material, equipo, origen = await _setup_fo(client, session, fo_read=True)

    b = await borrador_teams(
        client,
        almacen_id=origen,
        equipo_id=equipo["equipo_id"],
        material_id=material["id_lista"],
        cantidad=60,
    )
    resp = await client.post(
        "/api/v1/movimientos/procesar", json={"movimiento_id": b["id"]}
    )
    assert resp.status_code == 400
    assert "Stock insuficiente en Origen (Inventario FO)" in resp.json()["error"][
        "message"
    ]

    filas = await inventario_fo(client)
    assert filas[material["id_lista"]]["stock_actual"] == 50
    equipo_filas = await inventario_equipo(client, equipo["equipo_id"])
    assert material["id_lista"] not in equipo_filas


async def test_REQ_FO_002_devol_hacia_fo_200_ajuste(
    client: AsyncClient, session
) -> None:
    """RF-1: DEVOL desde la unidad hacia el Inventario FO incrementa
    `inventario_fibra` unificado y descuenta la unidad."""
    material, equipo, origen = await _setup_fo(client, session, fo_read=True)

    b1 = await borrador_teams(
        client,
        almacen_id=origen,
        equipo_id=equipo["equipo_id"],
        material_id=material["id_lista"],
        cantidad=30,
    )
    await procesar(client, b1["id"])

    b2 = await borrador_devol(
        client,
        equipo_id=equipo["equipo_id"],
        almacen_id=origen,
        material_id=material["id_lista"],
        cantidad=10,
    )
    await procesar(client, b2["id"])

    filas = await inventario_fo(client)
    assert filas[material["id_lista"]]["stock_actual"] == 30
    equipo_filas = await inventario_equipo(client, equipo["equipo_id"])
    assert equipo_filas[material["id_lista"]]["stock_actual"] == 20

    evento = (
        await session.execute(
            select(AuditoriaEvento).where(
                AuditoriaEvento.tipo_accion == "DEVOL_DEVOLUCION"
            )
        )
    ).scalars().one()
    assert "modulo_fo" not in (evento.detalles or {})
    assert evento.almacen_destino_id == origen


async def test_REQ_FO_002_cancelar_teams_fo_restituye_inventario_fibra(
    client_admin: AsyncClient, session
) -> None:
    """RF-1/RF-6: cancelar un TEAMS-FO restituye el Inventario FO unificado
    y descuenta la unidad (reversión simétrica auditada)."""
    client = client_admin  # R20: cancellation is OA-only.
    material, equipo, origen = await _setup_fo(client, session)

    b = await borrador_teams(
        client,
        almacen_id=origen,
        equipo_id=equipo["equipo_id"],
        material_id=material["id_lista"],
        cantidad=30,
    )
    await procesar(client, b["id"])
    await cancelar(client, b["id"], motivo="FO errónea")

    filas = await inventario_fo(client)
    assert filas[material["id_lista"]]["stock_actual"] == 50
    equipo_filas = await inventario_equipo(client, equipo["equipo_id"])
    assert material["id_lista"] not in equipo_filas

    evento = (
        await session.execute(
            select(AuditoriaEvento).where(
                AuditoriaEvento.tipo_accion == "MOVIMIENTO_CANCELADO"
            )
        )
    ).scalars().one()
    detalles = evento.detalles or {}
    assert "modulo_fo" not in detalles
    assert detalles["motivo_cancelacion"] == "FO errónea"


async def test_REQ_FO_002_cancelar_devol_fo_restituye_equipo(
    client_admin: AsyncClient, session
) -> None:
    """RF-1: cancelar una DEVOL-FO restituye la unidad y descuenta el
    Inventario FO destino (simetría exacta del procesamiento)."""
    client = client_admin
    material, equipo, origen = await _setup_fo(client, session)

    b1 = await borrador_teams(
        client,
        almacen_id=origen,
        equipo_id=equipo["equipo_id"],
        material_id=material["id_lista"],
        cantidad=30,
    )
    await procesar(client, b1["id"])
    b2 = await borrador_devol(
        client,
        equipo_id=equipo["equipo_id"],
        almacen_id=origen,
        material_id=material["id_lista"],
        cantidad=10,
    )
    await procesar(client, b2["id"])
    await cancelar(client, b2["id"], motivo="DEVOL FO errónea")

    filas = await inventario_fo(client)
    assert filas[material["id_lista"]]["stock_actual"] == 20
    equipo_filas = await inventario_equipo(client, equipo["equipo_id"])
    assert equipo_filas[material["id_lista"]]["stock_actual"] == 30


async def test_RF_4_secciones_transferibles_solo_general_y_fo(
    client: AsyncClient, auth_context,
) -> None:
    """RF-1/RF-4: las secciones transferibles emiten la sección única FO
    (transferible=true aunque is_active=false) y las GENERAL activas; las
    secciones legacy ya no existen (purga 0028), sin alterar el contrato de
    GET /secciones."""
    auth_context.grant("qa", Permission.INV_GENERAL_VER)
    fo = await seccion_fo(client)
    resp = await client.get("/api/v1/inventario/secciones/transferibles")
    assert resp.status_code == 200
    por_id = {s["almacen_id"]: s for s in resp.json()}
    assert fo["almacen_id"] in por_id
    tipos = {s["tipo"] for s in resp.json()}
    assert tipos == {"GENERAL", "FO"}
    # Los ids antiguos (2 y 3) ya no existen (purga 0028).
    assert ALMACEN_PAQUETE not in por_id
    assert ALMACEN_EN_USO not in por_id
    assert por_id[fo["almacen_id"]]["nombre"] == "Inventario FO"
    assert all(s["transferible"] is True for s in resp.json())

    resp = await client.get("/api/v1/inventario/secciones")
    assert [s["almacen_id"] for s in resp.json()] == [1]


async def test_REQ_FO_002_borrador_fo_seccion_inactiva_permitido(
    client: AsyncClient, session
) -> None:
    """RF-1: el borrador TEAMS contra la sección FO se acepta aunque la
    sección esté is_active=false (manejador de ruteo, no inventario)."""
    material, equipo, origen = await _setup_fo(client, session)

    b = await borrador_teams(
        client,
        almacen_id=origen,
        equipo_id=equipo["equipo_id"],
        material_id=material["id_lista"],
        cantidad=5,
    )
    assert b["estado"] == "BORRADOR"


async def test_REQ_FO_002_sin_scope_fo_403(
    client: AsyncClient, client_admin: AsyncClient, auth_context,
    session, tenant_access_spy,
) -> None:
    """E02 Option 2 / REQ-RBAC-004/006/009/011: assigned SZ without the
    transfer permission is denied without operational changes and with audit.

    The approved S01 missing-permission denial is PERMISSION_DENIED;
    retired section scopes do not authorize transfers.
    """
    fo = await seccion_fo(client_admin)
    material = await crear_material(client_admin, descripcion="FO sin scope")
    equipo = await crear_equipo(client_admin, nombre="Equipo sin scope")
    auth_context.assign_unit("qa", equipo["equipo_id"])

    identity = await client.get("/api/v1/auth/me")
    assert identity.status_code == 200, identity.text
    principal = identity.json()
    # /auth/me rotates CSRF; use the newly issued token for the original POST.
    client.headers["X-CSRF-Token"] = principal["csrf_token"]
    assert principal["account"]["id"] == auth_context.accounts["qa"].id
    assert principal["account"]["login"] == "qa"
    assert principal["role"] == "SZ"
    assert principal["organization"]["id"] == auth_context.organizations["a"]
    assert "transferencias.operar" not in principal["permissions"]
    async with session.begin():
        assignments = (await session.execute(
            text("SELECT equipo_id FROM equipos_integrantes WHERE account_id=:a"),
            {"a": auth_context.accounts["qa"].id},
        )).scalars().all()
    assert assignments == [equipo["equipo_id"]]

    async def snapshot_operational() -> dict[str, list[str]]:
        # Exact full-row snapshots, including the operational audit ledger.
        tables = (
            "secciones", "categorias", "ums", "catalogo_materiales",
            "equipos", "equipos_integrantes", "equipo_material_config",
            "referencia_materiales", "inventario_almacen", "inventario_fibra",
            "inventario_equipos", "movimientos_cabecera", "movimientos_detalle",
            "seguimientos", "seguimiento_items", "actas_reportes",
            "actividades_reportes", "operaciones_idempotencia", "auditoria_eventos",
            "actor_almacen_scopes", "administradores",
        )
        snapshot: dict[str, list[str]] = {}
        async with session.begin():
            for table in tables:
                snapshot[table] = list((await session.execute(text(
                    f"SELECT row_to_json(t)::text FROM {table} t "
                    "ORDER BY row_to_json(t)::text"
                ))).scalars().all())
        return snapshot

    before = await snapshot_operational()
    assert before["movimientos_cabecera"] == []
    assert before["movimientos_detalle"] == []
    assert auth_context.execute(
        "SELECT id FROM security_audit WHERE event='denial'"
    ) == []
    checkouts_before = tenant_access_spy.checkouts
    resp = await client.post(
        "/api/v1/movimientos",
        json={
            "tipo_movimiento": "TEAMS",
            "origen_almacen_id": fo["almacen_id"],
            "destino_equipo_id": equipo["equipo_id"],
            "detalle": [{"material_id": material["id_lista"], "cantidad": 5}],
        },
    )
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "PERMISSION_DENIED"
    assert set(resp.json()) == {"error"}
    assert resp.json()["error"] == {
        "code": "PERMISSION_DENIED",
        "message": "Permiso insuficiente",
        "actor": "qa",
        "required_scope": [],
    }
    assert tenant_access_spy.checkouts == checkouts_before
    after = await snapshot_operational()
    assert after == before
    assert after["movimientos_cabecera"] == []
    assert after["movimientos_detalle"] == []

    denials = auth_context.execute(
        "SELECT actor, result, organization_id::text, target, details, "
        "correlation_id, at FROM security_audit WHERE event='denial' ORDER BY id"
    )
    assert len(denials) == 1
    actor, result, organization_id, target, details, correlation_id, at = denials[0]
    assert (actor, result, organization_id, target) == (
        "qa", "denied", auth_context.organizations["a"], "/api/v1/movimientos",
    )
    assert details == {"code": "PERMISSION_DENIED", "method": "POST"}
    assert correlation_id == resp.headers["X-Trace-Id"]
    assert correlation_id
    assert at is not None


async def test_REQ_FO_002_no_integrante_destino_403(
    client: AsyncClient, client_admin: AsyncClient, auth_context,
) -> None:
    """RF-1 + V3: un actor con scope FO pero SIN membresía en la unidad
    destino recibe 403 al crear el borrador TEAMS."""
    fo = await seccion_fo(client_admin)
    auth_context.grant("qa", Permission.TRANSFERENCIAS_OPERAR)
    material = await crear_material(client_admin, descripcion="FO ajeno")
    equipo = await crear_equipo(
        client_admin, nombre="Equipo ajeno", integrantes=["otro"]
    )
    resp = await client.post(
        "/api/v1/movimientos",
        json={
            "tipo_movimiento": "TEAMS",
            "origen_almacen_id": fo["almacen_id"],
            "destino_equipo_id": equipo["equipo_id"],
            "detalle": [{"material_id": material["id_lista"], "cantidad": 5}],
        },
    )
    assert resp.status_code == 403


async def test_REQ_FO_002_cancelacion_revertir_sin_stock_equipo_400(
    client_admin: AsyncClient, session
) -> None:
    """RF-1: reversión no-negativa — si la unidad ya no dispone del stock a
    revertir, fn_cancelar_movimiento hace RAISE y mapea a 400 dejando el
    movimiento CONFIRMADO."""
    client = client_admin
    material, equipo, origen = await _setup_fo(client, session)

    b1 = await borrador_teams(
        client,
        almacen_id=origen,
        equipo_id=equipo["equipo_id"],
        material_id=material["id_lista"],
        cantidad=10,
    )
    await procesar(client, b1["id"])
    b2 = await borrador_devol(
        client,
        equipo_id=equipo["equipo_id"],
        almacen_id=origen,
        material_id=material["id_lista"],
        cantidad=10,
    )
    await procesar(client, b2["id"])

    resp = await client.post(
        f"/api/v1/movimientos/{b1['id']}/cancelar",
        json={"motivo": "Revertir sin stock"},
    )
    assert resp.status_code == 400
    assert "Stock insuficiente en la Unidad destino" in resp.json()["error"][
        "message"
    ]

    detalle = await client.get(f"/api/v1/movimientos/{b1['id']}")
    assert detalle.json()["estado"] == "CONFIRMADO"


@pytest.mark.critical
async def test_REQ_TRF_INV_003_devol_post_eliminacion_recrea_fila_upsert(
    client_admin: AsyncClient, session
) -> None:
    """REQ-TRF-INV-003: tras eliminar la fila FO (DELETE con motivo), una
    devolución DEVOL posterior hacia la raíz FO recrea la fila vía el UPSERT
    de fn_procesar_movimiento — traza auditable ELIMINACION_FO →
    DEVOL_DEVOLUCION sin corrupción de stock."""
    client = client_admin  # R12: FO deletion is OA-only.
    material, equipo, origen = await _setup_fo(client, session)

    b1 = await borrador_teams(
        client,
        almacen_id=origen,
        equipo_id=equipo["equipo_id"],
        material_id=material["id_lista"],
        cantidad=30,
    )
    await procesar(client, b1["id"])

    # Eliminación FÍSICA de la fila del Inventario FO (REQ-DEL-001):
    # el stock eliminado (20) queda registrado en el ledger.
    resp = await client.delete(
        f"/api/v1/fibra/materiales/{material['id_lista']}",
        params={"motivo": "Depuración previa a devolución"},
    )
    assert resp.status_code == 204
    filas = await inventario_fo(client)
    assert material["id_lista"] not in filas

    # DEVOL desde la unidad hacia el Inventario FO: el UPSERT
    # INSERT ... ON CONFLICT (material_id) DO UPDATE recrea la fila.
    b2 = await borrador_devol(
        client,
        equipo_id=equipo["equipo_id"],
        almacen_id=origen,
        material_id=material["id_lista"],
        cantidad=10,
    )
    await procesar(client, b2["id"])

    filas = await inventario_fo(client)
    assert filas[material["id_lista"]]["stock_actual"] == 10
    equipo_filas = await inventario_equipo(client, equipo["equipo_id"])
    assert equipo_filas[material["id_lista"]]["stock_actual"] == 20

    # Traza auditable ELIMINACION_FO → DEVOL_DEVOLUCION, en ese orden exacto.
    eventos = (
        await session.execute(
            select(AuditoriaEvento)
            .where(
                AuditoriaEvento.material_id == material["id_lista"],
                AuditoriaEvento.tipo_accion.in_(
                    ["ELIMINACION_FO", "DEVOL_DEVOLUCION"]
                ),
            )
            .order_by(AuditoriaEvento.id.asc())
        )
    ).scalars().all()
    assert [e.tipo_accion for e in eventos] == [
        "ELIMINACION_FO",
        "DEVOL_DEVOLUCION",
    ]

    eliminacion = eventos[0]
    assert "modulo" not in (eliminacion.detalles or {})
    assert (eliminacion.detalles or {})["stock_eliminado"] == 20

    devolucion = eventos[1]
    assert "modulo_fo" not in (devolucion.detalles or {})
    assert devolucion.cantidad == 10
