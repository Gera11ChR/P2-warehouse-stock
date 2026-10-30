"""Reportes de Inventario y Referencia por Unidad — SOLO LECTURA
(paquete 2026-10-28-reportes-inventario-referencia, plan §4).

Fuentes:
  * INVENTARIO (RF-2): `inventario_equipos` — stock actual de la Unidad.
    Solo filas físicas con `stock_actual > 0` y materiales activos del
    catálogo, con la U.M. EFECTIVA de la Unidad
    (`COALESCE(ums.nombre, catalogo_materiales.u_m)`, mismo cálculo que el
    endpoint de inventario de la Unidad). Orden: `descripcion`,
    `material_id` (RF-7).
  * REFERENCIA (RF-3): `referencia_materiales.cantidad_semanal`. Se
    reutiliza `app.services.referencia.listar_referencia` para NO duplicar
    el cálculo de la U.M. efectiva ni el filtro de materiales inactivos.

Reglas (RF-12): cero escrituras, cero `FOR UPDATE`, cero aritmética de
stock, cero eventos de auditoría; las cantidades las calcula el SQL y aquí
solo se transportan. RF-7: json y xlsx comparten estas líneas y su orden.
"""

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    CatalogoMaterial,
    EquipoMaterialConfig,
    InventarioEquipo,
    Ums,
)
from app.schemas.reporte_unidad import LineaReporteUnidadOut
from app.services import referencia as referencia_svc


async def lineas_inventario(
    session: AsyncSession, equipo_id: int
) -> list[LineaReporteUnidadOut]:
    """Líneas del acta de INVENTARIO (RF-2): una por material activo con
    stock positivo; CANT. = `stock_actual`; U.M. efectiva de la Unidad."""
    u_m_efectiva = func.coalesce(Ums.nombre, CatalogoMaterial.u_m).label(
        "u_m_efectiva"
    )
    stmt = (
        select(
            CatalogoMaterial.id_lista,
            CatalogoMaterial.descripcion,
            u_m_efectiva,
            InventarioEquipo.stock_actual,
        )
        .join(
            CatalogoMaterial,
            CatalogoMaterial.id_lista == InventarioEquipo.material_id,
        )
        .outerjoin(
            EquipoMaterialConfig,
            and_(
                EquipoMaterialConfig.equipo_id == InventarioEquipo.equipo_id,
                EquipoMaterialConfig.material_id == InventarioEquipo.material_id,
            ),
        )
        .outerjoin(Ums, Ums.id == EquipoMaterialConfig.um_local_id)
        .where(
            InventarioEquipo.equipo_id == equipo_id,
            CatalogoMaterial.is_active == True,  # noqa: E712
            InventarioEquipo.stock_actual > 0,
        )
        .order_by(
            CatalogoMaterial.descripcion.asc(),
            CatalogoMaterial.id_lista.asc(),
        )
    )
    filas = (await session.execute(stmt)).all()
    return [
        LineaReporteUnidadOut(
            material_id=f.id_lista,
            cantidad=f.stock_actual,
            u_m=f.u_m_efectiva,
            descripcion=f.descripcion,
        )
        for f in filas
    ]


async def lineas_referencia(
    session: AsyncSession, equipo_id: int
) -> list[LineaReporteUnidadOut]:
    """Líneas del acta de REFERENCIA (RF-3): una por línea de Referencia con
    material activo; CANT. = `cantidad_semanal`. Reutiliza el servicio de
    Referencia (mismo orden y U.M. efectiva, REQ-REF-005)."""
    lista = await referencia_svc.listar_referencia(session, equipo_id)
    return [
        LineaReporteUnidadOut(
            material_id=item.material_id,
            cantidad=item.cantidad_semanal,
            u_m=item.u_m,
            descripcion=item.descripcion,
        )
        for item in lista.items
    ]
