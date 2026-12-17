"""MFA TOTP offline: enrollment, verificación y elevación (REQ-AUTHN-009/014).

El secreto se genera localmente con `pyotp`, se cifra con `MultiFernet` y
solo se devuelve una vez durante el enrollment. La verificación usa pasos
de 30 s con tolerancia de un paso, rechaza la reutilización de un paso ya
aceptado, cuenta fallos por sesión (cierra el challenge a los 5), bloquea
la elevación tras 3 challenges cerrados en 15 min y abre una elevación de
5 min. No interviene ningún proveedor externo ni servicio en red.
"""

import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import NoReturn

import pyotp
from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.errors import (
    MfaChallengeClosedError,
    MfaError,
    MfaRequiredError,
    MfaThrottledError,
)
from app.auth.sessions import IssuedSession, SessionPrincipal, create_session, validate_session
from app.auth.tokens import hash_opaque_token
from app.config import (
    MFA_ELEVATION_TTL_SECONDS,
    MFA_ENCRYPTION_KEYS,
    TOTP_CLOSED_CHALLENGE_LIMIT,
    TOTP_CLOSED_CHALLENGE_WINDOW_SECONDS,
    TOTP_ELEVATION_BLOCK_SECONDS,
    TOTP_MAX_ATTEMPTS,
)
from app.control.audit import SecurityEventKind, write_security_event

TOTP_STEP_SECONDS = 30
TOTP_DIGITS = 6
TOTP_ISSUER = "DMS-TELECOM"

_MULTIFERNET = MultiFernet(
    [Fernet(key) for key in MFA_ENCRYPTION_KEYS]
)


@dataclass(frozen=True)
class TotpEnrollment:
    secret: str
    provisioning_uri: str


@dataclass(frozen=True)
class MfaElevation:
    account_id: str
    elevated_until: datetime
    ttl_seconds: int
    issued: IssuedSession | None = None


@dataclass(frozen=True)
class MfaThrottleDecision:
    allowed: bool
    retry_after_seconds: int = 0
    closed_challenges: int = 0


@dataclass(frozen=True)
class _MfaAccount:
    id: str
    login: str
    organization_id: str | None
    active: bool
    secret_enc: str | None
    last_step: int | None


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _encrypt_secret(secret: str) -> str:
    return _MULTIFERNET.encrypt(secret.encode("utf-8")).decode("ascii")


def _decrypt_secret(encrypted: str) -> str | None:
    try:
        return _MULTIFERNET.decrypt(encrypted.encode("ascii")).decode(
            "utf-8"
        )
    except (InvalidToken, ValueError, TypeError):
        return None


async def enroll_totp(
    session: AsyncSession,
    account_id: str,
    *,
    actor: str | None = None,
    now: datetime | None = None,
) -> TotpEnrollment:
    """Genera y cifra un secreto TOTP; solo esta llamada lo devuelve."""
    current = now or _utcnow()
    row = (
        await session.execute(
            text(
                "SELECT login, organization_id::text FROM accounts "
                "WHERE id = :account_id"
            ),
            {"account_id": account_id},
        )
    ).mappings().one_or_none()
    if row is None:
        raise MfaError("Cuenta no disponible", code="MFA_ENROLLMENT_FAILED")

    secret = pyotp.random_base32()
    await session.execute(
        text(
            "UPDATE accounts SET totp_secret_enc = :secret_enc, "
            "totp_last_step = NULL, updated_at = :now "
            "WHERE id = :account_id"
        ),
        {
            "secret_enc": _encrypt_secret(secret),
            "now": current,
            "account_id": account_id,
        },
    )
    login = str(row["login"])
    await write_security_event(
        session,
        event=SecurityEventKind.MFA,
        actor=actor or login,
        result="success",
        organization_id=row["organization_id"],
        target=account_id,
        details={"action": "enroll"},
    )
    return TotpEnrollment(
        secret=secret,
        provisioning_uri=pyotp.TOTP(secret).provisioning_uri(
            name=login, issuer_name=TOTP_ISSUER
        ),
    )


def _remaining_seconds(last_at: datetime | None, now: datetime) -> int:
    if last_at is None:
        return 0
    until = last_at + timedelta(seconds=TOTP_ELEVATION_BLOCK_SECONDS)
    if until <= now:
        return 0
    return max(1, math.ceil((until - now).total_seconds()))


async def mfa_throttle_decision(
    session: AsyncSession,
    *,
    login: str,
    now: datetime | None = None,
) -> MfaThrottleDecision:
    current = now or _utcnow()
    since = current - timedelta(
        seconds=TOTP_CLOSED_CHALLENGE_WINDOW_SECONDS
    )
    row = (
        await session.execute(
            text(
                "SELECT count(*) AS closed, max(at) AS last_at "
                "FROM security_audit "
                "WHERE event = 'mfa' AND result = 'closed' "
                "AND actor = :actor AND at >= :since"
            ),
            {"actor": login, "since": since},
        )
    ).mappings().one()
    closed = int(row["closed"])
    retry = (
        _remaining_seconds(row["last_at"], current)
        if closed >= TOTP_CLOSED_CHALLENGE_LIMIT
        else 0
    )
    return MfaThrottleDecision(
        allowed=retry == 0,
        retry_after_seconds=retry,
        closed_challenges=closed,
    )


async def _load_mfa_account(
    session: AsyncSession, account_id: str
) -> _MfaAccount | None:
    row = (
        await session.execute(
            text(
                "SELECT id::text, login, organization_id::text, active, "
                "totp_secret_enc, totp_last_step "
                "FROM accounts WHERE id = :account_id"
            ),
            {"account_id": account_id},
        )
    ).mappings().one_or_none()
    if row is None:
        return None
    return _MfaAccount(
        id=str(row["id"]),
        login=str(row["login"]),
        organization_id=(
            str(row["organization_id"])
            if row["organization_id"] is not None
            else None
        ),
        active=bool(row["active"]),
        secret_enc=(
            str(row["totp_secret_enc"])
            if row["totp_secret_enc"] is not None
            else None
        ),
        last_step=(
            int(row["totp_last_step"])
            if row["totp_last_step"] is not None
            else None
        ),
    )


async def _session_failures(
    session: AsyncSession, session_token: str
) -> int:
    failures = (
        await session.execute(
            text(
                "SELECT totp_failures FROM sessions "
                "WHERE token_hash = :token_hash"
            ),
            {"token_hash": hash_opaque_token(session_token)},
        )
    ).scalar_one_or_none()
    if failures is None:
        raise MfaError()
    return int(failures)


async def _audit_mfa(
    session: AsyncSession,
    *,
    principal: SessionPrincipal,
    result: str,
    reason: str | None = None,
) -> None:
    details = {"action": "verify"}
    if reason is not None:
        details["reason"] = reason
    await write_security_event(
        session,
        event=SecurityEventKind.MFA,
        actor=principal.login,
        result=result,
        organization_id=principal.organization_id,
        target=principal.account_id,
        details=details,
    )


async def _register_failure(
    session: AsyncSession,
    *,
    principal: SessionPrincipal,
    session_token: str,
    reason: str,
) -> NoReturn:
    row = (
        await session.execute(
            text(
                "UPDATE sessions SET totp_failures = totp_failures + 1, "
                "elevated_until = NULL, "
                "revoked_at = CASE WHEN mfa_pending AND totp_failures + 1 >= :max_attempts "
                "THEN now() ELSE revoked_at END "
                "WHERE token_hash = :token_hash AND revoked_at IS NULL "
                "RETURNING totp_failures"
            ),
            {
                "token_hash": hash_opaque_token(session_token),
                "max_attempts": TOTP_MAX_ATTEMPTS,
            },
        )
    ).fetchone()
    if row is None:
        raise MfaError()
    failures = int(row[0])
    closed = failures >= TOTP_MAX_ATTEMPTS
    await _audit_mfa(
        session,
        principal=principal,
        result="closed" if closed else "denied",
        reason=reason,
    )
    if closed:
        raise MfaChallengeClosedError()
    raise MfaError()


def _matched_step(secret: str, code: str, current: datetime) -> int | None:
    try:
        totp = pyotp.TOTP(secret, digits=TOTP_DIGITS,
                          interval=TOTP_STEP_SECONDS)
    except (ValueError, TypeError):
        return None
    base_step = int(current.timestamp()) // TOTP_STEP_SECONDS
    for offset in (-1, 0, 1):
        step = base_step + offset
        for_time = datetime.fromtimestamp(
            step * TOTP_STEP_SECONDS, tz=timezone.utc
        )
        try:
            if totp.verify(code, for_time=for_time, valid_window=0):
                return step
        except (ValueError, TypeError):
            return None
    return None


def new_totp_secret() -> str:
    """Genera un secreto TOTP local (sin red ni proveedor externo)."""
    return pyotp.random_base32()


def encrypt_totp_secret(secret: str) -> str:
    """Cifra un secreto TOTP con la lista MultiFernet configurada."""
    return _encrypt_secret(secret)


def verify_totp_code(
    secret: str,
    code: str,
    *,
    now: datetime | None = None,
) -> int | None:
    """Verifica un código de enrollment con 30 s y tolerancia ±1.

    Devuelve el paso aceptado (para persistirlo y rechazar replay) o
    ``None``. No toca la base de datos ni registra el código.
    """
    return _matched_step(secret, code, now or _utcnow())


async def verify_totp(
    session: AsyncSession,
    session_token: str,
    code: str,
    *,
    now: datetime | None = None,
) -> MfaElevation:
    """Verifica un código y abre la elevación de 5 minutos en la sesión."""
    current = now or _utcnow()
    principal = await validate_session(
        session, session_token, now=current
    )
    decision = await mfa_throttle_decision(
        session, login=principal.login, now=current
    )
    if not decision.allowed:
        await _audit_mfa(
            session, principal=principal, result="locked", reason="throttled"
        )
        raise MfaThrottledError(decision.retry_after_seconds)

    account = await _load_mfa_account(session, principal.account_id)
    if account is None or not account.active or not account.secret_enc:
        await _register_failure(
            session,
            principal=principal,
            session_token=session_token,
            reason="unavailable",
        )

    failures = await _session_failures(session, session_token)
    if failures >= TOTP_MAX_ATTEMPTS:
        await _audit_mfa(
            session, principal=principal, result="locked", reason="closed"
        )
        raise MfaChallengeClosedError()

    secret = _decrypt_secret(account.secret_enc)
    clean_code = code.strip() if isinstance(code, str) else ""
    if (
        secret is None
        or len(clean_code) != TOTP_DIGITS
        or not clean_code.isdigit()
    ):
        await _register_failure(
            session,
            principal=principal,
            session_token=session_token,
            reason="invalid",
        )

    matched = _matched_step(secret, clean_code, current)
    if matched is None:
        await _register_failure(
            session,
            principal=principal,
            session_token=session_token,
            reason="invalid",
        )

    accepted = (
        await session.execute(
            text(
                "UPDATE accounts SET totp_last_step = :step "
                "WHERE id = :account_id "
                "AND (totp_last_step IS NULL OR totp_last_step < :step) "
                "RETURNING id"
            ),
            {"step": matched, "account_id": principal.account_id},
        )
    ).fetchone()
    if accepted is None:
        await _register_failure(
            session,
            principal=principal,
            session_token=session_token,
            reason="replay",
        )

    issued = None
    if principal.mfa_pending:
        issued = await create_session(
            session,
            principal.account_id,
            persistent=principal.persistent,
            previous_token=session_token,
            now=current,
        )
        session_token = issued.token

    elevated_until = current + timedelta(
        seconds=MFA_ELEVATION_TTL_SECONDS
    )
    updated = (
        await session.execute(
            text(
                "UPDATE sessions SET elevated_until = :elevated_until, "
                "totp_failures = 0 "
                "WHERE token_hash = :token_hash AND revoked_at IS NULL "
                "RETURNING account_id"
            ),
            {
                "elevated_until": elevated_until,
                "token_hash": hash_opaque_token(session_token),
            },
        )
    ).fetchone()
    if updated is None:
        raise MfaError()

    await _audit_mfa(session, principal=principal, result="success")
    return MfaElevation(
        account_id=principal.account_id,
        elevated_until=elevated_until,
        ttl_seconds=MFA_ELEVATION_TTL_SECONDS,
        issued=issued,
    )


def elevation_is_valid(
    principal: SessionPrincipal, *, now: datetime | None = None
) -> bool:
    current = now or _utcnow()
    return (
        principal.elevated_until is not None
        and principal.elevated_until > current
    )


def require_elevation(
    principal: SessionPrincipal, *, now: datetime | None = None
) -> None:
    if not elevation_is_valid(principal, now=now):
        raise MfaRequiredError()
