"""Métricas de inventario por alcance autorizado."""

import json
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.permissions import Permission
from app.db import get_session
from app.errors import AuthorizationError, BusinessRuleError
from app.schemas.metricas import CoberturaOut, EstadoStockOut, ScopeMetricas, ValorCategoriaOut
from app.security import ActorContext, assert_authenticated, assert_equipo_access, get_current_actor
from app.services import metricas, transaccional

router = APIRouter(prefix="/metricas", tags=["metricas"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]
ActorDep = Annotated[ActorContext, Depends(get_current_actor)]
EquipoQuery = Annotated[int | None, Query(gt=0)]


def _json_exacto(valor: Any) -> str:
    """Emite cada Decimal validado como un literal numérico sin pasar por float."""
    if isinstance(valor, Decimal):
        return format(valor, "f")
    if isinstance(valor, datetime):
        return json.dumps(valor.isoformat())
    if isinstance(valor, dict):
        return "{" + ",".join(
            json.dumps(clave) + ":" + _json_exacto(item) for clave, item in valor.items()
        ) + "}"
    if isinstance(valor, list):
        return "[" + ",".join(_json_exacto(item) for item in valor) + "]"
    return json.dumps(valor, ensure_ascii=False, allow_nan=False)


def _respuesta(datos: EstadoStockOut | CoberturaOut | ValorCategoriaOut) -> Response:
    return Response(_json_exacto(datos.model_dump()), media_type="application/json")


async def _autorizar_scope(
    session: AsyncSession, actor: ActorContext, scope: ScopeMetricas, equipo_id: int | None,
) -> None:
    assert_authenticated(actor)
    if scope == "general_fo":
        if equipo_id is not None:
            raise BusinessRuleError("equipo_id solo aplica al alcance unidad", status_code=422)
        requeridos = {Permission.INV_GENERAL_VER, Permission.INV_FO_VER}
    else:
        if equipo_id is None:
            raise BusinessRuleError("equipo_id es obligatorio para el alcance unidad", status_code=422)
        requeridos = {Permission.UNIDAD_INV_VER}

    if not requeridos <= actor.permissions:
        raise AuthorizationError("Permiso insuficiente", code="PERMISSION_DENIED", actor=actor.actor_id)

    if equipo_id is not None:
        await assert_equipo_access(actor, session, equipo_id)
        if actor.es_admin:
            await transaccional.prechequear_equipo(session, equipo_id=equipo_id)


@router.get("/estado-stock", response_model=EstadoStockOut)
async def obtener_estado_stock(
    session: SessionDep, actor: ActorDep, scope: ScopeMetricas = "general_fo",
    equipo_id: EquipoQuery = None,
) -> Response:
    """Clasifica las posiciones por estado de stock y devuelve las alertas del alcance."""
    await _autorizar_scope(session, actor, scope, equipo_id)
    return _respuesta(await metricas.estado_stock(session, scope, equipo_id))


@router.get("/cobertura", response_model=CoberturaOut)
async def obtener_cobertura(
    session: SessionDep, actor: ActorDep, scope: ScopeMetricas = "general_fo",
    equipo_id: EquipoQuery = None,
) -> Response:
    """Calcula la cobertura por posición a partir de las salidas registradas."""
    await _autorizar_scope(session, actor, scope, equipo_id)
    return _respuesta(await metricas.cobertura(session, scope, equipo_id))


@router.get("/valor-categoria", response_model=ValorCategoriaOut)
async def obtener_valor_categoria(
    session: SessionDep, actor: ActorDep, scope: ScopeMetricas = "general_fo",
    equipo_id: EquipoQuery = None,
) -> Response:
    """Suma el valor del inventario en MXN por categoría del catálogo."""
    await _autorizar_scope(session, actor, scope, equipo_id)
    return _respuesta(await metricas.valor_categoria(session, scope, equipo_id))
