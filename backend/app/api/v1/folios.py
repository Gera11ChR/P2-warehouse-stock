"""Consulta de folios de consumo de una Unidad autorizada."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.schemas.folio import FolioDetalleOut, FolioResumenOut
from app.security import ActorContext, assert_equipo_access, get_current_actor
from app.services import folios, transaccional

router = APIRouter(prefix="/equipos", tags=["folios"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]
ActorDep = Annotated[ActorContext, Depends(get_current_actor)]


async def _prechequear_equipo(
    session: AsyncSession, actor_ctx: ActorContext, equipo_id: int
) -> None:
    await transaccional.prechequear_equipo(session, equipo_id=equipo_id)
    await assert_equipo_access(actor_ctx, session, equipo_id)


@router.get("/{equipo_id}/folios", response_model=list[FolioResumenOut])
async def listar_folios(
    equipo_id: int, session: SessionDep, actor_ctx: ActorDep
) -> list[FolioResumenOut]:
    """Lista los folios de la Unidad del más reciente al más antiguo."""
    await _prechequear_equipo(session, actor_ctx, equipo_id)
    return await folios.listar_folios(session, equipo_id)


@router.get("/{equipo_id}/folios/{folio_num}", response_model=FolioDetalleOut)
async def obtener_folio(
    equipo_id: int, folio_num: int, session: SessionDep, actor_ctx: ActorDep
) -> FolioDetalleOut:
    """Devuelve la cabecera y los materiales guardados al cerrar el consumo."""
    await _prechequear_equipo(session, actor_ctx, equipo_id)
    return await folios.obtener_folio(session, equipo_id, folio_num)
