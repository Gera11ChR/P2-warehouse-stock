"""Gestión de BORRADORES de movimientos (TEAMS/DEVOL).

Este servicio crea/edita/elimina cabeceras en estado BORRADOR y sus detalles.
La validación de stock disponible, el descuento/incremento de inventario y la
auditoría crítica se ejecutan EXCLUSIVAMENTE en PostgreSQL vía
fn_procesar_movimiento / fn_cancelar_movimiento (ver services.transaccional).
"""

from typing import cast

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.errors import BusinessRuleError, MovimientoNotFoundError, MovimientoStateError
from app.models import (
    CatalogoMaterial,
    Equipo,
    MovimientoCabecera,
    MovimientoDetalle,
    Seccion,
)
from app.schemas.movimiento import (
    MovimientoBorradorCreate,
    MovimientoBorradorUpdate,
    MovimientoOut,
)
from app.security import (
    ActorContext,
    assert_equipo_access,
    equipos_visibles,
)


async def _validar_referencias(
    session: AsyncSession,
    payload: MovimientoBorradorCreate,
    *,
    actor_ctx: ActorContext | None = None,
) -> None:
    material_ids = {line.material_id for line in payload.detalle}
    activos = set(
        (
            await session.execute(
                select(CatalogoMaterial.id_lista).where(
                    CatalogoMaterial.id_lista.in_(material_ids),
                    CatalogoMaterial.is_active == True,  # noqa: E712
                )
            )
        ).scalars()
    )
    inexistentes = material_ids - activos
    if inexistentes:
        raise BusinessRuleError(
            "Material no encontrado en el catálogo activo",
            coordinates=[
                {"material_id": m} for m in sorted(inexistentes)
            ],
        )

    # Enrutamiento FO: la sección de ruteo única 'FO' se acepta aunque
    # is_active=FALSE (su stock vive en inventario_fibra). Solo las
    # secciones GENERAL exigen is_active=TRUE. Un almacen_id inexistente
    # responde "Sección origen/destino inexistente" (422).
    origenes: set[int] = set()
    if payload.tipo_movimiento == "TEAMS":
        # Multi-origen (0026): se validan TODOS los orígenes distintos.
        origenes = _origenes_de(payload)
        for origen_id in sorted(origenes):
            await _validar_origen(session, origen_id)
        equipo = await session.get(Equipo, payload.destino_equipo_id)
        if equipo is None:
            raise BusinessRuleError(
                "Unidad destino inexistente",
                coordinates=[{"destino_equipo_id": payload.destino_equipo_id}],
            )
    else:
        equipo = await session.get(Equipo, payload.origen_equipo_id)
        if equipo is None:
            raise BusinessRuleError(
                "Unidad origen inexistente",
                coordinates=[{"origen_equipo_id": payload.origen_equipo_id}],
            )
        seccion = await session.get(Seccion, payload.destino_almacen_id)
        if seccion is None or (
            seccion.tipo == "GENERAL" and not seccion.is_active
        ):
            raise BusinessRuleError(
                "Sección destino inexistente",
                coordinates=[{"destino_almacen_id": payload.destino_almacen_id}],
            )

    # T17: el extremo General/FO es siempre del tenant de la base operativa;
    # el extremo Unidad exige asignación explícita para SZ/TC. Se valida
    # después de las referencias para preservar la clasificación 422 de
    # inexistentes; el administrador recibe pase directo.
    if actor_ctx is not None and not actor_ctx.es_admin:
        equipo_requerido = (
            payload.destino_equipo_id
            if payload.tipo_movimiento == "TEAMS"
            else payload.origen_equipo_id
        )
        if equipo_requerido is not None:
            await assert_equipo_access(actor_ctx, session, equipo_requerido)


def _origenes_de(payload: MovimientoBorradorCreate) -> set[int]:
    """Orígenes efectivos de las líneas TEAMS (línea o, si no trae, cabecera)."""
    return {
        line.origen_almacen_id
        if line.origen_almacen_id is not None
        else cast(int, payload.origen_almacen_id)
        for line in payload.detalle
    }


async def _validar_origen(session: AsyncSession, origen_id: int) -> None:
    seccion = await session.get(Seccion, origen_id)
    if seccion is None or (seccion.tipo == "GENERAL" and not seccion.is_active):
        raise BusinessRuleError(
            "Sección origen inexistente",
            coordinates=[{"origen_almacen_id": origen_id}],
        )


def _aplicar_campos(
    cabecera: MovimientoCabecera, payload: MovimientoBorradorCreate
) -> None:
    cabecera.tipo_movimiento = payload.tipo_movimiento
    cabecera.destino_almacen_id = payload.destino_almacen_id
    cabecera.origen_equipo_id = payload.origen_equipo_id
    cabecera.destino_equipo_id = payload.destino_equipo_id
    cabecera.observaciones = payload.observaciones
    if payload.tipo_movimiento == "TEAMS":
        # Origen por línea (0026): la línea que no lo trae hereda el de la
        # cabecera; la cabecera queda con el origen común o NULL si es mixto.
        default = payload.origen_almacen_id
        lineas = [
            MovimientoDetalle(
                material_id=line.material_id,
                cantidad=line.cantidad,
                origen_almacen_id=(
                    line.origen_almacen_id
                    if line.origen_almacen_id is not None
                    else default
                ),
            )
            for line in payload.detalle
        ]
        cabecera.detalle = lineas
        cabecera.origen_almacen_id = _origen_comun(lineas)
    else:
        cabecera.origen_almacen_id = None
        cabecera.detalle = [
            MovimientoDetalle(material_id=line.material_id, cantidad=line.cantidad)
            for line in payload.detalle
        ]


def _origen_comun(lineas: list[MovimientoDetalle]) -> int | None:
    """Origen compartido por TODAS las líneas, o None si el carrito es mixto."""
    origenes = {line.origen_almacen_id for line in lineas}
    return next(iter(origenes)) if len(origenes) == 1 else None


async def _to_out(
    session: AsyncSession, cabecera: MovimientoCabecera
) -> MovimientoOut:
    await session.refresh(cabecera, attribute_names=["detalle"])
    return MovimientoOut.model_validate(cabecera, from_attributes=True)


async def _obtener(
    session: AsyncSession, movimiento_id: int
) -> MovimientoCabecera:
    cabecera = (
        await session.execute(
            select(MovimientoCabecera)
            .options(selectinload(MovimientoCabecera.detalle))
            .where(MovimientoCabecera.id == movimiento_id)
        )
    ).scalar_one_or_none()
    if cabecera is None:
        raise MovimientoNotFoundError(movimiento_id)
    return cabecera


def _movimiento_visible(
    cabecera: MovimientoCabecera, solo_equipos: set[int] | None
) -> bool:
    """El extremo Unidad del movimiento debe estar asignado; None = OA."""
    if solo_equipos is None:
        return True
    if cabecera.tipo_movimiento == "TEAMS":
        return cabecera.destino_equipo_id in solo_equipos
    if cabecera.tipo_movimiento == "DEVOL":
        return cabecera.origen_equipo_id in solo_equipos
    return False


async def _visibles_de(
    session: AsyncSession, actor_ctx: ActorContext | None
) -> set[int] | None:
    if actor_ctx is None or actor_ctx.es_admin:
        return None
    return await equipos_visibles(actor_ctx, session)


async def assert_movimiento_access(
    session: AsyncSession,
    movimiento_id: int,
    actor_ctx: ActorContext,
) -> None:
    """Procesar/editar/eliminar exige el extremo Unidad asignado.

    Un movimiento ajeno se comporta como inexistente (404): no se revela su
    existencia ni su contenido.
    """
    cabecera = await _obtener(session, movimiento_id)
    if not _movimiento_visible(cabecera, await _visibles_de(session, actor_ctx)):
        raise MovimientoNotFoundError(movimiento_id)


async def crear_borrador(
    session: AsyncSession,
    payload: MovimientoBorradorCreate,
    *,
    actor: str,
    actor_ctx: ActorContext | None = None,
) -> MovimientoOut:
    await _validar_referencias(session, payload, actor_ctx=actor_ctx)
    cabecera = MovimientoCabecera(usuario=actor, estado="BORRADOR")
    _aplicar_campos(cabecera, payload)
    session.add(cabecera)
    await session.flush()
    return await _to_out(session, cabecera)


async def listar(
    session: AsyncSession,
    *,
    estado: str | None = None,
    tipo_movimiento: str | None = None,
    solo_equipos: set[int] | None = None,
) -> list[MovimientoOut]:
    stmt = select(MovimientoCabecera).options(
        selectinload(MovimientoCabecera.detalle)
    )
    if estado:
        stmt = stmt.where(MovimientoCabecera.estado == estado)
    if tipo_movimiento:
        stmt = stmt.where(MovimientoCabecera.tipo_movimiento == tipo_movimiento)
    if solo_equipos is not None:
        if not solo_equipos:
            return []
        stmt = stmt.where(
            or_(
                and_(
                    MovimientoCabecera.tipo_movimiento == "TEAMS",
                    MovimientoCabecera.destino_equipo_id.in_(solo_equipos),
                ),
                and_(
                    MovimientoCabecera.tipo_movimiento == "DEVOL",
                    MovimientoCabecera.origen_equipo_id.in_(solo_equipos),
                ),
            )
        )
    stmt = stmt.order_by(MovimientoCabecera.id.desc())
    cabeceras = (await session.execute(stmt)).scalars().all()
    return [await _to_out(session, c) for c in cabeceras]


async def obtener(
    session: AsyncSession,
    movimiento_id: int,
    *,
    solo_equipos: set[int] | None = None,
) -> MovimientoOut:
    cabecera = await _obtener(session, movimiento_id)
    if not _movimiento_visible(cabecera, solo_equipos):
        raise MovimientoNotFoundError(movimiento_id)
    return await _to_out(session, cabecera)


async def actualizar_borrador(
    session: AsyncSession,
    movimiento_id: int,
    payload: MovimientoBorradorUpdate,
    *,
    actor: str,
    actor_ctx: ActorContext | None = None,
) -> MovimientoOut:
    cabecera = await _obtener(session, movimiento_id)
    if not _movimiento_visible(
        cabecera, await _visibles_de(session, actor_ctx)
    ):
        raise MovimientoNotFoundError(movimiento_id)
    if cabecera.estado != "BORRADOR":
        raise MovimientoStateError(
            movimiento_id, estado=cabecera.estado, operacion="editar"
        )
    if payload.observaciones is not None:
        cabecera.observaciones = payload.observaciones
    if payload.detalle is not None:
        material_ids = {line.material_id for line in payload.detalle}
        activos = set(
            (
                await session.execute(
                    select(CatalogoMaterial.id_lista).where(
                        CatalogoMaterial.id_lista.in_(material_ids),
                        CatalogoMaterial.is_active == True,  # noqa: E712
                    )
                )
            ).scalars()
        )
        inexistentes = material_ids - activos
        if inexistentes:
            raise BusinessRuleError(
                "Material no encontrado en el catálogo activo",
                coordinates=[
                    {"material_id": m} for m in sorted(inexistentes)
                ],
            )
        if cabecera.tipo_movimiento == "TEAMS":
            previos = {d.material_id: d.origen_almacen_id for d in cabecera.detalle}
            lineas = []
            for line in payload.detalle:
                origen = (
                    line.origen_almacen_id
                    or previos.get(line.material_id)
                    or cabecera.origen_almacen_id
                )
                if origen is None:
                    raise BusinessRuleError(
                        "La línea no tiene sección de origen",
                        coordinates=[{"material_id": line.material_id}],
                    )
                lineas.append(
                    MovimientoDetalle(
                        material_id=line.material_id,
                        cantidad=line.cantidad,
                        origen_almacen_id=origen,
                    )
                )
            origenes = {linea.origen_almacen_id for linea in lineas}
            for origen_id in sorted(cast(set[int], origenes)):
                await _validar_origen(session, origen_id)
            cabecera.detalle = lineas
            cabecera.origen_almacen_id = _origen_comun(lineas)
        else:
            if any(line.origen_almacen_id is not None for line in payload.detalle):
                raise BusinessRuleError(
                    "DEVOL no admite origen_almacen_id por línea"
                )
            cabecera.detalle = [
                MovimientoDetalle(material_id=line.material_id, cantidad=line.cantidad)
                for line in payload.detalle
            ]
    await session.flush()
    return await _to_out(session, cabecera)


async def eliminar_borrador(
    session: AsyncSession,
    movimiento_id: int,
    *,
    actor: str,
    actor_ctx: ActorContext | None = None,
) -> None:
    cabecera = await _obtener(session, movimiento_id)
    if not _movimiento_visible(
        cabecera, await _visibles_de(session, actor_ctx)
    ):
        raise MovimientoNotFoundError(movimiento_id)
    if cabecera.estado != "BORRADOR":
        raise MovimientoStateError(
            movimiento_id, estado=cabecera.estado, operacion="eliminar"
        )
    await session.delete(cabecera)
    await session.flush()
