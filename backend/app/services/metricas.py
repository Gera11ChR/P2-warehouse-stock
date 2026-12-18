"""Consultas de solo lectura sobre el inventario operativo del tenant."""

from typing import Literal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import REPORTES_TZ
from app.schemas.metricas import (
    CoberturaItemOut,
    CoberturaOut,
    EstadoStockAlertaOut,
    EstadoStockItemOut,
    EstadoStockOut,
    ScopeMetricas,
    ValorCategoriaItemOut,
    ValorCategoriaOut,
)

_POSICIONES_GENERAL_FO = """
    SELECT 'GENERAL' AS origen, ia.almacen_id, ia.material_id, ia.stock_actual
    FROM inventario_almacen ia
    JOIN secciones s USING (almacen_id)
    WHERE s.tipo = 'GENERAL' AND s.is_active
    UNION ALL
    SELECT 'FO', NULL, material_id, stock_actual
    FROM inventario_fibra
"""

_POSICIONES_UNIDAD = """
    SELECT 'UNIDAD' AS origen, NULL::integer AS almacen_id, material_id, stock_actual
    FROM inventario_equipos
    WHERE equipo_id = :equipo_id
"""

_ESTADO_STOCK = """
    WITH posiciones AS ({posiciones}),
    clasificadas AS (
        SELECT fn_estado_stock(p.stock_actual, {minimo}) AS estado,
               p.origen, p.almacen_id, p.material_id, c.descripcion
        FROM posiciones p
        JOIN catalogo_materiales c ON c.id_lista = p.material_id
        {configuracion_local}
        WHERE c.is_active
    ),
    conteos AS (
        SELECT estado, count(*) AS cantidad FROM clasificadas GROUP BY estado
    ),
    resumen AS (
        SELECT coalesce(sum(cantidad) FILTER (WHERE estado <> 'SIN_MINIMO'), 0)::bigint AS total,
               coalesce(sum(cantidad) FILTER (WHERE estado = 'SIN_MINIMO'), 0)::bigint AS sin_minimo
        FROM conteos
    ),
    alertas AS (
        SELECT coalesce(json_agg(
                   json_build_object(
                       'estado', estado, 'origen', origen, 'almacen_id', almacen_id,
                       'material_id', material_id, 'descripcion', descripcion
                   ) ORDER BY CASE estado WHEN 'CRITICO' THEN 1 ELSE 2 END,
                              descripcion, origen, almacen_id, material_id
               ), '[]'::json) AS items
        FROM clasificadas
        WHERE estado IN ('CRITICO', 'BAJO')
    )
    SELECT now() AS generated_at, total, sin_minimo, e.estado,
           coalesce(c.cantidad, 0) AS cantidad,
           round(round(coalesce(c.cantidad, 0) * 100.0, 24) / nullif(total, 0), 1) AS porcentaje,
           a.items AS alertas
    FROM (VALUES ('CRITICO', 1), ('BAJO', 2), ('OPTIMO', 3)) AS e(estado, orden)
    LEFT JOIN conteos c USING (estado)
    -- La lista completa viaja una sola vez, en la primera fila.
    LEFT JOIN alertas a ON e.orden = 1
    CROSS JOIN resumen
    ORDER BY e.orden
"""

# El límite inferior se aplica al primer evento de la transferencia. Aplicarlo
# antes de MIN contaría una transferencia antigua con un evento repetido reciente.
_SALIDAS_GENERAL_FO = """
    WITH eventos AS (
        SELECT CASE
                   WHEN ae.detalles->>'movimiento_id' ~ '^(0|-?[1-9][0-9]{0,9})$'
                   THEN (ae.detalles->>'movimiento_id')::bigint
               END AS movimiento_id,
               ae.created_at
        FROM auditoria_eventos ae
        CROSS JOIN ventana v
        WHERE ae.tipo_accion = 'TEAMS_TRANSFERENCIA' AND ae.created_at < v.hasta
    ),
    confirmaciones AS (
        SELECT movimiento_id
        FROM eventos
        CROSS JOIN ventana v
        WHERE movimiento_id IS NOT NULL
        GROUP BY movimiento_id, v.desde
        HAVING min(created_at) >= v.desde
    )
    SELECT s.tipo AS origen,
           CASE WHEN s.tipo = 'GENERAL' THEN s.almacen_id END AS almacen_id,
           md.material_id, sum(md.cantidad) AS cantidad
    FROM confirmaciones cf
    JOIN movimientos_cabecera mc ON mc.id = cf.movimiento_id
    JOIN movimientos_detalle md ON md.movimiento_id = mc.id
    JOIN secciones s ON s.almacen_id = coalesce(md.origen_almacen_id, mc.origen_almacen_id)
    WHERE mc.tipo_movimiento = 'TEAMS' AND mc.estado = 'CONFIRMADO'
      AND s.tipo IN ('GENERAL', 'FO')
    GROUP BY 1, 2, 3
"""

_SALIDAS_UNIDAD = """
    SELECT 'UNIDAD' AS origen, NULL::integer AS almacen_id,
           si.material_id, sum(si.cantidad_consumida) AS cantidad
    FROM seguimientos sg
    JOIN seguimiento_items si ON si.seguimiento_id = sg.id
    CROSS JOIN ventana v
    WHERE sg.equipo_id = :equipo_id AND sg.estado = 'CERRADA'
      AND sg.closed_at >= v.desde AND sg.closed_at < v.hasta
    GROUP BY si.material_id
"""

_COBERTURA = """
    WITH ventana AS (
        SELECT now() AS hasta,
               ((now() AT TIME ZONE :zona) - make_interval(days => :dias)) AT TIME ZONE :zona AS desde
    ),
    posiciones AS ({posiciones}),
    salidas AS ({salidas}),
    datos AS (
        SELECT p.origen, p.almacen_id, p.material_id, c.codigo, c.descripcion, c.u_m,
               p.stock_actual, coalesce(s.cantidad, 0) AS salidas_ventana
        FROM posiciones p
        JOIN catalogo_materiales c ON c.id_lista = p.material_id
        LEFT JOIN salidas s ON s.origen = p.origen
            AND s.almacen_id IS NOT DISTINCT FROM p.almacen_id
            AND s.material_id = p.material_id
        WHERE c.is_active
    )
    SELECT v.hasta AS generated_at,
           count(d.material_id) OVER () AS total,
           count(*) FILTER (WHERE d.salidas_ventana = 0) OVER () AS sin_consumo_total,
           d.*, round(d.salidas_ventana / :dias, 3) AS consumo_promedio_diario,
           round(d.stock_actual * :dias / nullif(d.salidas_ventana, 0), 1) AS dias_cobertura,
           d.salidas_ventana = 0 AS sin_consumo_registrado
    FROM ventana v
    LEFT JOIN datos d ON true
    ORDER BY dias_cobertura NULLS LAST, d.origen, d.almacen_id, d.material_id
"""

# Ampliar la escala del numerador antes de dividir conserva el lado del empate
# aun con montos grandes. El producto de dos NUMERIC(12,3) tiene hasta 6 decimales.
_VALOR_CATEGORIA = """
    WITH posiciones AS ({posiciones}),
    stock_material AS (
        SELECT material_id, sum(stock_actual) AS stock_actual
        FROM posiciones
        GROUP BY material_id
    ),
    valores AS (
        SELECT c.categoria_id, coalesce(cat.nombre, 'Sin categoría') AS categoria,
               sum(p.stock_actual * c.valor_unitario) AS valor
        FROM stock_material p
        JOIN catalogo_materiales c ON c.id_lista = p.material_id
        LEFT JOIN categorias cat ON cat.id = c.categoria_id
        GROUP BY c.categoria_id, cat.nombre
        HAVING sum(p.stock_actual * c.valor_unitario) > 0
    ),
    resumen AS (
        SELECT v.*, sum(v.valor) OVER () AS total
        FROM valores v
    )
    SELECT instante.generated_at, coalesce(r.total, 0) AS total,
           r.categoria_id, r.categoria, r.valor,
           round(round(r.valor * 100.0, 48) / r.total, 1) AS porcentaje
    FROM (SELECT now() AS generated_at) instante
    LEFT JOIN resumen r ON true
    ORDER BY r.valor DESC, r.categoria_id NULLS LAST
"""

_ESTADO_STOCK_POR_SCOPE = {
    "general_fo": text(_ESTADO_STOCK.format(
        posiciones=_POSICIONES_GENERAL_FO, minimo="c.stock_minimo", configuracion_local="",
    )),
    "unidad": text(_ESTADO_STOCK.format(
        posiciones=_POSICIONES_UNIDAD,
        minimo="coalesce(emc.stock_minimo_local, c.stock_minimo)",
        configuracion_local=(
            "LEFT JOIN equipo_material_config emc "
            "ON emc.equipo_id = :equipo_id AND emc.material_id = p.material_id"
        ),
    )),
}
_COBERTURA_POR_SCOPE = {
    "general_fo": text(_COBERTURA.format(posiciones=_POSICIONES_GENERAL_FO, salidas=_SALIDAS_GENERAL_FO)),
    "unidad": text(_COBERTURA.format(posiciones=_POSICIONES_UNIDAD, salidas=_SALIDAS_UNIDAD)),
}
_VALOR_POR_SCOPE = {
    "general_fo": text(_VALOR_CATEGORIA.format(posiciones=_POSICIONES_GENERAL_FO)),
    "unidad": text(_VALOR_CATEGORIA.format(posiciones=_POSICIONES_UNIDAD)),
}


async def estado_stock(
    session: AsyncSession, scope: ScopeMetricas, equipo_id: int | None,
) -> EstadoStockOut:
    filas = (await session.execute(
        _ESTADO_STOCK_POR_SCOPE[scope], {"equipo_id": equipo_id},
    )).mappings().all()
    return EstadoStockOut(
        scope=scope,
        generated_at=filas[0]["generated_at"],
        equipo_id=equipo_id,
        total=filas[0]["total"],
        sin_minimo=filas[0]["sin_minimo"],
        estados=[
            EstadoStockItemOut(estado=f["estado"], cantidad=f["cantidad"], porcentaje=f["porcentaje"])
            for f in filas
        ],
        alertas=[EstadoStockAlertaOut.model_validate(a) for a in filas[0]["alertas"]],
    )


async def cobertura(
    session: AsyncSession, scope: ScopeMetricas, equipo_id: int | None,
) -> CoberturaOut:
    dias: Literal[7, 30] = 7 if scope == "unidad" else 30
    filas = (await session.execute(
        _COBERTURA_POR_SCOPE[scope], {"zona": REPORTES_TZ, "dias": dias, "equipo_id": equipo_id},
    )).mappings().all()
    return CoberturaOut(
        scope=scope,
        generated_at=filas[0]["generated_at"],
        equipo_id=equipo_id,
        window_days=dias,
        total=filas[0]["total"],
        sin_consumo_registrado=filas[0]["sin_consumo_total"],
        items=[
            CoberturaItemOut.model_validate({
                campo: f[campo] for campo in CoberturaItemOut.model_fields
            })
            for f in filas if f["material_id"] is not None
        ],
    )


async def valor_categoria(
    session: AsyncSession, scope: ScopeMetricas, equipo_id: int | None,
) -> ValorCategoriaOut:
    filas = (await session.execute(_VALOR_POR_SCOPE[scope], {"equipo_id": equipo_id})).mappings().all()
    return ValorCategoriaOut(
        scope=scope,
        generated_at=filas[0]["generated_at"],
        equipo_id=equipo_id,
        moneda="MXN",
        total=filas[0]["total"],
        categorias=[
            ValorCategoriaItemOut(
                categoria_id=f["categoria_id"], categoria=f["categoria"],
                valor=f["valor"], porcentaje=f["porcentaje"],
            )
            for f in filas if f["valor"] is not None
        ],
    )
