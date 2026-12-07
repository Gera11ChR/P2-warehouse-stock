"""Lectura de notificaciones visibles en la sesión del tenant."""

import re

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.principal import Principal
from app.schemas.notificacion import NotificacionOut, NotificacionesOut
from app.security import equipos_visibles, get_current_actor

_ID_NOTIFICACION = re.compile(r"[st]-[0-9]+")

_VISIBLES = text("""
    WITH alcance AS (
        SELECT CAST(:notificacion_id AS text) AS id,
               CAST(:equipos AS integer[]) AS equipos
    ),
    candidatos AS (
        SELECT 's-' || e.id AS id, 'STOCK' AS tipo_estado, e.id AS ref_id,
               'STOCK_CRITICO' AS tipo,
               CASE e.origen
                   WHEN 'GENERAL' THEN s.nombre
                   WHEN 'FO' THEN 'Inventario FO'
                   WHEN 'UNIDAD' THEN u.nombre
               END AS origen,
               m.descripcion, false AS cancelada, e.iniciado_en AS emitida_en
        FROM stock_episodios_criticos e
        JOIN catalogo_materiales m ON m.id_lista = e.material_id AND m.is_active
        LEFT JOIN secciones s
            ON e.origen = 'GENERAL' AND s.almacen_id = e.origen_id AND s.is_active
        LEFT JOIN equipos u
            ON e.origen = 'UNIDAD' AND u.equipo_id = e.origen_id AND u.is_active
        CROSS JOIN alcance a
        WHERE e.cerrado_en IS NULL
          AND e.iniciado_en > now() - interval '24 hours'
          AND (a.id IS NULL OR a.id = 's-' || e.id)
          AND (
              (e.origen = 'GENERAL' AND :ver_general AND s.almacen_id IS NOT NULL)
              OR (e.origen = 'FO' AND :ver_fo)
              OR (
                  e.origen = 'UNIDAD' AND :ver_inventario_unidad
                  AND u.equipo_id IS NOT NULL
                  AND (a.equipos IS NULL OR u.equipo_id = ANY(a.equipos))
              )
          )
        UNION ALL
        SELECT 't-' || c.id AS id, 'TRANSFERENCIA' AS tipo_estado, c.id AS ref_id,
               'TRANSFERENCIA' AS tipo, u.nombre AS origen, NULL AS descripcion,
               c.estado = 'CANCELADO' AS cancelada, min(ev.created_at) AS emitida_en
        FROM movimientos_cabecera c
        JOIN equipos u ON u.equipo_id = c.destino_equipo_id AND u.is_active
        JOIN auditoria_eventos ev
            ON ev.tipo_accion = 'TEAMS_TRANSFERENCIA'
            AND ev.detalles->>'movimiento_id' = CAST(c.id AS text)
        CROSS JOIN alcance a
        WHERE :ver_unidades
          AND c.tipo_movimiento = 'TEAMS'
          AND c.estado IN ('CONFIRMADO', 'CANCELADO')
          AND (a.equipos IS NULL OR u.equipo_id = ANY(a.equipos))
          AND (a.id IS NULL OR a.id = 't-' || c.id)
        GROUP BY c.id, u.nombre
        HAVING min(ev.created_at) > now() - interval '24 hours'
    )
    SELECT n.id, n.tipo, n.origen, n.descripcion, n.cancelada, n.emitida_en,
           estado.leida_en IS NOT NULL AS leida, count(*) OVER () AS total
    FROM candidatos n
    LEFT JOIN notificaciones_estado_usuario estado
        ON estado.account_id = CAST(:account_id AS uuid)
        AND estado.tipo = n.tipo_estado AND estado.ref_id = n.ref_id
    WHERE estado.eliminada_en IS NULL
    ORDER BY n.emitida_en DESC, n.id
    LIMIT 50
""")


async def notificaciones_visibles(
    session: AsyncSession,
    principal: Principal,
    *,
    notificacion_id: str | None = None,
) -> NotificacionesOut:
    """Aplica los mismos predicados a la lista y a la consulta por id."""
    if notificacion_id is not None and not _ID_NOTIFICACION.fullmatch(notificacion_id):
        return NotificacionesOut(total=0, items=[])

    actor_ctx = await get_current_actor(principal)
    equipos = await equipos_visibles(actor_ctx, session)
    permisos = principal.permissions
    filas = (
        await session.execute(
            _VISIBLES,
            {
                "notificacion_id": notificacion_id,
                "equipos": None if equipos is None else list(equipos),
                "account_id": principal.account_id,
                "ver_general": "inv_general.ver" in permisos,
                "ver_fo": "inv_fo.ver" in permisos,
                "ver_inventario_unidad": "unidad_inv.ver" in permisos,
                "ver_unidades": "unidades.ver" in permisos,
            },
        )
    ).mappings().all()
    items = []
    for fila in filas:
        datos = dict(fila)
        del datos["total"]
        items.append(NotificacionOut.model_validate(datos))
    return NotificacionesOut(total=filas[0]["total"] if filas else 0, items=items)
