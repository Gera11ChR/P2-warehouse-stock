"""Notificaciones visibles y estado personal en la base del tenant."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.principal import Principal, get_principal
from app.db import get_session
from app.errors import BusinessRuleError
from app.schemas.notificacion import NotificacionOut, NotificacionesOut
from app.services.notificaciones import notificaciones_visibles

router = APIRouter(prefix="/notificaciones", tags=["notificaciones"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]
PrincipalDep = Annotated[Principal, Depends(get_principal)]


def _no_encontrada() -> BusinessRuleError:
    return BusinessRuleError(
        "Notificación no encontrada", code="NOTIFICACION_NO_ENCONTRADA", status_code=404
    )


async def _visible(session: AsyncSession, principal: Principal, aviso_id: str) -> NotificacionOut:
    visibles = await notificaciones_visibles(session, principal, notificacion_id=aviso_id)
    if not visibles.items:
        raise _no_encontrada()
    return visibles.items[0]


def _clave(aviso: NotificacionOut, principal: Principal) -> dict:
    prefijo, referencia = aviso.id.split("-")
    return {
        "account_id": principal.account_id,
        "tipo": "STOCK" if prefijo == "s" else "TRANSFERENCIA",
        "ref_id": int(referencia),
    }


@router.get("", response_model=NotificacionesOut)
async def listar_notificaciones(session: SessionDep, principal: PrincipalDep) -> NotificacionesOut:
    return await notificaciones_visibles(session, principal)


@router.post("/{notificacion_id}/leida", response_model=NotificacionOut)
async def marcar_leida(
    notificacion_id: str, session: SessionDep, principal: PrincipalDep
) -> NotificacionOut:
    async with session.begin():
        aviso = await _visible(session, principal, notificacion_id)
        resultado = await session.execute(text("""
            INSERT INTO notificaciones_estado_usuario AS estado (account_id, tipo, ref_id, leida_en)
            VALUES (:account_id, :tipo, :ref_id, now())
            ON CONFLICT (account_id, tipo, ref_id) DO UPDATE
            SET leida_en = COALESCE(estado.leida_en, EXCLUDED.leida_en)
            WHERE estado.eliminada_en IS NULL
            RETURNING ref_id
        """), _clave(aviso, principal))
        if resultado.scalar_one_or_none() is None:
            raise _no_encontrada()
    return aviso.model_copy(update={"leida": True})


@router.delete("/{notificacion_id}", status_code=204)
async def eliminar_notificacion(
    notificacion_id: str, session: SessionDep, principal: PrincipalDep
) -> Response:
    async with session.begin():
        aviso = await _visible(session, principal, notificacion_id)
        if not aviso.leida:
            raise BusinessRuleError(
                "La notificación debe estar leída para eliminarla",
                code="NOTIFICACION_NO_LEIDA",
                status_code=409,
            )
        resultado = await session.execute(text("""
            UPDATE notificaciones_estado_usuario SET eliminada_en = now()
            WHERE account_id = :account_id AND tipo = :tipo AND ref_id = :ref_id
              AND leida_en IS NOT NULL AND eliminada_en IS NULL
            RETURNING ref_id
        """), _clave(aviso, principal))
        if resultado.scalar_one_or_none() is None:
            raise _no_encontrada()
    return Response(status_code=204)
