"""Principal autenticado, autorización por ruta y scopes existentes (T16).

La identidad proviene exclusivamente de `get_principal` (cookie de sesión
validada contra la base de control). `authorize` consulta
`ROUTE_PERMISSIONS` con default deny y aplica la elevación TOTP cuando la
ruta está marcada. Los helpers de scope existentes se conservan hasta que
T17 los sustituya por asignaciones de Unidad.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.errors import MfaRequiredError
from app.auth.permissions import (
    ROLE_OA,
    is_public_route,
    route_permissions,
    route_requires_mfa,
)
from app.auth.principal import Principal, get_principal
from app.errors import AuthorizationError
from app.models import EquipoIntegrante

PrincipalDep = Annotated[Principal, Depends(get_principal)]


@dataclass(frozen=True)
class ActorContext:
    actor_id: str
    scoped_almacen_ids: frozenset[int] = field(default_factory=frozenset)
    es_admin: bool = False
    account_id: str | None = None
    role: str | None = None
    permissions: frozenset[str] = field(default_factory=frozenset)
    organization_id: str | None = None


async def get_current_actor(principal: PrincipalDep) -> ActorContext:
    """Adapta el principal autenticado al contexto que usan los handlers."""
    return ActorContext(
        actor_id=principal.login,
        scoped_almacen_ids=frozenset(),
        es_admin=principal.role == ROLE_OA,
        account_id=principal.account_id,
        role=principal.role,
        permissions=principal.permissions,
        organization_id=principal.organization_id,
    )


async def authorize(
    request: Request,
    principal: PrincipalDep,
) -> None:
    """Default deny por ruta; comprueba permiso y elevación MFA."""
    route = request.scope.get("route")
    path = getattr(route, "path", None) or request.url.path
    if not path.startswith("/api/v1"):
        path = "/api/v1" + path
    method = request.method.upper()
    if is_public_route(method, path):
        return

    required = route_permissions(method, path)
    if required is None:
        raise AuthorizationError(
            "Ruta no autorizada",
            code="ROUTE_NOT_ALLOWED",
            actor=principal.login,
        )
    if not (principal.permissions & required):
        raise AuthorizationError(
            "Permiso insuficiente",
            code="PERMISSION_DENIED",
            actor=principal.login,
        )
    if route_requires_mfa(method, path):
        now = datetime.now(timezone.utc)
        if (
            principal.elevated_until is None
            or principal.elevated_until <= now
        ):
            raise MfaRequiredError()


def assert_scope(actor_ctx: ActorContext, required: set[int]) -> None:
    """Default-deny legacy por sección; T17 lo sustituye por Unidad."""
    if actor_ctx.es_admin:
        return
    missing = required - set(actor_ctx.scoped_almacen_ids)
    if missing:
        raise AuthorizationError(
            "Actor sin alcance sobre las secciones requeridas",
            actor=actor_ctx.actor_id,
            required_scope=[str(m) for m in sorted(missing)],
        )


def assert_authenticated(actor_ctx: ActorContext) -> None:
    """Identidad operativa con al menos un scope legacy (T17 lo reemplaza)."""
    if actor_ctx.es_admin:
        return
    if not actor_ctx.scoped_almacen_ids:
        raise AuthorizationError(
            "Actor sin alcance de sección asignado",
            actor=actor_ctx.actor_id,
        )


def require_admin(actor_ctx: ActorContext) -> None:
    if not actor_ctx.es_admin:
        raise AuthorizationError(
            "Se requiere rol administrador",
            actor=actor_ctx.actor_id,
        )


async def assert_equipo_access(
    actor_ctx: ActorContext,
    session: AsyncSession,
    equipo_id: int,
) -> None:
    """Aislamiento legacy por integrante; T17 lo migra a account_id."""
    if actor_ctx.es_admin:
        return
    es_integrante = (
        await session.execute(
            select(EquipoIntegrante.id)
            .where(
                EquipoIntegrante.equipo_id == equipo_id,
                EquipoIntegrante.usuario == actor_ctx.actor_id,
            )
            .limit(1)
        )
    ).scalar()
    if not es_integrante:
        raise AuthorizationError(
            "El actor no tiene acceso a esta unidad",
            actor=actor_ctx.actor_id,
        )


async def equipos_visibles(
    actor_ctx: ActorContext, session: AsyncSession
) -> set[int] | None:
    """Equipos visibles legacy; None = todos (OA)."""
    if actor_ctx.es_admin:
        return None
    rows = (
        await session.execute(
            select(EquipoIntegrante.equipo_id).where(
                EquipoIntegrante.usuario == actor_ctx.actor_id
            )
        )
    ).scalars()
    return set(rows)
