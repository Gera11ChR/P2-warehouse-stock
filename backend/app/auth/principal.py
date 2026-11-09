"""Principal autenticado desde la sesión de control (REQ-AUTHN-001/008).

La identidad, la organización, el rol y los permisos se leen exclusivamente
de la base de control a partir de la cookie de sesión. Ningún header, query
o body puede seleccionar identidad u organización. Un principal de
plataforma no tiene organización ni contexto operativo.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.csrf import require_allowed_origin, verify_csrf
from app.auth.errors import AuthenticationError, CsrfError
from app.auth.permissions import (
    ROLE_PA,
    ROLE_SZ,
    ROLE_TC,
    VALID_ROLES,
    effective_permissions,
    permissions_for_role,
)
from app.auth.sessions import (
    SESSION_COOKIE_NAME,
    SessionPrincipal,
    validate_session,
)
from app.control.engine import get_control_session
from app.errors import AuthorizationError
from app.tenancy.errors import TenantRoutingError, TenantUnavailable


@dataclass(frozen=True)
class OrganizationInfo:
    id: str
    slug: str
    display_name: str
    state: str


@dataclass(frozen=True)
class Principal:
    account_id: str
    login: str
    display_name: str
    role: str
    organization_id: str | None
    organization: OrganizationInfo | None
    permissions: frozenset[str]
    persistent: bool
    elevated_until: datetime | None
    session_token: str
    mfa_enrolled: bool


@dataclass(frozen=True)
class PrincipalFields:
    organization: OrganizationInfo | None
    permissions: frozenset[str]
    mfa_enrolled: bool


def _session_required() -> AuthenticationError:
    return AuthenticationError(
        "Sesión requerida",
        code="AUTHENTICATION_REQUIRED",
        status_code=401,
    )


async def load_principal_fields(
    control: AsyncSession,
    *,
    account_id: str,
    login: str,
    role: str,
    organization_id: str | None,
) -> PrincipalFields:
    """Carga organización, permisos efectivos y presencia de TOTP.

    La organización debe existir y estar ACTIVE para roles operativos; un
    PA no tiene organización. Cualquier fallo es 403/503 seguro.
    """
    if role not in VALID_ROLES:
        raise AuthenticationError(
            "Identidad no válida",
            code="AUTHENTICATION_FAILED",
            status_code=401,
        )

    organization: OrganizationInfo | None = None
    if role != ROLE_PA:
        if not organization_id:
            raise AuthorizationError(
                "La cuenta no tiene organización",
                code="TENANT_CONTEXT_REQUIRED",
                actor=login,
            )
        row = (
            await control.execute(
                text(
                    "SELECT id::text, slug, display_name, state "
                    "FROM organizations WHERE id = :organization_id"
                ),
                {"organization_id": organization_id},
            )
        ).mappings().one_or_none()
        if row is None:
            raise AuthorizationError(
                "Organización no registrada",
                code="TENANT_NOT_REGISTERED",
                actor=login,
            )
        organization = OrganizationInfo(
            id=str(row["id"]),
            slug=str(row["slug"]),
            display_name=str(row["display_name"]),
            state=str(row["state"]),
        )
        if organization.state != "ACTIVE":
            raise AuthorizationError(
                "Organización no operativa",
                code="TENANT_NOT_ACTIVE",
                actor=login,
            )

    grants: set[str] = set()
    if role in {ROLE_SZ, ROLE_TC}:
        rows = await control.execute(
            text(
                "SELECT permission FROM account_permissions "
                "WHERE account_id = :account_id"
            ),
            {"account_id": account_id},
        )
        grants = {str(row[0]) for row in rows}
    permissions = (
        permissions_for_role(role)
        if role not in {ROLE_SZ, ROLE_TC}
        else effective_permissions(role, grants)
    )

    totp_row = (
        await control.execute(
            text(
                "SELECT totp_secret_enc IS NOT NULL AS enrolled "
                "FROM accounts WHERE id = :account_id"
            ),
            {"account_id": account_id},
        )
    ).mappings().one_or_none()
    if totp_row is None:
        raise AuthenticationError(
            "Identidad no válida",
            code="AUTHENTICATION_FAILED",
            status_code=401,
        )
    return PrincipalFields(
        organization=organization,
        permissions=permissions,
        mfa_enrolled=bool(totp_row["enrolled"]),
    )


def _principal_from_session(
    session: SessionPrincipal,
    fields: PrincipalFields,
    *,
    token: str,
) -> Principal:
    return Principal(
        account_id=session.account_id,
        login=session.login,
        display_name=session.display_name,
        role=session.role,
        organization_id=session.organization_id,
        organization=fields.organization,
        permissions=fields.permissions,
        persistent=session.persistent,
        elevated_until=session.elevated_until,
        session_token=token,
        mfa_enrolled=fields.mfa_enrolled,
    )


async def get_principal(
    request: Request,
    control: Annotated[AsyncSession, Depends(get_control_session)],
) -> Principal:
    """Dependencia única de identidad para rutas protegidas.

    Valida la sesión, la cuenta activa, los límites de vida, la organización
    ACTIVE y, en métodos no seguros, el token CSRF y el Origin. No abre
    ninguna conexión operativa de tenant.
    """
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        raise _session_required()

    try:
        session = await validate_session(control, token, touch=True)
        if request.method.upper() not in {"GET", "HEAD", "OPTIONS"}:
            require_allowed_origin(request.headers.get("origin"))
            await verify_csrf(
                control,
                token,
                request.headers.get("x-csrf-token", ""),
            )
        fields = await load_principal_fields(
            control,
            account_id=session.account_id,
            login=session.login,
            role=session.role,
            organization_id=session.organization_id,
        )
        await control.commit()
    except (AuthenticationError, AuthorizationError, CsrfError):
        raise
    except TenantRoutingError:
        raise
    except Exception as exc:
        raise TenantUnavailable(
            "Servicio de autenticación no disponible",
            code="CONTROL_UNAVAILABLE",
        ) from exc

    principal = _principal_from_session(session, fields, token=token)
    # Las denegaciones de autorización también pueden ocurrir dentro de los
    # handlers, después de esta dependencia. La auditoría solo usa identidad,
    # organización y metadatos de la solicitud, nunca el token de sesión.
    request.state.authenticated_principal = principal
    request.state.control_bind = control.bind
    return principal


def principal_from_session_fields(
    session: SessionPrincipal,
    fields: PrincipalFields,
    *,
    token: str,
) -> Principal:
    return _principal_from_session(session, fields, token=token)
