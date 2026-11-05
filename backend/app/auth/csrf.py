"""CSRF por sesión y validación del origen (REQ-AUTHN-012, plan §3.4).

El token CSRF se entrega en claro al cliente junto con la sesión; la base
guarda solo su hash. Cada petición no-GET debe presentar el token y un
``Origin`` incluido en ``ALLOWED_ORIGINS``. ``/auth/me`` puede rotar el
token sin reemplazar la sesión.
"""

import hmac
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.errors import CsrfError
from app.auth.sessions import validate_session
from app.auth.tokens import generate_opaque_token, hash_opaque_token
from app.config import ALLOWED_ORIGINS, CSRF_TOKEN_BYTES


def new_csrf_token() -> str:
    return generate_opaque_token(CSRF_TOKEN_BYTES)


def origin_is_allowed(origin: str | None) -> bool:
    if not origin:
        return False
    return origin in ALLOWED_ORIGINS


def require_allowed_origin(origin: str | None) -> None:
    if not origin_is_allowed(origin):
        raise CsrfError()


async def verify_csrf(
    session: AsyncSession,
    session_token: str,
    csrf_token: str,
) -> None:
    """Comprueba el token CSRF de una sesión existente y no revocada."""
    if not csrf_token:
        raise CsrfError()
    try:
        token_hash = hash_opaque_token(session_token)
        csrf_hash = hash_opaque_token(csrf_token)
    except ValueError:
        raise CsrfError() from None

    row = (
        await session.execute(
            text(
                "SELECT csrf_hash, revoked_at FROM sessions "
                "WHERE token_hash = :token_hash"
            ),
            {"token_hash": token_hash},
        )
    ).mappings().one_or_none()
    if row is None or row["revoked_at"] is not None:
        raise CsrfError()
    if not hmac.compare_digest(str(row["csrf_hash"]), csrf_hash):
        raise CsrfError()


async def rotate_csrf_token(
    session: AsyncSession,
    session_token: str,
    *,
    now: datetime | None = None,
) -> str:
    """Valida la sesión y emite un token CSRF nuevo (uso en ``/auth/me``)."""
    await validate_session(session, session_token, now=now)
    token = new_csrf_token()
    updated = await session.execute(
        text(
            "UPDATE sessions SET csrf_hash = :csrf_hash "
            "WHERE token_hash = :token_hash AND revoked_at IS NULL "
            "RETURNING account_id"
        ),
        {
            "csrf_hash": hash_opaque_token(token),
            "token_hash": hash_opaque_token(session_token),
        },
    )
    if updated.fetchone() is None:
        raise CsrfError()
    return token
