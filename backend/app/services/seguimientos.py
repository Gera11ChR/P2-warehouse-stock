"""Lecturas del flujo CONSUMO de campo — entidad `seguimiento` — SOLO LECTURA.

Las funciones SQL cierran el consumo directo y drenan seguimientos legados.
Este módulo solo lee seguimientos y snapshots de folio persistidos.
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.errors import BusinessRuleError
from app.models import ConsumoFolio, Seguimiento
from app.schemas.consumo import ConsumoDirectoOut, FolioMaterialOut
from app.schemas.seguimiento import SeguimientoOut


async def _obtener(
    session: AsyncSession, equipo_id: int, seguimiento_id: int
) -> Seguimiento:
    """Seguimiento con items verificando la pertenencia al equipo (404 en
    caso de no existir o pertenecer a otro equipo)."""
    seguimiento = (
        await session.execute(
            select(Seguimiento)
            .options(selectinload(Seguimiento.items))
            .where(Seguimiento.id == seguimiento_id)
        )
    ).scalar_one_or_none()
    if seguimiento is None or seguimiento.equipo_id != equipo_id:
        raise BusinessRuleError(
            "Seguimiento no encontrado",
            coordinates=[
                {"equipo_id": equipo_id, "seguimiento_id": seguimiento_id}
            ],
            status_code=404,
        )
    return seguimiento


async def listar_seguimientos_equipo(
    session: AsyncSession, equipo_id: int
) -> list[SeguimientoOut]:
    """Historial completo del equipo (ambos estados), más reciente primero."""
    stmt = (
        select(Seguimiento)
        .options(selectinload(Seguimiento.items))
        .where(Seguimiento.equipo_id == equipo_id)
        .order_by(Seguimiento.id.desc())
    )
    seguimientos = (await session.execute(stmt)).scalars().all()
    return [SeguimientoOut.model_validate(d) for d in seguimientos]


async def obtener_seguimiento(
    session: AsyncSession, equipo_id: int, seguimiento_id: int
) -> SeguimientoOut:
    """Seguimiento individual con verificación de pertenencia al equipo."""
    seguimiento = await _obtener(session, equipo_id, seguimiento_id)
    return SeguimientoOut.model_validate(seguimiento)


async def obtener_consumo_cerrado(
    session: AsyncSession, equipo_id: int, seguimiento_id: int
) -> ConsumoDirectoOut:
    """Lee la respuesta original desde el folio inmutable de la Unidad."""
    folio = await session.scalar(
        select(ConsumoFolio).where(
            ConsumoFolio.equipo_id == equipo_id,
            ConsumoFolio.seguimiento_id == seguimiento_id,
        )
    )
    if folio is None or folio.acta_id is None:
        raise BusinessRuleError("Consumo sin folio y acta registrados", status_code=409)
    return ConsumoDirectoOut(
        folio=f"C-{folio.folio_num:04d}",
        folio_num=folio.folio_num,
        acta_id=folio.acta_id,
        seguimiento_id=folio.seguimiento_id,
        equipo_id=folio.equipo_id,
        fecha_cierre=folio.fecha_cierre,
        materiales=[FolioMaterialOut.model_validate(linea) for linea in folio.materiales],
    )
