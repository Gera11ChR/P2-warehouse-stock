"""Reportes oficiales de Inventario y Referencia por Unidad (XLSX/JSON).

  * GET /reportes/inventario -> acta de INVENTARIO: stock actual de la
    Unidad (RF-2), una línea por material activo con `stock_actual > 0`.
  * GET /reportes/referencia -> acta de REFERENCIA: cantidad semanal de la
    Referencia de la Unidad (RF-3).

`formato`:
  * `json` (por defecto): las mismas líneas y el mismo orden que el XLSX
    (RF-7) — fuente única de la tabla de la UI.
  * `xlsx`: descarga XLSX inyectando los datos en la plantilla corporativa
    correspondiente (`REPORTE INVENTARIO.xlsx` / `REPORTE REFERENCIA.xlsx`);
    nunca se genera un Excel desde cero (RF-1). Sin líneas -> 404 (RF-9);
    más de `MAX_LINEAS_XLSX` líneas -> 422 (RF-10).

Solo lectura (RF-12): cero escrituras y cero eventos de auditoría. La
fecha del documento es la actual en `REPORTES_TZ` (RF-4).

Aislamiento (Constitución 3.1, RF-8): la Unidad debe existir y estar
activa (404) ANTES de evaluar pertenencia; el actor regular debe ser
integrante de la Unidad, el administrador pasa directo (403 en caso
contrario). Precedencia: validación (422) → Unidad (404) → pertenencia
(403).
"""

from datetime import datetime
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.config import REPORTES_TZ
from app.db import get_session
from app.errors import BusinessRuleError
from app.models import Equipo
from app.schemas.reporte_unidad import FiltrosReporteUnidad, ReporteUnidadOut
from app.security import ActorContext, assert_equipo_access, get_current_actor
from app.services import plantilla_reporte
from app.services import plantilla_reporte_unidad as plantilla
from app.services import reportes_unidad as reportes_svc
from app.telemetry import emit_log

router = APIRouter(prefix="/reportes", tags=["reportes"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]
ActorDep = Annotated[ActorContext, Depends(get_current_actor)]
FiltrosDep = Annotated[FiltrosReporteUnidad, Query()]

TipoReporteUnidad = Literal["inventario", "referencia"]


async def _reporte(
    *,
    tipo: TipoReporteUnidad,
    session: AsyncSession,
    actor_ctx: ActorContext,
    filtros: FiltrosReporteUnidad,
) -> ReporteUnidadOut | Response:
    # Precedencia RF-8: la Unidad existe y está activa (404) antes que la
    # pertenencia (403).
    equipo = await session.get(Equipo, filtros.equipo_id)
    if equipo is None or not equipo.is_active:
        raise BusinessRuleError(
            "Unidad no encontrada",
            coordinates=[{"equipo_id": filtros.equipo_id}],
            status_code=404,
        )
    await assert_equipo_access(actor_ctx, session, filtros.equipo_id)

    lineas = (
        await reportes_svc.lineas_inventario(session, filtros.equipo_id)
        if tipo == "inventario"
        else await reportes_svc.lineas_referencia(session, filtros.equipo_id)
    )
    fecha = datetime.now(ZoneInfo(REPORTES_TZ)).date()
    out = ReporteUnidadOut(
        equipo_id=filtros.equipo_id,
        equipo_nombre=equipo.nombre,
        fecha=fecha,
        lineas=lineas,
    )
    if filtros.formato == "json":
        emit_log(
            "REPORTE_UNIDAD_CONSULTADO",
            tipo=tipo,
            equipo_id=filtros.equipo_id,
            actor=actor_ctx.actor_id,
            formato="json",
            lineas=len(lineas),
        )
        return out

    # RF-9: sin líneas no hay documento que generar.
    if not lineas:
        raise BusinessRuleError(
            "No hay líneas para el reporte indicado",
            coordinates=[{"tipo": tipo, "equipo_id": filtros.equipo_id}],
            status_code=404,
        )
    # RF-10: límite defensivo de líneas por documento.
    if len(lineas) > plantilla.MAX_LINEAS_XLSX:
        raise BusinessRuleError(
            "El reporte excede el límite de líneas permitido "
            f"({plantilla.MAX_LINEAS_XLSX}); refine los filtros o exporte "
            "por Unidad individual",
            coordinates=[
                {"tipo": tipo, "equipo_id": filtros.equipo_id,
                 "lineas": len(lineas)}
            ],
            status_code=422,
        )

    lineas_plantilla = [
        plantilla.LineaReporte(
            cantidad=l.cantidad, descripcion=l.descripcion, u_m=l.u_m
        )
        for l in lineas
    ]
    # openpyxl es síncrono/CPU-bound: fuera del event loop.
    contenido = await run_in_threadpool(
        plantilla.generar_reporte_unidad,
        tipo=tipo,
        fecha=fecha,
        lineas=lineas_plantilla,
    )
    emit_log(
        "REPORTE_UNIDAD_EXPORTADO",
        tipo=tipo,
        equipo_id=filtros.equipo_id,
        actor=actor_ctx.actor_id,
        formato="xlsx",
        lineas=len(lineas),
    )
    nombre = plantilla_reporte.sanitizar_nombre_archivo(
        f"acta-{tipo}-unidad-{filtros.equipo_id}-{fecha.isoformat()}.xlsx"
    )
    return Response(
        content=contenido,
        media_type=plantilla_reporte.MEDIA_TYPE_XLSX,
        headers={
            "Content-Disposition": f'attachment; filename="{nombre}"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/inventario", response_model=ReporteUnidadOut)
async def reporte_inventario(
    filtros: FiltrosDep,
    session: SessionDep,
    actor_ctx: ActorDep,
) -> ReporteUnidadOut | Response:
    """Acta de INVENTARIO de la Unidad (RF-2): stock actual en formato
    json o xlsx sobre la plantilla corporativa."""
    return await _reporte(
        tipo="inventario", session=session, actor_ctx=actor_ctx, filtros=filtros
    )


@router.get("/referencia", response_model=ReporteUnidadOut)
async def reporte_referencia(
    filtros: FiltrosDep,
    session: SessionDep,
    actor_ctx: ActorDep,
) -> ReporteUnidadOut | Response:
    """Acta de REFERENCIA de la Unidad (RF-3): cantidad semanal en formato
    json o xlsx sobre la plantilla corporativa."""
    return await _reporte(
        tipo="referencia", session=session, actor_ctx=actor_ctx, filtros=filtros
    )
