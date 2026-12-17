"""Endpoints HTTP de autenticación local y elevación TOTP (T16).

`/auth/login` es público; el resto exige sesión. La respuesta de login/me
incluye organización, rol, permisos y token CSRF en memoria. La cookie de
sesión es opaca, HttpOnly, SameSite=Strict y Secure en producción.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.authentication import authenticate_login
from app.auth.csrf import rotate_csrf_token
from app.auth.errors import AuthenticationError, MfaEnrollmentRequiredError, MfaError
from app.auth.permissions import ADMIN_ROLES
from app.auth.principal import (
    Principal,
    get_principal,
    load_principal_fields,
    principal_from_session_fields,
)
from app.auth.sessions import (
    SESSION_COOKIE_NAME,
    SessionPrincipal,
    create_session,
    revoke_session,
    session_cookie,
)
from app.auth.totp import verify_totp
from app.config import ENV
from app.control.audit import SecurityEventKind, write_security_event
from app.control.engine import get_control_session
from app.errors import AuthorizationError
from app.schemas.auth import (
    AccountOut,
    AuthResponse,
    LoginRequest,
    MeResponse,
    OrganizationOut,
    TotpVerifyRequest,
    TotpVerifyResponse,
)
from app.tenancy.errors import TenantRoutingError

router = APIRouter(prefix="/auth", tags=["auth"])

ControlDep = Annotated[AsyncSession, Depends(get_control_session)]
PrincipalDep = Annotated[Principal, Depends(get_principal)]


def _secure_cookie(request: Request) -> bool:
    return ENV == "production" or request.url.scheme == "https"


def _auth_response(
    principal: Principal, csrf_token: str
) -> AuthResponse:
    return AuthResponse(
        account=AccountOut(
            id=principal.account_id,
            login=principal.login,
            display_name=principal.display_name,
        ),
        role=principal.role,
        organization=(
            OrganizationOut(
                id=principal.organization.id,
                slug=principal.organization.slug,
                display_name=principal.organization.display_name,
            )
            if principal.organization is not None
            else None
        ),
        permissions=sorted(principal.permissions),
        csrf_token=csrf_token,
        mfa_enrolled=principal.mfa_enrolled,
    )


@router.post("/login", response_model=AuthResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    control: ControlDep,
) -> AuthResponse:
    source = request.client.host if request.client else "unknown"
    try:
        account = await authenticate_login(
            control,
            login=payload.login,
            password=payload.password,
            source=source,
        )
    except AuthenticationError:
        await control.commit()
        raise
    # La auditoría del intento exitoso se conserva aunque la organización
    # no esté operativa.
    await control.commit()

    try:
        fields = await load_principal_fields(
            control,
            account_id=account.id,
            login=account.login,
            role=account.role,
            organization_id=account.organization_id,
        )
        mfa_pending = account.role in ADMIN_ROLES
        if mfa_pending:
            if not fields.mfa_enrolled:
                await write_security_event(
                    control,
                    event=SecurityEventKind.AUTHENTICATION,
                    actor=account.login,
                    result="denied",
                    organization_id=account.organization_id,
                    target=account.id,
                    details={"reason": "mfa_not_enrolled"},
                )
                await control.commit()
                raise MfaEnrollmentRequiredError()
            fields = replace(fields, permissions=frozenset())
        issued = await create_session(
            control,
            account.id,
            persistent=payload.persistent,
            previous_token=request.cookies.get(SESSION_COOKIE_NAME),
            mfa_pending=mfa_pending,
        )
        await control.commit()
    except (AuthorizationError, TenantRoutingError):
        await control.commit()
        raise
    except Exception:
        await control.rollback()
        raise

    session = SessionPrincipal(
        account_id=account.id,
        login=account.login,
        display_name=account.display_name,
        role=account.role,
        organization_id=account.organization_id,
        persistent=issued.persistent,
        created_at=issued.created_at,
        last_seen_at=issued.last_seen_at,
        expires_at=issued.expires_at,
        elevated_until=None,
        mfa_pending=mfa_pending,
    )
    principal = principal_from_session_fields(
        session, fields, token=issued.token
    )
    response.set_cookie(
        **session_cookie(
            issued.token,
            persistent=payload.persistent,
            secure=_secure_cookie(request),
        )
    )
    return _auth_response(principal, issued.csrf_token)


@router.get("/me", response_model=MeResponse)
async def me(
    principal: PrincipalDep,
    control: ControlDep,
) -> MeResponse:
    csrf_token = await rotate_csrf_token(
        control, principal.session_token
    )
    await control.commit()
    base = _auth_response(principal, csrf_token)
    return MeResponse(
        **base.model_dump(),
        elevated_until=principal.elevated_until,
    )


@router.post("/logout", status_code=204)
async def logout(
    request: Request,
    principal: PrincipalDep,
    control: ControlDep,
) -> Response:
    await revoke_session(
        control,
        principal.session_token,
        actor=principal.login,
        reason="logout",
    )
    await control.commit()
    result = Response(status_code=204)
    result.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        secure=_secure_cookie(request),
        httponly=True,
        samesite="strict",
    )
    from app.auth.account_capability import COOKIE_NAME, COOKIE_PATH

    result.delete_cookie(COOKIE_NAME, path=COOKIE_PATH, secure=_secure_cookie(request),
                         httponly=True, samesite="strict")
    return result


@router.post("/totp/verify", response_model=TotpVerifyResponse)
async def totp_verify(
    payload: TotpVerifyRequest,
    request: Request,
    response: Response,
    principal: PrincipalDep,
    control: ControlDep,
) -> TotpVerifyResponse:
    try:
        elevation = await verify_totp(
            control,
            principal.session_token,
            payload.code,
        )
    except MfaError:
        # El contador, la retirada de elevación y la auditoría forman parte
        # del rechazo y deben sobrevivir a la respuesta HTTP de error.
        await control.commit()
        raise
    await control.commit()
    session_token = principal.session_token
    if elevation.issued is not None:
        session_token = elevation.issued.token
        response.set_cookie(
            **session_cookie(
                session_token,
                persistent=elevation.issued.persistent,
                secure=_secure_cookie(request),
            )
        )
    if principal.role == "OA" and principal.organization_id is not None:
        from app.auth.account_capability import COOKIE_NAME, COOKIE_PATH, issue_capability

        response.set_cookie(
            key=COOKIE_NAME,
            value=issue_capability(account_id=principal.account_id,
                                   organization_id=principal.organization_id,
                                   session_token=session_token,
                                   expires_at=elevation.elevated_until),
            httponly=True, secure=_secure_cookie(request), samesite="strict",
            path=COOKIE_PATH, max_age=elevation.ttl_seconds,
        )
    return TotpVerifyResponse(
        elevated_until=elevation.elevated_until,
        ttl_seconds=elevation.ttl_seconds,
    )
