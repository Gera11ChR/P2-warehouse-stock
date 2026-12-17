"""Sesiones opacas, caducidad y cookie (REQ-AUTHN-004/006, plan §3.4).

La sesión vive exclusivamente en la base de control. El cliente recibe un
token opaco y un token CSRF; la base guarda solo sus SHA-256. La validación
comprueba en cada petición la revocación, la cuenta activa, la inactividad
y el límite absoluto. Los fallos comparten un mensaje genérico.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.errors import AuthenticationError
from app.auth.tokens import generate_opaque_token, hash_opaque_token
from app.config import (
    CSRF_TOKEN_BYTES,
    PERSISTENT_SESSION_ABSOLUTE_SECONDS,
    PERSISTENT_SESSION_IDLE_SECONDS,
    SESSION_ABSOLUTE_SECONDS,
    SESSION_IDLE_SECONDS,
)
from app.control.audit import SecurityEventKind, write_security_event

SESSION_COOKIE_NAME = "p2_session"
SESSION_COOKIE_PATH = "/"
SESSION_COOKIE_SAMESITE = "strict"
MFA_LOGIN_PENDING_SECONDS = 300


@dataclass(frozen=True)
class AccountRecord:
    id: str
    login: str
    display_name: str
    role: str
    organization_id: str | None
    active: bool


@dataclass(frozen=True)
class IssuedSession:
    token: str
    csrf_token: str
    account_id: str
    persistent: bool
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime


@dataclass(frozen=True)
class SessionPrincipal:
    account_id: str
    login: str
    display_name: str
    role: str
    organization_id: str | None
    persistent: bool
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    elevated_until: datetime | None
    mfa_pending: bool


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _session_failure() -> AuthenticationError:
    return AuthenticationError(
        "Sesión inválida o expirada",
        code="SESSION_INVALID",
        status_code=401,
    )


def _lifetimes(persistent: bool) -> tuple[int, int]:
    if persistent:
        return (
            PERSISTENT_SESSION_IDLE_SECONDS,
            PERSISTENT_SESSION_ABSOLUTE_SECONDS,
        )
    return SESSION_IDLE_SECONDS, SESSION_ABSOLUTE_SECONDS


async def _load_active_account(
    session: AsyncSession, account_id: str
) -> AccountRecord:
    row = (
        await session.execute(
            text(
                "SELECT id::text, login, display_name, role, "
                "organization_id::text, active "
                "FROM accounts WHERE id = :account_id"
            ),
            {"account_id": account_id},
        )
    ).mappings().one_or_none()
    if row is None or not bool(row["active"]):
        raise _session_failure()
    return AccountRecord(
        id=str(row["id"]),
        login=str(row["login"]),
        display_name=str(row["display_name"]),
        role=str(row["role"]),
        organization_id=(
            str(row["organization_id"])
            if row["organization_id"] is not None
            else None
        ),
        active=bool(row["active"]),
    )


async def create_session(
    session: AsyncSession,
    account_id: str,
    *,
    persistent: bool = False,
    previous_token: str | None = None,
    now: datetime | None = None,
    mfa_pending: bool = False,
) -> IssuedSession:
    """Crea una sesión nueva y revoca el identificador previo si existe."""
    current = now or _utcnow()
    account = await _load_active_account(session, account_id)

    if previous_token:
        await session.execute(
            text(
                "UPDATE sessions SET revoked_at = :now "
                "WHERE token_hash = :token_hash "
                "AND account_id = :account_id AND revoked_at IS NULL"
            ),
            {
                "now": current,
                "token_hash": hash_opaque_token(previous_token),
                "account_id": account.id,
            },
        )

    token = generate_opaque_token()
    csrf_token = generate_opaque_token(CSRF_TOKEN_BYTES)
    _, absolute_seconds = _lifetimes(persistent)
    expires_at = current + timedelta(seconds=absolute_seconds)

    await session.execute(
        text(
            "INSERT INTO sessions "
            "(token_hash, account_id, csrf_hash, persistent, "
            "created_at, last_seen_at, expires_at, mfa_pending) "
            "VALUES (:token_hash, :account_id, :csrf_hash, :persistent, "
            ":created_at, :last_seen_at, :expires_at, :mfa_pending)"
        ),
        {
            "token_hash": hash_opaque_token(token),
            "account_id": account.id,
            "csrf_hash": hash_opaque_token(csrf_token),
            "persistent": persistent,
            "created_at": current,
            "last_seen_at": current,
            "expires_at": expires_at,
            "mfa_pending": mfa_pending,
        },
    )
    await write_security_event(
        session,
        event=SecurityEventKind.SESSION,
        actor=account.login,
        result="success",
        organization_id=account.organization_id,
        target=account.id,
        details={
            "persistent": persistent,
            "rotated": previous_token is not None,
        },
    )
    return IssuedSession(
        token=token,
        csrf_token=csrf_token,
        account_id=account.id,
        persistent=persistent,
        created_at=current,
        last_seen_at=current,
        expires_at=expires_at,
    )


async def validate_session(
    session: AsyncSession,
    token: str,
    *,
    now: datetime | None = None,
    touch: bool = True,
) -> SessionPrincipal:
    """Valida una sesión y devuelve el principal; falla de forma genérica."""
    current = now or _utcnow()
    try:
        token_hash = hash_opaque_token(token)
    except ValueError:
        raise _session_failure() from None

    row = (
        await session.execute(
            text(
                "SELECT s.account_id::text, s.persistent, s.created_at, "
                "s.last_seen_at, s.expires_at, s.revoked_at, "
                "s.elevated_until, s.mfa_pending, a.login, a.display_name, a.role, "
                "a.organization_id::text, a.active "
                "FROM sessions s JOIN accounts a ON a.id = s.account_id "
                "WHERE s.token_hash = :token_hash"
            ),
            {"token_hash": token_hash},
        )
    ).mappings().one_or_none()
    if _is_invalid_session(row, current):
        raise _session_failure()

    assert row is not None
    if touch:
        updated = await session.execute(
            text(
                "UPDATE sessions SET last_seen_at = :now "
                "WHERE token_hash = :token_hash AND revoked_at IS NULL "
                "RETURNING account_id"
            ),
            {"now": current, "token_hash": token_hash},
        )
        if updated.fetchone() is None:
            raise _session_failure()

    return SessionPrincipal(
        account_id=str(row["account_id"]),
        login=str(row["login"]),
        display_name=str(row["display_name"]),
        role=str(row["role"]),
        organization_id=(
            str(row["organization_id"])
            if row["organization_id"] is not None
            else None
        ),
        persistent=bool(row["persistent"]),
        created_at=row["created_at"],
        last_seen_at=current if touch else row["last_seen_at"],
        expires_at=row["expires_at"],
        elevated_until=row["elevated_until"],
        mfa_pending=bool(row["mfa_pending"]),
    )


def _is_invalid_session(
    row: Any, current: datetime
) -> bool:
    if row is None:
        return True
    if row["revoked_at"] is not None:
        return True
    if not bool(row["active"]):
        return True
    if row["mfa_pending"] and current >= row["created_at"] + timedelta(
        seconds=MFA_LOGIN_PENDING_SECONDS
    ):
        return True
    idle_seconds, _ = _lifetimes(bool(row["persistent"]))
    if current - row["last_seen_at"] > timedelta(seconds=idle_seconds):
        return True
    return current >= row["expires_at"]


async def revoke_session(
    session: AsyncSession,
    token: str,
    *,
    actor: str | None = None,
    reason: str = "logout",
    audit: bool = True,
    now: datetime | None = None,
) -> bool:
    """Revoca una sesión por su token; devuelve si existía activa."""
    current = now or _utcnow()
    try:
        token_hash = hash_opaque_token(token)
    except ValueError:
        return False
    row = (
        await session.execute(
            text(
                "UPDATE sessions s SET revoked_at = :now "
                "FROM accounts a "
                "WHERE a.id = s.account_id "
                "AND s.token_hash = :token_hash "
                "AND s.revoked_at IS NULL "
                "RETURNING s.account_id::text, "
                "a.organization_id::text"
            ),
            {"now": current, "token_hash": token_hash},
        )
    ).fetchone()
    if row is None:
        return False
    if audit:
        await write_security_event(
            session,
            event=SecurityEventKind.SESSION,
            actor=actor or "system",
            result="success",
            organization_id=row[1],
            target=str(row[0]),
            details={"reason": reason},
        )
    return True


async def revoke_account_sessions(
    session: AsyncSession,
    account_id: str,
    *,
    actor: str,
    reason: str = "deactivated",
    audit: bool = True,
    now: datetime | None = None,
) -> int:
    """Revoca todas las sesiones activas de una cuenta."""
    current = now or _utcnow()
    organization_id = (
        await session.execute(
            text(
                "SELECT organization_id::text FROM accounts "
                "WHERE id = :account_id"
            ),
            {"account_id": account_id},
        )
    ).scalar_one_or_none()
    rows = (
        await session.execute(
            text(
                "UPDATE sessions SET revoked_at = :now "
                "WHERE account_id = :account_id AND revoked_at IS NULL "
                "RETURNING account_id::text"
            ),
            {"now": current, "account_id": account_id},
        )
    ).fetchall()
    if audit and rows:
        await write_security_event(
            session,
            event=SecurityEventKind.SESSION,
            actor=actor,
            result="success",
            organization_id=organization_id,
            target=account_id,
            details={"reason": reason, "revoked": len(rows)},
        )
    return len(rows)


def session_cookie(
    token: str,
    *,
    persistent: bool,
    secure: bool,
) -> dict[str, Any]:
    """Parámetros de cookie aprobados para ``Response.set_cookie``."""
    return {
        "key": SESSION_COOKIE_NAME,
        "value": token,
        "httponly": True,
        "secure": secure,
        "samesite": SESSION_COOKIE_SAMESITE,
        "path": SESSION_COOKIE_PATH,
        "max_age": (
            PERSISTENT_SESSION_ABSOLUTE_SECONDS if persistent else None
        ),
    }


def clear_session_cookie(*, secure: bool) -> dict[str, Any]:
    return {
        "key": SESSION_COOKIE_NAME,
        "value": "",
        "httponly": True,
        "secure": secure,
        "samesite": SESSION_COOKIE_SAMESITE,
        "path": SESSION_COOKIE_PATH,
        "max_age": 0,
    }
