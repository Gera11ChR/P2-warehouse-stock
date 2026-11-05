"""Autenticación local usuario/contraseña (REQ-AUTHN-002/003).

Verifica Argon2id, aplica el throttling calculado desde ``security_audit``,
registra el resultado y devuelve una identidad genérica. Usuario
desconocido, contraseña incorrecta, cuenta inactiva y cuenta sin
credenciales producen el mismo error; el bloqueo produce un error de
throttling igualmente genérico.
"""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.errors import (
    AuthenticationError,
    AuthenticationThrottledError,
)
from app.auth.passwords import (
    DUMMY_PASSWORD_HASH,
    MAX_PASSWORD_LENGTH,
    verify_and_rehash,
)
from app.auth.sessions import AccountRecord
from app.auth.throttle import (
    login_key,
    login_throttle_decision,
    source_key,
)
from app.control.audit import SecurityEventKind, write_security_event


@dataclass(frozen=True)
class _StoredAccount:
    account: AccountRecord
    password_hash: str | None


async def _load_account(
    session: AsyncSession, login: str
) -> _StoredAccount | None:
    row = (
        await session.execute(
            text(
                "SELECT id::text, login, display_name, role, "
                "organization_id::text, active, password_hash "
                "FROM accounts WHERE lower(login) = :login"
            ),
            {"login": login_key(login)},
        )
    ).mappings().one_or_none()
    if row is None:
        return None
    return _StoredAccount(
        account=AccountRecord(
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
        ),
        password_hash=(
            str(row["password_hash"])
            if row["password_hash"] is not None
            else None
        ),
    )


async def authenticate_login(
    session: AsyncSession,
    *,
    login: str,
    password: str,
    source: str | None = None,
    now: datetime | None = None,
) -> AccountRecord:
    """Autentica credenciales y audita el intento.

    El llamador debe confirmar la transacción para persistir la auditoría,
    incluso cuando la excepción genérica se propague.
    """
    account_key = login_key(login)
    origin = source_key(source)
    decision = await login_throttle_decision(
        session, login=account_key, source=origin, now=now
    )
    if not decision.allowed:
        await write_security_event(
            session,
            event=SecurityEventKind.AUTHENTICATION,
            actor=account_key,
            result="locked",
            details={"source": origin},
        )
        raise AuthenticationThrottledError(decision.retry_after_seconds)

    stored = await _load_account(session, account_key)
    bounded_password = (
        password if len(password) <= MAX_PASSWORD_LENGTH else ""
    )
    encoded = (
        stored.password_hash
        if stored is not None
        and stored.account.active
        and stored.password_hash
        and bounded_password
        else DUMMY_PASSWORD_HASH
    )
    verification = verify_and_rehash(bounded_password, encoded)
    valid = bool(
        stored is not None
        and stored.account.active
        and stored.password_hash
        and bounded_password
        and verification.valid
    )
    if not valid:
        await write_security_event(
            session,
            event=SecurityEventKind.AUTHENTICATION,
            actor=account_key,
            result="denied",
            organization_id=(
                stored.account.organization_id
                if stored is not None
                else None
            ),
            target=stored.account.id if stored is not None else None,
            details={"source": origin},
        )
        raise AuthenticationError()

    assert stored is not None
    if verification.updated_hash:
        await session.execute(
            text(
                "UPDATE accounts SET password_hash = :password_hash, "
                "updated_at = now() WHERE id = :account_id"
            ),
            {
                "password_hash": verification.updated_hash,
                "account_id": stored.account.id,
            },
        )
    await write_security_event(
        session,
        event=SecurityEventKind.AUTHENTICATION,
        actor=stored.account.login,
        result="success",
        organization_id=stored.account.organization_id,
        target=stored.account.id,
        details={
            "source": origin,
            "rehash": verification.updated_hash is not None,
        },
    )
    return stored.account
