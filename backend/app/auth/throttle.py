"""Throttling de autenticación basado en el ledger central (REQ-AUTHN-003).

Cuenta los eventos ``authentication/denied`` de ``security_audit`` por
cuenta y por origen dentro de la ventana aprobada. Los intentos rechazados
mientras el bloqueo está activo se auditan como ``locked`` y no extienden
la ventana.
"""

import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import (
    LOGIN_LOCKOUT_SECONDS,
    LOGIN_MAX_ATTEMPTS,
    LOGIN_WINDOW_SECONDS,
    SOURCE_BLOCK_SECONDS,
    SOURCE_MAX_ATTEMPTS,
    SOURCE_WINDOW_SECONDS,
)


@dataclass(frozen=True)
class ThrottleDecision:
    allowed: bool
    retry_after_seconds: int = 0
    account_locked: bool = False
    source_blocked: bool = False


def login_key(login: str) -> str:
    return login.strip().lower()


def source_key(source: str | None) -> str:
    return (source or "desconocida").strip()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _remaining_seconds(
    count: int,
    last_at: datetime | None,
    *,
    limit: int,
    lockout_seconds: int,
    now: datetime,
) -> int:
    if count < limit or last_at is None:
        return 0
    until = last_at + timedelta(seconds=lockout_seconds)
    if until <= now:
        return 0
    return max(1, math.ceil((until - now).total_seconds()))


async def login_throttle_decision(
    session: AsyncSession,
    *,
    login: str,
    source: str | None,
    now: datetime | None = None,
) -> ThrottleDecision:
    current = now or _utcnow()
    account = login_key(login)
    origin = source_key(source)
    account_since = current - timedelta(seconds=LOGIN_WINDOW_SECONDS)
    source_since = current - timedelta(seconds=SOURCE_WINDOW_SECONDS)
    since = min(account_since, source_since)

    row = (
        await session.execute(
            text(
                "SELECT "
                "count(*) FILTER (WHERE actor = :actor "
                "AND at >= :account_since) AS account_count, "
                "max(at) FILTER (WHERE actor = :actor "
                "AND at >= :account_since) AS account_last, "
                "count(*) FILTER (WHERE details->>'source' = :source "
                "AND at >= :source_since) AS source_count, "
                "max(at) FILTER (WHERE details->>'source' = :source "
                "AND at >= :source_since) AS source_last "
                "FROM security_audit "
                "WHERE event = 'authentication' AND result = 'denied' "
                "AND coalesce(details->>'reason','') <> 'mfa_not_enrolled' "
                "AND at >= :since"
            ),
            {
                "actor": account,
                "source": origin,
                "account_since": account_since,
                "source_since": source_since,
                "since": since,
            },
        )
    ).mappings().one()

    account_retry = _remaining_seconds(
        int(row["account_count"]),
        row["account_last"],
        limit=LOGIN_MAX_ATTEMPTS,
        lockout_seconds=LOGIN_LOCKOUT_SECONDS,
        now=current,
    )
    source_retry = _remaining_seconds(
        int(row["source_count"]),
        row["source_last"],
        limit=SOURCE_MAX_ATTEMPTS,
        lockout_seconds=SOURCE_BLOCK_SECONDS,
        now=current,
    )
    retry = max(account_retry, source_retry)
    return ThrottleDecision(
        allowed=retry == 0,
        retry_after_seconds=retry,
        account_locked=account_retry > 0,
        source_blocked=source_retry > 0,
    )
