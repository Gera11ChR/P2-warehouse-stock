"""Devoluciones DEVOL — éxito, bloqueo por falta de stock y multi-detalle."""

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.models import AuditoriaEvento
from app.auth.permissions import Permission
from tests.helpers.authenticated import AuthenticatedClient
from tests.helpers.fabrica import (
    borrador_devol,
    borrador_teams,
    carga_inicial,
    crear_equipo,
    crear_material,
    inventario_equipo,
    procesar,
    stock_seccion,
)


async def _equipo_con_stock(
    client: AsyncClient, *, cantidad: int, general_read: bool = False,
) -> tuple[dict, dict]:
    if not isinstance(client, AuthenticatedClient):
        raise TypeError("S01 authenticated scenario required")
    async with AuthenticatedClient(client.context, "admin-qa") as admin:
        material = await crear_material(admin, descripcion="Material DEVOL")
        equipo = await crear_equipo(admin, nombre="Equipo DEVOL")
        await carga_inicial(admin, material_id=material["id_lista"], cantidad=cantidad)
        borrador = await borrador_teams(
            admin, almacen_id=1, equipo_id=equipo["equipo_id"],
            material_id=material["id_lista"], cantidad=cantidad,
        )
        await procesar(admin, borrador["id"])
    client.context.assign_unit(client.identity.login, equipo["equipo_id"])
    client.context.grant(client.identity.login, Permission.TRANSFERENCIAS_OPERAR)
    if general_read:
        client.context.grant(client.identity.login, Permission.INV_GENERAL_VER)
    return material, equipo


@pytest.mark.critical
async def test_devol_exitoso(client: AsyncClient) -> None:
    material, equipo = await _equipo_con_stock(client, cantidad=25, general_read=True)

    borrador = await borrador_devol(
        client,
        equipo_id=equipo["equipo_id"],
        almacen_id=1,
        material_id=material["id_lista"],
        cantidad=25,
    )
    resultado = await procesar(client, borrador["id"])
    assert resultado["estado"] == "CONFIRMADO"

    assert await stock_seccion(client, 1) == {material["id_lista"]: 25}
    # REQ-DOMAIN-002: tras DEVOL total la fila del equipo desaparece
    # (cero fantasmas; no se renderizan filas de stock 0).
    filas = await inventario_equipo(client, equipo["equipo_id"])
    assert material["id_lista"] not in filas


@pytest.mark.critical
async def test_devol_bloqueado_por_falta_stock_400(
    client: AsyncClient,
) -> None:
    material, equipo = await _equipo_con_stock(client, cantidad=10, general_read=True)

    borrador = await borrador_devol(
        client,
        equipo_id=equipo["equipo_id"],
        almacen_id=1,
        material_id=material["id_lista"],
        cantidad=40,
    )
    resp = await client.post(
        "/api/v1/movimientos/procesar",
        json={"movimiento_id": borrador["id"]},
    )
    assert resp.status_code == 400
    assert "stock suficiente" in resp.json()["error"]["message"]

    filas = await inventario_equipo(client, equipo["equipo_id"])
    assert filas[material["id_lista"]]["stock_actual"] == 10
    assert await stock_seccion(client, 1) == {material["id_lista"]: 0}


async def test_devol_destino_inexistente_rechazado(
    client: AsyncClient,
) -> None:
    material, equipo = await _equipo_con_stock(client, cantidad=10)
    resp = await client.post(
        "/api/v1/movimientos",
        json={
            "tipo_movimiento": "DEVOL",
            "origen_equipo_id": equipo["equipo_id"],
            "destino_almacen_id": 9999,
            "detalle": [{"material_id": material["id_lista"], "cantidad": 1}],
        },
    )
    assert resp.status_code == 422


async def test_devol_multi_detalle(client: AsyncClient, client_admin: AsyncClient, auth_context) -> None:
    m1 = await crear_material(client_admin, descripcion="M1")
    m2 = await crear_material(client_admin, descripcion="M2")
    equipo = await crear_equipo(client_admin, nombre="Equipo Multi")
    await carga_inicial(client_admin, material_id=m1["id_lista"], cantidad=50)
    await carga_inicial(client_admin, material_id=m2["id_lista"], cantidad=30)

    for m, cant in ((m1, 50), (m2, 30)):
        b = await borrador_teams(
            client_admin,
            almacen_id=1,
            equipo_id=equipo["equipo_id"],
            material_id=m["id_lista"],
            cantidad=cant,
        )
        await procesar(client_admin, b["id"])

    auth_context.assign_unit("qa", equipo["equipo_id"])
    auth_context.grant("qa", Permission.TRANSFERENCIAS_OPERAR, Permission.INV_GENERAL_VER)

    resp = await client.post(
        "/api/v1/movimientos",
        json={
            "tipo_movimiento": "DEVOL",
            "origen_equipo_id": equipo["equipo_id"],
            "destino_almacen_id": 1,
            "detalle": [
                {"material_id": m1["id_lista"], "cantidad": 20},
                {"material_id": m2["id_lista"], "cantidad": 15},
            ],
        },
    )
    assert resp.status_code == 201
    await procesar(client, resp.json()["id"])

    stock = await stock_seccion(client, 1)
    assert stock[m1["id_lista"]] == 20
    assert stock[m2["id_lista"]] == 15


@pytest.mark.critical
@pytest.mark.parametrize(
    "observaciones", [None, "", "  "], ids=["omitida", "vacia", "espacios"]
)
async def test_REQ_ERG_006_devol_observaciones_opcionales(
    client: AsyncClient, session, observaciones: str | None
) -> None:
    """REQ-ERG-006: borrador DEVOL con observaciones omitida, vacía o en
    blanco se crea (201) y procesa (200); el evento DEVOL_DEVOLUCION
    registra `observaciones` tal como llega (NULL permitido)."""
    material, equipo = await _equipo_con_stock(client, cantidad=50)

    payload: dict = {
        "tipo_movimiento": "DEVOL",
        "origen_equipo_id": equipo["equipo_id"],
        "destino_almacen_id": 1,
        "detalle": [{"material_id": material["id_lista"], "cantidad": 10}],
    }
    if observaciones is not None:
        payload["observaciones"] = observaciones
    resp = await client.post("/api/v1/movimientos", json=payload)
    assert resp.status_code == 201, resp.text

    resultado = await procesar(client, resp.json()["id"])
    assert resultado["estado"] == "CONFIRMADO"

    evento = (
        await session.execute(
            select(AuditoriaEvento).where(
                AuditoriaEvento.tipo_accion == "DEVOL_DEVOLUCION"
            )
        )
    ).scalars().one()
    assert (evento.detalles or {}).get("observaciones") == observaciones
