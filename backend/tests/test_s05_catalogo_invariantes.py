"""S05/T01 — Invariantes de stock y movimientos ante cambios de catálogo.

REQ-CAT-002 / REQ-CAT-003 (AC-CAT-002.1, AC-CAT-003.1): renombrar y
eliminar lógicamente una categoría y una U.M. usadas por un material con
stock en General, FO y una Unidad deja intactos los tres saldos y las filas
de movimiento; solo agrega los eventos de auditoría de catálogo.
"""

from __future__ import annotations

from decimal import Decimal
from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    AuditoriaEvento,
    InventarioAlmacen,
    InventarioEquipo,
    InventarioFibra,
    MovimientoCabecera,
    MovimientoDetalle,
)
from tests.helpers.fabrica import (
    borrador_teams,
    crear_equipo,
    crear_material,
    fibra_carga_inicial,
    procesar,
)


async def _snapshot(
    session: AsyncSession,
    *,
    general_id: int,
    material_id: int,
    unit_id: int,
) -> tuple:
    """Lectura fresca de los tres saldos y de los movimientos del material."""
    await session.rollback()
    almacen = (
        await session.execute(
            select(InventarioAlmacen).where(
                InventarioAlmacen.almacen_id == general_id,
                InventarioAlmacen.material_id == material_id,
            )
        )
    ).scalar_one()
    fibra = (
        await session.execute(
            select(InventarioFibra).where(
                InventarioFibra.material_id == material_id
            )
        )
    ).scalar_one()
    equipo = (
        await session.execute(
            select(InventarioEquipo).where(
                InventarioEquipo.equipo_id == unit_id,
                InventarioEquipo.material_id == material_id,
            )
        )
    ).scalar_one()
    detalles = (
        await session.execute(
            select(MovimientoDetalle)
            .where(MovimientoDetalle.material_id == material_id)
            .order_by(
                MovimientoDetalle.movimiento_id,
                MovimientoDetalle.material_id,
            )
        )
    ).scalars().all()
    movimiento_ids = [d.movimiento_id for d in detalles]
    cabeceras = (
        await session.execute(
            select(MovimientoCabecera)
            .where(MovimientoCabecera.id.in_(movimiento_ids))
            .order_by(MovimientoCabecera.id)
        )
    ).scalars().all()
    return (
        almacen.stock_actual,
        fibra.stock_actual,
        equipo.stock_actual,
        equipo.ultimo_movimiento_id,
        [
            (
                c.id,
                c.tipo_movimiento,
                c.estado,
                c.usuario,
                c.origen_almacen_id,
                c.destino_almacen_id,
                c.origen_equipo_id,
                c.destino_equipo_id,
                c.observaciones,
                c.created_at,
                c.updated_at,
            )
            for c in cabeceras
        ],
        [
            (
                d.movimiento_id,
                d.material_id,
                d.cantidad,
                d.origen_almacen_id,
            )
            for d in detalles
        ],
    )


@pytest.mark.critical
async def test_REQ_CATALOG_003_AC_CAT_003_1_renombrar_y_eliminar_catalogo_no_afecta_stock_ni_movimientos(
    client_admin: AsyncClient, session: AsyncSession
) -> None:
    suffix = uuid4().hex[:8]
    categoria_nombre = f"S05 Cat {suffix}"
    categoria_nueva = f"S05 Cat Renombrada {suffix}"
    um_nombre = f"S05 UM {suffix}"
    um_nueva = f"S05 UM Renombrada {suffix}"

    resp = await client_admin.post(
        "/api/v1/catalogo/categorias", json={"nombre": categoria_nombre}
    )
    assert resp.status_code == 201, resp.text
    categoria_id = int(resp.json()["id"])

    resp = await client_admin.post(
        "/api/v1/catalogo/um", json={"nombre": um_nombre}
    )
    assert resp.status_code == 201, resp.text
    um_id = int(resp.json()["id"])

    secciones = await client_admin.get("/api/v1/inventario/secciones")
    assert secciones.status_code == 200, secciones.text
    general_id = int(
        next(
            item["almacen_id"]
            for item in secciones.json()
            if item["tipo"] == "GENERAL"
        )
    )

    material = await crear_material(
        client_admin,
        descripcion=f"S05 material {suffix}",
        u_m=um_nombre,
        categoria_id=categoria_id,
        stock_inicial=40,
        seccion_id=general_id,
    )
    material_id = int(material["id_lista"])
    assert material["categoria_id"] == categoria_id
    assert material["u_m"] == um_nombre

    # Stock en FO por el camino existente (fn_cargar_stock_inicial_fibra).
    await fibra_carga_inicial(
        client_admin, material_id=material_id, cantidad=12
    )

    # Stock en una Unidad vía TEAMS procesado (fn_procesar_movimiento).
    unidad = await crear_equipo(
        client_admin, nombre=f"S05 Unidad {suffix}"
    )
    unidad_id = int(unidad["equipo_id"])
    movimiento = await borrador_teams(
        client_admin,
        almacen_id=general_id,
        equipo_id=unidad_id,
        material_id=material_id,
        cantidad=5,
    )
    await procesar(client_admin, movimiento["id"])

    await session.rollback()
    ids_auditoria_antes = set(
        (
            await session.execute(
                select(AuditoriaEvento.id).order_by(AuditoriaEvento.id)
            )
        ).scalars().all()
    )

    snapshot_inicial = await _snapshot(
        session,
        general_id=general_id,
        material_id=material_id,
        unit_id=unidad_id,
    )
    assert snapshot_inicial[:3] == (
        Decimal("35.000"),
        Decimal("12.000"),
        Decimal("5.000"),
    )
    assert len(snapshot_inicial[4]) == 1
    assert len(snapshot_inicial[5]) == 1

    # Renombrar y luego eliminar lógicamente ambos valores de catálogo.
    resp = await client_admin.put(
        f"/api/v1/catalogo/categorias/{categoria_id}",
        json={"nombre": categoria_nueva},
    )
    assert resp.status_code == 200, resp.text

    resp = await client_admin.put(
        f"/api/v1/catalogo/um/{um_id}", json={"nombre": um_nueva}
    )
    assert resp.status_code == 200, resp.text

    resp = await client_admin.delete(
        f"/api/v1/catalogo/categorias/{categoria_id}"
    )
    assert resp.status_code == 204, resp.text

    resp = await client_admin.delete(f"/api/v1/catalogo/um/{um_id}")
    assert resp.status_code == 204, resp.text

    snapshot_final = await _snapshot(
        session,
        general_id=general_id,
        material_id=material_id,
        unit_id=unidad_id,
    )
    assert snapshot_final == snapshot_inicial

    await session.rollback()
    eventos = (
        await session.execute(
            select(AuditoriaEvento).order_by(AuditoriaEvento.id)
        )
    ).scalars().all()
    nuevos = [evento for evento in eventos if evento.id not in ids_auditoria_antes]
    assert [evento.tipo_accion for evento in nuevos] == [
        "CATEGORIA_MODIFICADA",
        "UM_MODIFICADA",
        "CATEGORIA_ELIMINADA",
        "UM_ELIMINADA",
    ]
    assert all(evento.usuario == "admin-qa" for evento in nuevos)

    assert nuevos[0].detalles is not None
    assert nuevos[0].detalles["categoria_id"] == categoria_id
    assert nuevos[0].detalles["nombre_anterior"] == categoria_nombre
    assert nuevos[0].detalles["nombre_nuevo"] == categoria_nueva

    assert nuevos[1].detalles is not None
    assert nuevos[1].detalles["um_id"] == um_id
    assert nuevos[1].detalles["nombre_anterior"] == um_nombre
    assert nuevos[1].detalles["nombre_nuevo"] == um_nueva

    assert nuevos[2].detalles is not None
    assert nuevos[2].detalles["categoria_id"] == categoria_id
    assert nuevos[3].detalles is not None
    assert nuevos[3].detalles["um_id"] == um_id
