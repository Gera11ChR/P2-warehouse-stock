"""T10 — primitivas TOTP offline: enrollment, verificación y elevación.

Cubre REQ-AUTHN-009 y REQ-AUTHN-014 sobre un clúster de control aislado:
secreto cifrado y devuelto una sola vez, pasos de 30 s con tolerancia de
uno, rechazo de replay, cierre del challenge a los 5 fallos, bloqueo tras
3 challenges cerrados y elevación de 5 minutos. No usa proveedores ni
servicios de red.
"""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator
from uuid import uuid4

import psycopg
import pyotp
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.auth.errors import (
    MfaChallengeClosedError,
    MfaError,
    MfaRequiredError,
    MfaThrottledError,
)
from app.auth.sessions import (
    create_session,
    validate_session,
)
from app.auth.totp import (
    MfaElevation,
    enroll_totp,
    mfa_throttle_decision,
    require_elevation,
    verify_totp,
)
from app.auth.tokens import hash_opaque_token
from app.control.engine import crear_sessionmaker
from tests.helpers.cluster_temporal import cluster_temporal, pg_tool

BACKEND_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def control_cluster() -> Iterator[dict[str, str]]:
    if pg_tool("initdb") is None or pg_tool("pg_ctl") is None:
        pytest.skip("binarios de PostgreSQL no disponibles")

    with cluster_temporal() as info:
        sock = info["sock"]
        with psycopg.connect(info["admin_url"], autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute("CREATE ROLE dms_control_rt LOGIN")
                cur.execute("CREATE DATABASE dms_totp_test")

        ctl_url = (
            f"postgresql+psycopg://p2admin@/dms_totp_test?host={sock}"
        )
        env = {key: value for key, value in os.environ.items()}
        for clave in (
            "P2_ADMIN_DATABASE_URL",
            "P2_TEST_DATABASE_URL",
            "P2_MFA_ENCRYPTION_KEY",
            "P2_MFA_ENCRYPTION_KEYS",
        ):
            env.pop(clave, None)
        env.update(
            {
                "P2_ENV": "development",
                "ALLOWED_ORIGINS": (
                    "http://localhost:5173,http://127.0.0.1:5173"
                ),
                "P2_CONTROL_DATABASE_URL": ctl_url,
                "P2_DATABASE_URL": ctl_url,
            }
        )
        resultado = subprocess.run(
            [
                sys.executable,
                "-m",
                "alembic",
                "-c",
                "alembic_control.ini",
                "upgrade",
                "head",
            ],
            cwd=BACKEND_DIR,
            env=env,
            capture_output=True,
            text=True,
        )
        assert resultado.returncode == 0, resultado.stderr[-2000:]
        yield {"ctl_url": ctl_url}


@pytest.fixture
def sm(control_cluster: dict[str, str]) -> async_sessionmaker[AsyncSession]:
    return crear_sessionmaker(control_cluster["ctl_url"])


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def _unique_login(prefix: str = "totp") -> str:
    return f"{prefix}-{uuid4().hex}@example.com"


async def _create_account(
    sm: async_sessionmaker[AsyncSession], login: str
) -> str:
    async with sm() as session:
        org_id = (
            await session.execute(
                text(
                    "INSERT INTO organizations "
                    "(slug, display_name, db_name, db_host, db_port, "
                    "runtime_role, state) VALUES "
                    "(:slug, :name, :db, '127.0.0.1', 5432, :role, 'ACTIVE') "
                    "RETURNING id::text"
                ),
                {
                    "slug": f"org-{uuid4().hex}",
                    "name": "Organización T10",
                    "db": f"dms_{uuid4().hex}",
                    "role": f"dms_{uuid4().hex}_rt",
                },
            )
        ).scalar_one()
        account_id = (
            await session.execute(
                text(
                    "INSERT INTO accounts "
                    "(login, display_name, role, organization_id, active) "
                    "VALUES (:login, :name, 'OA', :org, true) "
                    "RETURNING id::text"
                ),
                {
                    "login": login,
                    "name": "Cuenta T10",
                    "org": org_id,
                },
            )
        ).scalar_one()
        await session.commit()
        return str(account_id)


async def _issue(
    sm: async_sessionmaker[AsyncSession],
    account_id: str,
    *,
    now: datetime,
):
    async with sm() as session:
        issued = await create_session(session, account_id, now=now)
        await session.commit()
        return issued


async def _enroll(
    sm: async_sessionmaker[AsyncSession], account_id: str
):
    async with sm() as session:
        enrollment = await enroll_totp(session, account_id)
        await session.commit()
        return enrollment


async def _principal(
    sm: async_sessionmaker[AsyncSession], token: str, now: datetime
):
    async with sm() as session:
        principal = await validate_session(session, token, now=now)
        await session.commit()
        return principal


async def _verify(
    sm: async_sessionmaker[AsyncSession],
    token: str,
    code: str,
    now: datetime,
) -> MfaElevation | MfaError:
    async with sm() as session:
        try:
            elevation = await verify_totp(
                session, token, code, now=now
            )
        except MfaError as exc:
            await session.commit()
            return exc
        await session.commit()
        return elevation


async def _invalid_code(secret: str, now: datetime) -> str:
    totp = pyotp.TOTP(secret)
    valid = {
        totp.at(now + timedelta(seconds=offset * 30))
        for offset in (-1, 0, 1)
    }
    return "000000" if "000000" not in valid else "111111"


async def _audit_count(
    sm: async_sessionmaker[AsyncSession],
    *,
    actor: str,
    event: str,
    result: str,
) -> int:
    async with sm() as session:
        return int(
            (
                await session.execute(
                    text(
                        "SELECT count(*) FROM security_audit "
                        "WHERE actor = :actor AND event = :event "
                        "AND result = :result"
                    ),
                    {"actor": actor, "event": event, "result": result},
                )
            ).scalar_one()
        )


async def _session_failures(
    sm: async_sessionmaker[AsyncSession], token: str
) -> int:
    async with sm() as session:
        return int(
            (
                await session.execute(
                    text(
                        "SELECT totp_failures FROM sessions "
                        "WHERE token_hash = :hash"
                    ),
                    {"hash": hash_opaque_token(token)},
                )
            ).scalar_one()
        )


async def test_REQ_AUTHN_009_enrollment_cifra_y_no_expone(
    sm: async_sessionmaker[AsyncSession],
    caplog: pytest.LogCaptureFixture,
) -> None:
    login = _unique_login("enroll")
    account_id = await _create_account(sm, login)
    with caplog.at_level("INFO", logger="p2.inventory"):
        enrollment = await _enroll(sm, account_id)
        now = _now()
        issued = await _issue(sm, account_id, now=now)
        elevacion = await _verify(
            sm,
            issued.token,
            pyotp.TOTP(enrollment.secret).at(now),
            now,
        )

    assert isinstance(elevacion, MfaElevation)
    assert not hasattr(elevacion, "secret")
    assert enrollment.provisioning_uri.startswith("otpauth://totp/")
    assert "DMS-TELECOM" in enrollment.provisioning_uri

    async with sm() as session:
        stored = (
            await session.execute(
                text(
                    "SELECT totp_secret_enc FROM accounts WHERE id = :id"
                ),
                {"id": account_id},
            )
        ).scalar_one()
        audit_details = (
            await session.execute(
                text(
                    "SELECT details::text FROM security_audit "
                    "WHERE actor = :actor AND event = 'mfa'"
                ),
                {"actor": login},
            )
        ).scalars().all()
    assert enrollment.secret not in str(stored)
    assert str(stored) != enrollment.secret
    assert enrollment.secret not in caplog.text
    assert all(
        enrollment.secret not in str(detalle)
        for detalle in audit_details
    )


async def test_REQ_AUTHN_009_elevacion_requerida_concedida_y_expirada(
    sm: async_sessionmaker[AsyncSession],
) -> None:
    login = _unique_login("elevacion")
    account_id = await _create_account(sm, login)
    enrollment = await _enroll(sm, account_id)
    now = _now()
    issued = await _issue(sm, account_id, now=now)

    principal = await _principal(sm, issued.token, now)
    with pytest.raises(MfaRequiredError):
        require_elevation(principal, now=now)

    invalid = await _verify(
        sm, issued.token, await _invalid_code(enrollment.secret, now), now
    )
    assert isinstance(invalid, MfaError)
    assert not isinstance(invalid, MfaChallengeClosedError)

    valid = pyotp.TOTP(enrollment.secret).at(now)
    elevation = await _verify(sm, issued.token, valid, now)
    assert isinstance(elevation, MfaElevation)
    assert elevation.elevated_until == now + timedelta(minutes=5)

    principal = await _principal(sm, issued.token, now)
    require_elevation(principal, now=now)

    principal = await _principal(
        sm, issued.token, now + timedelta(minutes=4, seconds=59)
    )
    require_elevation(
        principal, now=now + timedelta(minutes=4, seconds=59)
    )

    principal = await _principal(
        sm, issued.token, now + timedelta(minutes=5)
    )
    with pytest.raises(MfaRequiredError):
        require_elevation(principal, now=now + timedelta(minutes=5))


async def test_REQ_AUTHN_009_replay_rechazado(
    sm: async_sessionmaker[AsyncSession],
) -> None:
    login = _unique_login("replay")
    account_id = await _create_account(sm, login)
    enrollment = await _enroll(sm, account_id)
    now = _now()
    code = pyotp.TOTP(enrollment.secret).at(now)

    first = await _issue(sm, account_id, now=now)
    assert isinstance(await _verify(sm, first.token, code, now), MfaElevation)

    second = await _issue(sm, account_id, now=now)
    replay = await _verify(sm, second.token, code, now)
    assert isinstance(replay, MfaError)
    assert not isinstance(replay, MfaThrottledError)
    assert await _session_failures(sm, second.token) == 1
    assert await _audit_count(
        sm, actor=login, event="mfa", result="denied"
    ) >= 1


async def test_REQ_AUTHN_009_cinco_fallos_cierran_challenge(
    sm: async_sessionmaker[AsyncSession],
) -> None:
    login = _unique_login("cinco")
    account_id = await _create_account(sm, login)
    enrollment = await _enroll(sm, account_id)
    now = _now()
    issued = await _issue(sm, account_id, now=now)
    invalid = await _invalid_code(enrollment.secret, now)

    for _ in range(4):
        error = await _verify(sm, issued.token, invalid, now)
        assert isinstance(error, MfaError)
        assert not isinstance(error, MfaChallengeClosedError)

    closed = await _verify(sm, issued.token, invalid, now)
    assert isinstance(closed, MfaChallengeClosedError)
    assert await _session_failures(sm, issued.token) == 5
    assert await _audit_count(
        sm, actor=login, event="mfa", result="closed"
    ) == 1

    valid = pyotp.TOTP(enrollment.secret).at(now)
    locked = await _verify(sm, issued.token, valid, now)
    assert isinstance(locked, MfaChallengeClosedError)
    assert await _audit_count(
        sm, actor=login, event="mfa", result="closed"
    ) == 1


async def test_REQ_AUTHN_009_tres_challenges_bloquean_elevacion(
    sm: async_sessionmaker[AsyncSession],
) -> None:
    login = _unique_login("bloqueo")
    account_id = await _create_account(sm, login)
    enrollment = await _enroll(sm, account_id)
    now = _now()
    invalid = await _invalid_code(enrollment.secret, now)

    for _ in range(3):
        issued = await _issue(sm, account_id, now=now)
        for _ in range(5):
            error = await _verify(sm, issued.token, invalid, now)
            assert isinstance(error, MfaError)

    async with sm() as session:
        decision = await mfa_throttle_decision(
            session, login=login, now=now
        )
    assert decision.allowed is False
    assert decision.retry_after_seconds > 0

    issued = await _issue(sm, account_id, now=now)
    valid = pyotp.TOTP(enrollment.secret).at(now)
    blocked = await _verify(sm, issued.token, valid, now)
    assert isinstance(blocked, MfaThrottledError)
    assert blocked.retry_after_seconds > 0


async def test_REQ_AUTHN_009_cuenta_sin_enrolar_rechazada(
    sm: async_sessionmaker[AsyncSession],
) -> None:
    login = _unique_login("sin-enrolar")
    account_id = await _create_account(sm, login)
    now = _now()
    issued = await _issue(sm, account_id, now=now)
    error = await _verify(sm, issued.token, "123456", now)
    assert isinstance(error, MfaError)
    assert not isinstance(error, MfaThrottledError)
