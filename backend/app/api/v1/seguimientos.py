"""Cierre directo de consumo y consulta o drenaje de seguimientos legados."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import REPORTES_TZ
from app.db import get_session
from app.errors import BusinessRuleError
from app.schemas.consumo import ConsumoDirectoCreate, ConsumoDirectoOut
from app.schemas.seguimiento import (
    CerrarSeguimientoRequest,
    SeguimientoListOut,
    SeguimientoOut,
)
from app.security import (
    ActorContext,
    assert_authenticated,
    assert_equipo_access,
    get_current_actor,
)
from app.services import seguimientos as seguimientos_svc
from app.services import transaccional

router = APIRouter(prefix="/equipos", tags=["seguimientos"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]
ActorDep = Annotated[ActorContext, Depends(get_current_actor)]


async def _prechequear_equipo(
    session: AsyncSession, actor_ctx: ActorContext, equipo_id: int
) -> None:
    """404 si el equipo no existe/está inactivo ANTES del chequeo de
    aislamiento, preservando la semántica 404 > 403."""
    await transaccional.prechequear_equipo(session, equipo_id=equipo_id)
    await assert_equipo_access(actor_ctx, session, equipo_id)


async def _leer_reenvio_consumo(
    session: AsyncSession, equipo_id: int, clave: str, actor_id: str
) -> ConsumoDirectoOut | None:
    previo = await transaccional.resultado_idempotente(
        session, tipo=transaccional.TIPO_CONSUMO_DIRECTO, clave=clave, actor=actor_id
    )
    if previo is None:
        return None
    if previo["equipo_id"] != equipo_id:
        raise BusinessRuleError(transaccional.CLAVE_CONSUMO_OTRA_UNIDAD, status_code=409)
    return await seguimientos_svc.obtener_consumo_cerrado(
        session, equipo_id, previo["seguimiento_id"]
    )


@router.post(
    "/{equipo_id}/consumos",
    response_model=ConsumoDirectoOut,
    status_code=201,
    responses={200: {"model": ConsumoDirectoOut, "description": "Reenvío idempotente"}},
)
async def cerrar_consumo_directo(
    equipo_id: int,
    payload: ConsumoDirectoCreate,
    response: Response,
    session: SessionDep,
    actor_ctx: ActorDep,
) -> ConsumoDirectoOut:
    """Cierra un consumo de la Unidad y devuelve el folio persistido."""
    assert_authenticated(actor_ctx)
    clave = payload.clave_idempotencia
    actor_id = actor_ctx.actor_id
    try:
        async with session.begin():
            await _prechequear_equipo(session, actor_ctx, equipo_id)
            previo = await _leer_reenvio_consumo(session, equipo_id, clave, actor_id)
            if previo is not None:
                response.status_code = 200
                return previo
            resultado = await transaccional.cerrar_consumo_directo(
                session,
                equipo_id=equipo_id,
                items=[item.model_dump() for item in payload.items],
                usuario=actor_id,
                observaciones=payload.observaciones,
                clave_idempotencia=clave,
                zona=REPORTES_TZ,
            )
            return await seguimientos_svc.obtener_consumo_cerrado(
                session, equipo_id, resultado["seguimiento_id"]
            )
    except BusinessRuleError as exc:
        if exc.code != transaccional.IDEMPOTENT_REPLAY:
            raise

    # El cierre concurrente ya confirmó su resultado. La transacción que
    # perdió la carrera se revirtió antes de volver a leerlo.
    async with session.begin():
        await _prechequear_equipo(session, actor_ctx, equipo_id)
        previo = await _leer_reenvio_consumo(session, equipo_id, clave, actor_id)
        if previo is None:
            raise BusinessRuleError(
                "Operación idempotente sin resultado registrado", status_code=409
            )
        response.status_code = 200
        return previo


@router.get("/{equipo_id}/seguimientos", response_model=SeguimientoListOut)
async def listar_seguimientos(
    equipo_id: int, session: SessionDep, actor_ctx: ActorDep
) -> SeguimientoListOut:
    """Historial de seguimientos del equipo (ABIERTA y CERRADA), más
    reciente primero. Aislamiento por integrante de equipo."""
    await _prechequear_equipo(session, actor_ctx, equipo_id)
    seguimientos = await seguimientos_svc.listar_seguimientos_equipo(
        session, equipo_id
    )
    return SeguimientoListOut(seguimientos=seguimientos)


@router.get(
    "/{equipo_id}/seguimientos/{seguimiento_id}", response_model=SeguimientoOut
)
async def obtener_seguimiento(
    equipo_id: int,
    seguimiento_id: int,
    session: SessionDep,
    actor_ctx: ActorDep,
) -> SeguimientoOut:
    """Seguimiento individual con verificación de pertenencia al equipo."""
    await _prechequear_equipo(session, actor_ctx, equipo_id)
    return await seguimientos_svc.obtener_seguimiento(
        session, equipo_id, seguimiento_id
    )


@router.post(
    "/{equipo_id}/seguimientos/{seguimiento_id}/cerrar",
    response_model=SeguimientoOut,
)
async def cerrar_seguimiento(
    equipo_id: int,
    seguimiento_id: int,
    payload: CerrarSeguimientoRequest,
    session: SessionDep,
    actor_ctx: ActorDep,
) -> SeguimientoOut:
    """Cierre con consumos delegado a fn_cerrar_seguimiento: exige una línea
    por material, valida cada consumo (0 ≤ consumido ≤ tomada), descuenta
    DIRECTAMENTE el consumido del inventario de la unidad bajo FOR UPDATE
    (el remanente no se mueve), audita 'SEGUIMIENTO_CERRADO' por línea y
    registra el Acta de Consumo en la MISMA transacción SQL. Clasificación
    404/409 por pre-chequeo; la autoridad transaccional permanece en
    PostgreSQL."""
    assert_authenticated(actor_ctx)
    async with session.begin():
        await _prechequear_equipo(session, actor_ctx, equipo_id)
        # Pre-chequeo de pertenencia al equipo (404 si no corresponde).
        await seguimientos_svc.obtener_seguimiento(
            session, equipo_id, seguimiento_id
        )
        await transaccional.cerrar_seguimiento(
            session,
            seguimiento_id=seguimiento_id,
            consumidos=[
                {
                    "material_id": c.material_id,
                    "cantidad_consumida": c.cantidad_consumida,
                }
                for c in payload.consumidos
            ],
            usuario=actor_ctx.actor_id,
            observaciones_cierre=payload.observaciones_cierre,
        )
        return await seguimientos_svc.obtener_seguimiento(
            session, equipo_id, seguimiento_id
        )
