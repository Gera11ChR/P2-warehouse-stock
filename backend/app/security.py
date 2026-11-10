"""Principal autenticado, autorización por ruta y scope por Unidad (T17).

La identidad proviene exclusivamente de `get_principal` (cookie de sesión
validada contra la base de control). `authorize` consulta
`ROUTE_PERMISSIONS` con default deny y aplica la elevación TOTP cuando la
ruta está marcada. El scope operativo de SZ/TC se resuelve exclusivamente
por las asignaciones Unidad→cuenta (`equipos_integrantes.account_id`); el
concepto legado de scope por sección ya no participa en la autorización.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.errors import MfaRequiredError
from app.auth.permissions import (
    ROLE_OA,
    ROLE_PA,
    ROUTES_REQUIRE_ALL_PERMISSIONS,
    VALID_ROLES,
    is_public_route,
    route_permissions,
    route_requires_mfa,
)
from app.auth.principal import Principal, get_principal
from app.errors import AuthorizationError
from app.models import EquipoIntegrante

PrincipalDep = Annotated[Principal, Depends(get_principal)]

# T20/E01: preserve the established machine-readable denial contract on
# these verified existing routes for operational identities only. PA has
# no legacy operational counterpart. Other S01/unknown-route errors keep
# their distinct codes; authentication, grants, MFA and scope are unchanged.
_LEGACY_PERMISSION_ERROR_ROUTES = frozenset({
    ("POST", "/api/v1/catalogo"),
    ("GET", "/api/v1/inventario/resumen-general"),
})


# T20/E03+E04: openspec.yaml documents AUTHORIZATION_FAILED for a catalog
# PATCH (E03) and an FO material PATCH (E04, lines 1360-1361) whose payload
# explicitly contains `valor_unitario` (null included). Only these exact
# routes, only for operational identities already denied.
_VALOR_UNITARIO_GATE_ROUTES = frozenset({
    ("PATCH", "/api/v1/catalogo/{id_lista}"),
    ("PATCH", "/api/v1/fibra/materiales/{material_id}"),
})


async def _payload_has_valor_unitario(request: Request) -> bool:
    """True if the top-level JSON object explicitly has `valor_unitario`.

    Uses Starlette's cached `Request.json()` (FastAPI has already read and
    cached the body before dependencies run); the stream is not consumed
    again. Any unreadable/non-object payload counts as absent.
    """
    try:
        body = await request.json()
    except Exception:
        return False
    return isinstance(body, dict) and "valor_unitario" in body


@dataclass(frozen=True)
class ActorContext:
    actor_id: str
    es_admin: bool = False
    account_id: str | None = None
    role: str | None = None
    permissions: frozenset[str] = field(default_factory=frozenset)
    organization_id: str | None = None


async def get_current_actor(principal: PrincipalDep) -> ActorContext:
    """Adapta el principal autenticado al contexto que usan los handlers."""
    return ActorContext(
        actor_id=principal.login,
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
    if (
        not (principal.permissions & required)
        or ((method, path) in ROUTES_REQUIRE_ALL_PERMISSIONS
            and not required <= principal.permissions)
    ):
        legacy_code = principal.role != ROLE_PA and (
            (method, path) in _LEGACY_PERMISSION_ERROR_ROUTES
            or (
                (method, path) in _VALOR_UNITARIO_GATE_ROUTES
                and await _payload_has_valor_unitario(request)
            )
        )
        raise AuthorizationError(
            "Permiso insuficiente",
            code=("AUTHORIZATION_FAILED" if legacy_code
                  else "PERMISSION_DENIED"),
            actor=principal.login,
        )
    if route_requires_mfa(method, path):
        now = datetime.now(timezone.utc)
        if (
            principal.elevated_until is None
            or principal.elevated_until <= now
        ):
            raise MfaRequiredError()


def _account_uuid(actor_ctx: ActorContext) -> UUID | None:
    """Convierte la cuenta del principal; una identidad inválida no autoriza."""
    if not actor_ctx.account_id:
        return None
    try:
        return UUID(str(actor_ctx.account_id))
    except (AttributeError, TypeError, ValueError):
        return None


def assert_authenticated(actor_ctx: ActorContext) -> None:
    """La sesión debe representar un rol válido; el permiso lo fija la ruta."""
    if actor_ctx.role not in VALID_ROLES:
        raise AuthorizationError(
            "Identidad no válida",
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
    """Unidad asignada a la cuenta; OA conserva el pase transversal."""
    if actor_ctx.es_admin:
        return
    account_id = _account_uuid(actor_ctx)
    if account_id is None:
        raise AuthorizationError(
            "El actor no tiene acceso a esta unidad",
            actor=actor_ctx.actor_id,
        )
    es_integrante = (
        await session.execute(
            select(EquipoIntegrante.id)
            .where(
                EquipoIntegrante.equipo_id == equipo_id,
                EquipoIntegrante.account_id == account_id,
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
    """Unidades asignadas a la cuenta; None = todas para OA."""
    if actor_ctx.es_admin:
        return None
    account_id = _account_uuid(actor_ctx)
    if account_id is None:
        return set()
    rows = (
        await session.execute(
            select(EquipoIntegrante.equipo_id).where(
                EquipoIntegrante.account_id == account_id
            )
        )
    ).scalars()
    return set(rows)
