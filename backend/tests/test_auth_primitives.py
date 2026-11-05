"""T9 — primitivas de autenticación: Argon2id, sesiones, CSRF y throttling.

Cubre REQ-AUTHN-002/003/004/006/012 sobre un clúster PostgreSQL aislado
con la cadena de control. No usa `p2` ni `p2_test` para sus aserciones y
no abre conexiones de tenant.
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
import pytest
from argon2 import PasswordHasher
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.auth.authentication import authenticate_login
from app.auth.csrf import (
    origin_is_allowed,
    require_allowed_origin,
    rotate_csrf_token,
    verify_csrf,
)
from app.auth.errors import (
    AuthenticationError,
    AuthenticationThrottledError,
    CsrfError,
)
from app.auth.passwords import (
    hash_password,
    needs_rehash,
    verify_password,
)
from app.auth.sessions import (
    SESSION_COOKIE_NAME,
    clear_session_cookie,
    create_session,
    revoke_account_sessions,
    revoke_session,
    session_cookie,
    validate_session,
)
from app.auth.throttle import login_key
from app.auth.tokens import hash_opaque_token
from app.config import PERSISTENT_SESSION_ABSOLUTE_SECONDS
from app.control.engine import crear_sessionmaker
from tests.helpers.cluster_temporal import cluster_temporal, pg_tool

BACKEND_DIR = Path(__file__).resolve().parents[1]
_PASSWORD = "correct-password-123"
_PASSWORD_HASH = hash_password(_PASSWORD)
_T0 = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)


@pytest.fixture(scope="module")
def control_cluster() -> Iterator[dict[str, str]]:
    if pg_tool("initdb") is None or pg_tool("pg_ctl") is None:
        pytest.skip("binarios de PostgreSQL no disponibles")

    with cluster_temporal() as info:
        sock = info["sock"]
        with psycopg.connect(info["admin_url"], autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute("CREATE ROLE dms_control_rt LOGIN")
                cur.execute("CREATE DATABASE dms_auth_test")

        ctl_url = (
            f"postgresql+psycopg://p2admin@/dms_auth_test?host={sock}"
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

        yield {"ctl_url": ctl_url, "sock": sock}


@pytest.fixture
def sm(control_cluster: dict[str, str]) -> async_sessionmaker[AsyncSession]:
    return crear_sessionmaker(control_cluster["ctl_url"])


async def _create_account(
    sm: async_sessionmaker[AsyncSession],
    login: str,
    *,
    password_hash: str = _PASSWORD_HASH,
    active: bool = True,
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
                    "name": "Organización T9",
                    "db": f"dms_{uuid4().hex}",
                    "role": f"dms_{uuid4().hex}_rt",
                },
            )
        ).scalar_one()
        account_id = (
            await session.execute(
                text(
                    "INSERT INTO accounts "
                    "(login, display_name, role, organization_id, active, "
                    "password_hash) VALUES "
                    "(:login, :name, 'OA', :org, :active, :hash) "
                    "RETURNING id::text"
                ),
                {
                    "login": login,
                    "name": "Cuenta T9",
                    "org": org_id,
                    "active": active,
                    "hash": password_hash,
                },
            )
        ).scalar_one()
        await session.commit()
        return str(account_id)


async def _issue(
    sm: async_sessionmaker[AsyncSession],
    account_id: str,
    *,
    persistent: bool = False,
    previous_token: str | None = None,
    now: datetime = _T0,
):
    async with sm() as session:
        issued = await create_session(
            session,
            account_id,
            persistent=persistent,
            previous_token=previous_token,
            now=now,
        )
        await session.commit()
        return issued


async def _validate(
    sm: async_sessionmaker[AsyncSession],
    token: str,
    *,
    now: datetime | None = None,
    touch: bool = True,
):
    async with sm() as session:
        principal = await validate_session(
            session, token, now=now, touch=touch
        )
        await session.commit()
        return principal


async def _login_failure(
    sm: async_sessionmaker[AsyncSession],
    login: str,
    password: str,
    source: str,
    *,
    now: datetime | None = None,
) -> AuthenticationError:
    async with sm() as session:
        try:
            await authenticate_login(
                session,
                login=login,
                password=password,
                source=source,
                now=now,
            )
        except AuthenticationError as exc:
            await session.commit()
            return exc
        await session.commit()
        raise AssertionError("el login debió fallar")


async def _login_success(
    sm: async_sessionmaker[AsyncSession],
    login: str,
    password: str,
    source: str,
    *,
    now: datetime | None = None,
):
    async with sm() as session:
        account = await authenticate_login(
            session,
            login=login,
            password=password,
            source=source,
            now=now,
        )
        await session.commit()
        return account


async def _audit_count(
    sm: async_sessionmaker[AsyncSession],
    *,
    actor: str | None = None,
    event: str | None = None,
    result: str | None = None,
    source: str | None = None,
) -> int:
    conditions: list[str] = []
    params: dict[str, Any] = {}
    if actor is not None:
        conditions.append("actor = :actor")
        params["actor"] = actor
    if event is not None:
        conditions.append("event = :event")
        params["event"] = event
    if result is not None:
        conditions.append("result = :result")
        params["result"] = result
    if source is not None:
        conditions.append("details->>'source' = :source")
        params["source"] = source
    where = " WHERE " + " AND ".join(conditions) if conditions else ""
    async with sm() as session:
        return int(
            (
                await session.execute(
                    text(f"SELECT count(*) FROM security_audit{where}"),
                    params,
                )
            ).scalar_one()
        )


async def _failure(
    sm: async_sessionmaker[AsyncSession], token: str, now: datetime
) -> None:
    with pytest.raises(AuthenticationError):
        await _validate(sm, token, now=now)


def _unique_login(prefix: str = "t9") -> str:
    return f"{prefix}-{uuid4().hex}@example.com"


def _unique_source(prefix: str = "198.51.100") -> str:
    return f"{prefix}-{uuid4().hex}"


async def test_REQ_AUTHN_002_argon2id_y_sin_texto_claro(
    sm: async_sessionmaker[AsyncSession],
    caplog: pytest.LogCaptureFixture,
) -> None:
    digest = hash_password(_PASSWORD)
    assert digest.startswith("$argon2id$")
    assert verify_password(_PASSWORD, digest) is True
    assert verify_password("otra-contraseña", digest) is False
    assert verify_password(_PASSWORD, "no-es-un-hash") is False

    with pytest.raises(ValueError):
        hash_password("corta")
    with pytest.raises(ValueError):
        hash_password("x" * 129)

    login = _unique_login()
    account_id = await _create_account(sm, login)
    with caplog.at_level("INFO", logger="p2.inventory"):
        account = await _login_success(sm, login, _PASSWORD, "192.0.2.10")
    assert account.id == account_id

    async with sm() as session:
        stored = (
            await session.execute(
                text(
                    "SELECT password_hash FROM accounts WHERE id = :id"
                ),
                {"id": account_id},
            )
        ).scalar_one()
        audit_details = (
            await session.execute(
                text(
                    "SELECT details::text FROM security_audit "
                    "WHERE actor = :actor"
                ),
                {"actor": login},
            )
        ).scalars().all()
    assert str(stored).startswith("$argon2id$")
    assert _PASSWORD not in str(stored)
    assert _PASSWORD not in caplog.text
    assert all(_PASSWORD not in str(detalle) for detalle in audit_details)


async def test_REQ_AUTHN_002_rehash_actualiza_hash(
    sm: async_sessionmaker[AsyncSession],
) -> None:
    low_cost = PasswordHasher(time_cost=1, memory_cost=8192, parallelism=1)
    old_hash = low_cost.hash(_PASSWORD)
    assert needs_rehash(old_hash) is True
    login = _unique_login("rehash")
    account_id = await _create_account(sm, login, password_hash=old_hash)

    await _login_success(sm, login, _PASSWORD, "192.0.2.11")

    async with sm() as session:
        new_hash = (
            await session.execute(
                text(
                    "SELECT password_hash FROM accounts WHERE id = :id"
                ),
                {"id": account_id},
            )
        ).scalar_one()
    assert new_hash != old_hash
    assert needs_rehash(str(new_hash)) is False
    assert verify_password(_PASSWORD, str(new_hash)) is True


async def test_REQ_AUTHN_003_fallos_indistinguibles(
    sm: async_sessionmaker[AsyncSession],
) -> None:
    active_login = _unique_login("activo")
    inactive_login = _unique_login("inactivo")
    unknown_login = _unique_login("desconocido")
    await _create_account(sm, active_login)
    await _create_account(sm, inactive_login, active=False)
    source = _unique_source()

    errores = [
        await _login_failure(
            sm, unknown_login, _PASSWORD, source
        ),
        await _login_failure(
            sm, active_login, "contraseña-incorrecta", source
        ),
        await _login_failure(
            sm, inactive_login, _PASSWORD, source
        ),
    ]
    assert all(type(error) is AuthenticationError for error in errores)
    assert {str(error) for error in errores} == {"Credenciales inválidas"}
    assert {error.code for error in errores} == {"AUTHENTICATION_FAILED"}

    for login in (unknown_login, active_login, inactive_login):
        assert await _audit_count(
            sm,
            actor=login_key(login),
            event="authentication",
            result="denied",
        ) == 1


async def test_REQ_AUTHN_003_bloqueo_de_cuenta(
    sm: async_sessionmaker[AsyncSession],
) -> None:
    login = _unique_login("bloqueo")
    await _create_account(sm, login)
    source = _unique_source()

    for _ in range(5):
        error = await _login_failure(
            sm, login, "contraseña-incorrecta", source
        )
        assert type(error) is AuthenticationError

    blocked = await _login_failure(
        sm, login, "contraseña-incorrecta", source
    )
    assert isinstance(blocked, AuthenticationThrottledError)
    assert blocked.retry_after_seconds > 0
    assert await _audit_count(
        sm, actor=login_key(login), result="denied"
    ) == 5
    assert await _audit_count(
        sm, actor=login_key(login), result="locked"
    ) == 1


async def test_REQ_AUTHN_003_bloqueo_de_origen(
    sm: async_sessionmaker[AsyncSession],
) -> None:
    source = _unique_source("203.0.113")
    for _ in range(20):
        error = await _login_failure(
            sm, _unique_login("origen"), _PASSWORD, source
        )
        assert type(error) is AuthenticationError

    blocked = await _login_failure(
        sm, _unique_login("origen-bloqueado"), _PASSWORD, source
    )
    assert isinstance(blocked, AuthenticationThrottledError)
    assert blocked.retry_after_seconds > 0
    assert await _audit_count(
        sm, event="authentication", result="denied", source=source
    ) == 20
    assert await _audit_count(
        sm, event="authentication", result="locked", source=source
    ) == 1


async def test_REQ_AUTHN_004_rotacion_cookie_y_almacenamiento(
    sm: async_sessionmaker[AsyncSession],
) -> None:
    login = _unique_login("rotacion")
    account_id = await _create_account(sm, login)
    first = await _issue(sm, account_id)
    second = await _issue(
        sm, account_id, previous_token=first.token
    )

    await _failure(sm, first.token, _T0)
    principal = await _validate(sm, second.token, now=_T0)
    assert principal.account_id == account_id
    assert principal.login == login

    async with sm() as session:
        fila = (
            await session.execute(
                text(
                    "SELECT token_hash, csrf_hash, revoked_at "
                    "FROM sessions WHERE token_hash = :hash"
                ),
                {"hash": hash_opaque_token(second.token)},
            )
        ).mappings().one()
        primera = (
            await session.execute(
                text(
                    "SELECT revoked_at FROM sessions "
                    "WHERE token_hash = :hash"
                ),
                {"hash": hash_opaque_token(first.token)},
            )
        ).mappings().one()
    assert fila["token_hash"] == hash_opaque_token(second.token)
    assert fila["csrf_hash"] == hash_opaque_token(second.csrf_token)
    assert fila["token_hash"] != second.token
    assert fila["csrf_hash"] != second.csrf_token
    assert primera["revoked_at"] is not None
    async with sm() as session:
        audit_text = (
            await session.execute(
                text(
                    "SELECT details::text, target FROM security_audit "
                    "WHERE actor = :actor AND event = 'session'"
                ),
                {"actor": login},
            )
        ).fetchall()
    assert all(
        second.token not in str(fila) and second.csrf_token not in str(fila)
        for fila in audit_text
    )

    normal = session_cookie(second.token, persistent=False, secure=True)
    assert normal == {
        "key": SESSION_COOKIE_NAME,
        "value": second.token,
        "httponly": True,
        "secure": True,
        "samesite": "strict",
        "path": "/",
        "max_age": None,
    }
    persistent = session_cookie(
        second.token, persistent=True, secure=True
    )
    assert persistent["httponly"] is True
    assert persistent["secure"] is True
    assert persistent["samesite"] == "strict"
    assert persistent["max_age"] == PERSISTENT_SESSION_ABSOLUTE_SECONDS
    assert clear_session_cookie(secure=True)["max_age"] == 0


async def test_REQ_AUTHN_004_limites_sesion_normal(
    sm: async_sessionmaker[AsyncSession],
) -> None:
    login = _unique_login("normal")
    account_id = await _create_account(sm, login)

    expiring = await _issue(sm, account_id, now=_T0)
    await _validate(sm, expiring.token, now=_T0 + timedelta(minutes=30))
    await _failure(
        sm, expiring.token, _T0 + timedelta(minutes=60, seconds=1)
    )

    idle = await _issue(sm, account_id, now=_T0)
    with pytest.raises(AuthenticationError):
        await _validate(
            sm, idle.token, now=_T0 + timedelta(minutes=30, seconds=1)
        )

    absolute = await _issue(sm, account_id, now=_T0)
    async with sm() as session:
        await session.execute(
            text(
                "UPDATE sessions SET last_seen_at = :last_seen "
                "WHERE token_hash = :hash"
            ),
            {
                "last_seen": _T0 + timedelta(hours=8) - timedelta(minutes=1),
                "hash": hash_opaque_token(absolute.token),
            },
        )
        await session.commit()
    await _failure(sm, absolute.token, _T0 + timedelta(hours=8))


async def test_REQ_AUTHN_005_limites_sesion_persistente(
    sm: async_sessionmaker[AsyncSession],
) -> None:
    login = _unique_login("persistente")
    account_id = await _create_account(sm, login)

    idle = await _issue(sm, account_id, persistent=True, now=_T0)
    await _validate(
        sm, idle.token, now=_T0 + timedelta(hours=12)
    )
    idle_fail = await _issue(sm, account_id, persistent=True, now=_T0)
    await _failure(
        sm, idle_fail.token, _T0 + timedelta(hours=12, seconds=1)
    )

    absolute = await _issue(sm, account_id, persistent=True, now=_T0)
    async with sm() as session:
        await session.execute(
            text(
                "UPDATE sessions SET last_seen_at = :last_seen "
                "WHERE token_hash = :hash"
            ),
            {
                "last_seen": _T0 + timedelta(days=7) - timedelta(hours=1),
                "hash": hash_opaque_token(absolute.token),
            },
        )
        await session.commit()
    await _failure(sm, absolute.token, _T0 + timedelta(days=7))


async def test_REQ_AUTHN_006_logout_replay(
    sm: async_sessionmaker[AsyncSession],
) -> None:
    login = _unique_login("logout")
    account_id = await _create_account(sm, login)
    issued = await _issue(sm, account_id, now=_T0)

    async with sm() as session:
        revoked = await revoke_session(
            session, issued.token, actor=login, now=_T0
        )
        await session.commit()
    assert revoked is True
    await _failure(sm, issued.token, _T0)
    assert await _audit_count(
        sm, actor=login, event="session", result="success"
    ) >= 1
    assert await _audit_count(
        sm, actor=login, event="authentication", result="success"
    ) == 0


async def test_REQ_AUTHN_006_cuenta_inactiva_y_revocacion(
    sm: async_sessionmaker[AsyncSession],
) -> None:
    login = _unique_login("desactivada")
    account_id = await _create_account(sm, login)
    issued = await _issue(sm, account_id, now=_T0)

    async with sm() as session:
        await session.execute(
            text("UPDATE accounts SET active = false WHERE id = :id"),
            {"id": account_id},
        )
        await session.commit()
    await _failure(sm, issued.token, _T0)

    async with sm() as session:
        await session.execute(
            text("UPDATE accounts SET active = true WHERE id = :id"),
            {"id": account_id},
        )
        await session.commit()
    await _validate(sm, issued.token, now=_T0)

    async with sm() as session:
        revocadas = await revoke_account_sessions(
            session, account_id, actor="oa-t9", now=_T0
        )
        await session.commit()
    assert revocadas == 1
    await _failure(sm, issued.token, _T0)
    assert await _audit_count(
        sm, actor="oa-t9", event="session", result="success"
    ) >= 1


async def test_REQ_AUTHN_012_csrf(
    sm: async_sessionmaker[AsyncSession],
) -> None:
    login = _unique_login("csrf")
    account_id = await _create_account(sm, login)
    issued = await _issue(sm, account_id, now=_T0)

    async with sm() as session:
        await verify_csrf(session, issued.token, issued.csrf_token)
        with pytest.raises(CsrfError):
            await verify_csrf(session, issued.token, "token-falso")
        with pytest.raises(CsrfError):
            await verify_csrf(session, issued.token, "")

    assert origin_is_allowed("http://localhost:5173") is True
    assert origin_is_allowed("https://malicioso.example") is False
    assert origin_is_allowed(None) is False
    with pytest.raises(CsrfError):
        require_allowed_origin("https://malicioso.example")

    async with sm() as session:
        nuevo = await rotate_csrf_token(
            session, issued.token, now=_T0
        )
        await session.commit()
    assert nuevo != issued.csrf_token
    async with sm() as session:
        with pytest.raises(CsrfError):
            await verify_csrf(session, issued.token, issued.csrf_token)
        await verify_csrf(session, issued.token, nuevo)

    async with sm() as session:
        await revoke_session(session, issued.token, actor=login, now=_T0)
        await session.commit()
    async with sm() as session:
        with pytest.raises(CsrfError):
            await verify_csrf(session, issued.token, nuevo)
