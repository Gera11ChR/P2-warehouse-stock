"""Lectura de folios inmutables y de su actividad asociada por Unidad."""

from zoneinfo import ZoneInfo

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from app.config import REPORTES_TZ
from app.errors import BusinessRuleError
from app.models import ActividadReporte, ConsumoFolio
from app.schemas.consumo import FolioMaterialOut
from app.schemas.folio import FolioActividadOut, FolioDetalleOut, FolioResumenOut

_ZONA_REPORTES = ZoneInfo(REPORTES_TZ)


def _consulta_unidad(equipo_id: int) -> Select[ConsumoFolio, int, int]:
    return (
        select(ConsumoFolio, ActividadReporte.id, ActividadReporte.folio_num)
        .outerjoin(
            ActividadReporte,
            (ActividadReporte.seguimiento_id == ConsumoFolio.seguimiento_id)
            & (ActividadReporte.equipo_id == ConsumoFolio.equipo_id),
        )
        .where(ConsumoFolio.equipo_id == equipo_id)
    )


def _resumen(
    folio: ConsumoFolio, actividad_id: int | None, numero_actividad: int | None
) -> FolioResumenOut:
    actividad = None
    if actividad_id is not None and numero_actividad is not None:
        actividad = FolioActividadOut(actividad_id=actividad_id, folio=f"R{numero_actividad:04d}")
    return FolioResumenOut(
        folio=f"C-{folio.folio_num:04d}",
        folio_num=folio.folio_num,
        seguimiento_id=folio.seguimiento_id,
        acta_id=folio.acta_id,
        fecha_cierre=folio.fecha_cierre,
        fecha=folio.fecha_cierre.astimezone(_ZONA_REPORTES).date(),
        actividad=actividad,
    )


async def listar_folios(session: AsyncSession, equipo_id: int) -> list[FolioResumenOut]:
    consulta = (
        _consulta_unidad(equipo_id)
        .options(defer(ConsumoFolio.materiales, raiseload=True))
        .order_by(ConsumoFolio.folio_num.desc())
    )
    filas = (await session.execute(consulta)).all()
    return [_resumen(folio, actividad_id, numero) for folio, actividad_id, numero in filas]


async def obtener_folio(session: AsyncSession, equipo_id: int, folio_num: int) -> FolioDetalleOut:
    consulta = _consulta_unidad(equipo_id).where(ConsumoFolio.folio_num == folio_num)
    fila = (await session.execute(consulta)).one_or_none()
    if fila is None:
        raise BusinessRuleError("Folio no encontrado", status_code=404)
    folio, actividad_id, numero = fila
    return FolioDetalleOut(
        **_resumen(folio, actividad_id, numero).model_dump(),
        materiales=[FolioMaterialOut.model_validate(linea) for linea in folio.materiales],
    )
