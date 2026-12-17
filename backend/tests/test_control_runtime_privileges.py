"""D-103 prerequisite: production bootstrap ACLs, never AuthContext grants.

REQ-AUTHN-002/003/004/006/009/012, REQ-RBAC-009 and REQ-PROV-004:
real runtime HTTP/SQL, restricted writes, immutable audit and repeatable
bootstrap on private disposable PostgreSQL. No T21A endpoint is introduced.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, AsyncIterator, Iterator
from uuid import uuid4

import psycopg
import pyotp
import pytest
from argon2 import PasswordHasher
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.auth.authentication import authenticate_login
from app.auth.csrf import verify_csrf
from app.auth.errors import AuthenticationError, AuthenticationThrottledError
from app.auth.passwords import hash_password, needs_rehash, verify_password
from app.auth.sessions import create_session, revoke_account_sessions, validate_session
from app.auth.totp import encrypt_totp_secret
from app.control.audit import SecurityEventKind, write_security_event_sync
from app.control.engine import get_control_session
from app.main import app
from app.provisioning import cli
from app.provisioning.cli import init_control
from app.tenancy.resolver import TenantResolver
from tests.helpers.authenticated import verify_test_totp
from tests.helpers.cluster_temporal import cluster_temporal, pg_tool

pytestmark = pytest.mark.critical
_PASSWORD = "Runtime-Prerequisite-2026!"


@dataclass(frozen=True)
class RuntimeControl:
    owner_url: str
    runtime_url: str
    organization_id: str
    role: str

    def owner(self) -> psycopg.Connection[Any]:
        return psycopg.connect(self.owner_url, autocommit=True)

    def runtime(self) -> psycopg.Connection[Any]:
        return psycopg.connect(self.runtime_url, autocommit=True)

    def account(self, role: str = "PA", *, weak_hash: bool = False) -> tuple[str, str, str]:
        login = "runtime-" + uuid4().hex
        secret = pyotp.random_base32()
        password_hash = (
            PasswordHasher(time_cost=1, memory_cost=8192, parallelism=1).hash(_PASSWORD)
            if weak_hash else hash_password(_PASSWORD)
        )
        with self.owner() as conn:
            row = conn.execute(
                "INSERT INTO accounts (login, display_name, role, organization_id, "
                "active, password_hash, totp_secret_enc) "
                "VALUES (%s, %s, %s, %s, true, %s, %s) RETURNING id::text",
                (login, login, role, None if role == "PA" else self.organization_id,
                 password_hash, encrypt_totp_secret(secret) if role in {"PA", "OA"} else None),
            ).fetchone()
        assert row is not None
        return str(row[0]), login, secret


def _acl_snapshot(conn: psycopg.Connection[Any]) -> list[tuple[Any, ...]]:
    return conn.execute(
        "SELECT c.relname, c.relacl::text, a.attname, a.attacl::text "
        "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
        "LEFT JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum > 0 "
        "AND NOT a.attisdropped WHERE n.nspname = 'public' "
        "ORDER BY c.relname, a.attnum"
    ).fetchall()


@pytest.fixture(scope="module")
def runtime_control() -> Iterator[RuntimeControl]:
    if pg_tool("initdb") is None or pg_tool("pg_ctl") is None:
        pytest.skip("binarios de PostgreSQL no disponibles")
    with cluster_temporal() as info:
        control_url = f"postgresql+psycopg://p2admin@/dms_runtime_test?host={info['sock']}"
        first = init_control(admin_url=info["admin_url"], control_url=control_url,
                             os_user="runtime-prerequisite-test")
        assert first.database_created and first.role_created
        native = control_url.replace("+psycopg", "")
        with psycopg.connect(native, autocommit=True) as conn:
            before = _acl_snapshot(conn)
        second = init_control(admin_url=info["admin_url"], control_url=control_url,
                              os_user="runtime-prerequisite-test")
        assert not second.database_created and not second.role_created
        with psycopg.connect(native, autocommit=True) as conn:
            assert _acl_snapshot(conn) == before
            org_id = str(uuid4())
            conn.execute(
                "INSERT INTO organizations (id, slug, display_name, db_name, "
                "db_host, db_port, runtime_role, state) "
                "VALUES (%s, 'runtime-test', 'Runtime test', 'not_created', "
                "'unused', 5432, 'not_created_rt', 'ACTIVE')", (org_id,),
            )
            assert conn.execute(
                "SELECT datname FROM pg_database WHERE datname IN ('p2', 'p2_test')"
            ).fetchall() == []
        yield RuntimeControl(native, native.replace("p2admin@", "dms_control_rt@"),
                             org_id, "dms_control_rt")


async def _runtime_session(runtime_control: RuntimeControl) -> AsyncIterator[AsyncSession]:
    engine = create_async_engine(runtime_control.runtime_url.replace(
        "postgresql://", "postgresql+psycopg://"), poolclass=NullPool)
    try:
        async with async_sessionmaker(engine, expire_on_commit=False)() as session:
            yield session
    finally:
        await engine.dispose()


@pytest.fixture
async def runtime_session(runtime_control: RuntimeControl) -> AsyncIterator[AsyncSession]:
    async for session in _runtime_session(runtime_control):
        yield session


@pytest.fixture
async def runtime_client(runtime_control: RuntimeControl) -> AsyncIterator[AsyncClient]:
    async def control() -> AsyncIterator[AsyncSession]:
        async for session in _runtime_session(runtime_control):
            yield session

    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_control_session] = control
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            yield client
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


def test_REQ_AUTHN_004_runtime_identity_and_exact_write_ceiling(runtime_control: RuntimeControl) -> None:
    """Fresh/repeated bootstrap keeps the actual role and per-column ceilings."""
    allowed_updates = {
        "organizations": {"state", "updated_at"},
        "accounts": {"password_hash", "totp_last_step", "updated_at"},
        "sessions": {"last_seen_at", "csrf_hash", "revoked_at", "elevated_until", "totp_failures"},
    }
    allowed_inserts = {
        "sessions": {"token_hash", "account_id", "csrf_hash", "persistent",
                     "created_at", "last_seen_at", "expires_at", "mfa_pending"},
        "security_audit": {"id", "at", "organization_id", "actor", "event", "result",
                           "target", "details", "correlation_id"},
        "provisioning_requests": {"slug", "display_name", "first_oa_login", "first_oa_name",
                                  "requested_by", "status"},
    }
    allowed_selects = {
        "organizations": {"id", "slug", "display_name", "db_name", "db_host", "db_port",
                          "runtime_role", "state", "failed_step", "created_at", "updated_at"},
        "accounts": {"id", "login", "display_name", "role", "organization_id", "active",
                     "password_hash", "totp_secret_enc", "totp_last_step"},
        "account_permissions": {"account_id", "permission"},
        "sessions": allowed_inserts["sessions"] | {"revoked_at", "elevated_until", "totp_failures"},
        "security_audit": allowed_inserts["security_audit"],
        "provisioning_requests": allowed_inserts["provisioning_requests"] | {
            "id", "result", "created_at", "updated_at"},
    }
    with runtime_control.runtime() as conn:
        assert conn.execute("SELECT current_user, session_user").fetchone() == (
            "dms_control_rt", "dms_control_rt")
        assert conn.execute(
            "SELECT rolsuper, rolcreatedb, rolcreaterole, rolreplication, rolbypassrls "
            "FROM pg_roles WHERE rolname = current_user"
        ).fetchone() == (False,) * 5
        columns = conn.execute(
            "SELECT table_name, column_name FROM information_schema.columns "
            "WHERE table_schema = 'public' ORDER BY table_name, ordinal_position"
        ).fetchall()
        # Catalog visibility is privilege-filtered; inspect all columns as owner below.
        assert columns
        with runtime_control.owner() as owner:
            columns = owner.execute(
                "SELECT table_name, column_name FROM information_schema.columns "
                "WHERE table_schema = 'public' ORDER BY table_name, ordinal_position"
            ).fetchall()
        for table, column in columns:
            update, insert, select = conn.execute(
                "SELECT has_column_privilege(current_user, %s, %s, 'UPDATE'), "
                "has_column_privilege(current_user, %s, %s, 'INSERT'), "
                "has_column_privilege(current_user, %s, %s, 'SELECT')",
                (table, column, table, column, table, column),
            ).fetchone() or (None, None, None)
            assert update == (column in allowed_updates.get(table, set())), (table, column, "UPDATE")
            assert insert == (column in allowed_inserts.get(table, set())), (table, column, "INSERT")
            assert select == (column in allowed_selects.get(table, set())), (table, column, "SELECT")
        assert conn.execute(
            "SELECT has_schema_privilege(current_user, 'public', 'CREATE'), "
            "has_schema_privilege(current_user, 'public', 'USAGE')"
        ).fetchone() == (False, True)
        assert conn.execute(
            "SELECT count(*) FROM pg_class WHERE relowner = current_user::regrole"
        ).fetchone() == (0,)
        assert conn.execute(
            "SELECT count(*) FROM pg_namespace WHERE nspowner = current_user::regrole"
        ).fetchone() == (0,)
        assert conn.execute(
            "SELECT count(*) FROM pg_database WHERE datdba = current_user::regrole"
        ).fetchone() == (0,)
        assert conn.execute(
            "SELECT has_column_privilege(current_user, 'organizations', 'state', 'UPDATE WITH GRANT OPTION'), "
            "has_table_privilege(current_user, 'security_audit', 'INSERT WITH GRANT OPTION')"
        ).fetchone() == (False, False)


@pytest.mark.parametrize("statement", [
    "INSERT INTO accounts (login, display_name, role) VALUES ('forbidden', 'Forbidden', 'PA')",
    "UPDATE accounts SET role = 'PA'",
    "UPDATE accounts SET active = false",
    "UPDATE accounts SET organization_id = NULL",
    "UPDATE accounts SET totp_secret_enc = NULL",
    "SELECT created_at FROM accounts",
    "DELETE FROM accounts",
    "UPDATE organizations SET db_host = 'forged'",
    "UPDATE organizations SET display_name = 'forged'",
    "DELETE FROM organizations",
    "UPDATE sessions SET account_id = gen_random_uuid()",
    "UPDATE sessions SET token_hash = 'forged'",
    "UPDATE sessions SET persistent = true",
    "UPDATE sessions SET expires_at = now() + interval '1 year'",
    "UPDATE sessions SET mfa_pending = false",
    "INSERT INTO sessions (token_hash, account_id, csrf_hash, elevated_until) "
    "VALUES ('forged', gen_random_uuid(), 'forged', now())",
    "DELETE FROM sessions",
    "INSERT INTO account_permissions (account_id, permission) VALUES (gen_random_uuid(), 'plataforma.admin')",
    "UPDATE account_permissions SET permission = 'plataforma.admin'",
    "SELECT created_at FROM account_permissions",
    "SELECT * FROM legacy_actor_map",
    "UPDATE provisioning_requests SET status = 'COMPLETED'",
    "UPDATE provisioning_requests SET result = 'forged'",
    "DELETE FROM provisioning_requests",
    "INSERT INTO provisioning_requests (slug, display_name, first_oa_login, first_oa_name, "
    "requested_by, status, result) VALUES ('forged', 'forged', 'forged', 'forged', 'forged', 'COMPLETED', 'forged')",
    "SELECT * FROM migration_manifest",
    "SELECT * FROM alembic_version",
    "UPDATE security_audit SET result = 'forged'",
    "DELETE FROM security_audit",
    "TRUNCATE security_audit",
    "ALTER TABLE security_audit DISABLE TRIGGER tg_security_audit_inmutable",
    "DROP TRIGGER tg_security_audit_inmutable ON security_audit",
    "SELECT nextval('security_audit_id_seq')",
    "SELECT setval('security_audit_id_seq', 1)",
    "CREATE TABLE public.forbidden_runtime_table (id int)",
    "CREATE DATABASE forbidden_runtime_database",
    "CREATE ROLE forbidden_runtime_role",
])
def test_REQ_RBAC_009_runtime_forbidden_operations(
    runtime_control: RuntimeControl, statement: str,
) -> None:
    """Real runtime must get PostgreSQL 42501, not merely an application denial."""
    with runtime_control.runtime() as conn:
        with pytest.raises(psycopg.errors.InsufficientPrivilege) as denied:
            conn.execute(statement)
        assert denied.value.sqlstate == "42501"


async def test_REQ_AUTHN_002_004_006_runtime_rehash_sessions_and_revocation(
    runtime_control: RuntimeControl, runtime_session: AsyncSession,
) -> None:
    """Production primitives rehash, issue/rotate/expire/revoke with exact ACLs."""
    account_id, login, _ = runtime_control.account(weak_hash=True)
    now = datetime.now(timezone.utc)
    account = await authenticate_login(runtime_session, login=login, password=_PASSWORD)
    first = await create_session(runtime_session, account.id, now=now)
    rotated = await create_session(runtime_session, account.id, previous_token=first.token, now=now)
    persistent = await create_session(runtime_session, account.id, persistent=True, now=now)
    await verify_csrf(runtime_session, rotated.token, rotated.csrf_token)
    assert (await validate_session(runtime_session, rotated.token, now=now)).account_id == account_id
    await runtime_session.commit()
    with runtime_control.owner() as owner:
        row = owner.execute("SELECT password_hash FROM accounts WHERE id = %s", (account_id,)).fetchone()
        assert row is not None and verify_password(_PASSWORD, row[0]) and not needs_rehash(row[0])
    for token in (first.token, rotated.token, persistent.token):
        at = now if token == first.token else now + timedelta(days=8)
        with pytest.raises(AuthenticationError):
            await validate_session(runtime_session, token, now=at)
        await runtime_session.rollback()
    assert await revoke_account_sessions(runtime_session, account_id, actor=login) == 2
    await runtime_session.commit()
    with pytest.raises(AuthenticationError):
        await validate_session(runtime_session, persistent.token, now=now)
    await runtime_session.rollback()
    with runtime_control.owner() as owner:
        assert owner.execute(
            "SELECT count(*) FROM sessions WHERE account_id = %s AND revoked_at IS NOT NULL",
            (account_id,),
        ).fetchone() == (3,)


@pytest.mark.parametrize("role", ["PA", "OA", "SZ"])
async def test_REQ_AUTHN_009_012_runtime_http_login_csrf_mfa_logout(
    runtime_control: RuntimeControl, runtime_client: AsyncClient, role: str,
) -> None:
    """Only the infrastructure dependency changes; real HTTP auth/MFA/CSRF stay active."""
    account_id, login, secret = runtime_control.account(role)
    if role == "SZ":
        with runtime_control.owner() as owner:
            owner.execute("INSERT INTO account_permissions (account_id, permission) VALUES (%s, 'inv_general.ver')",
                          (account_id,))
    response = await runtime_client.post("/api/v1/auth/login", json={
        "login": login, "password": _PASSWORD, "persistent": False,
    })
    assert response.status_code == 200, response.text
    assert response.json()["role"] == role
    csrf = response.json()["csrf_token"]
    if role == "SZ":
        assert "inv_general.ver" in response.json()["permissions"]
    else:
        assert response.json()["permissions"] == []
        code = pyotp.TOTP(secret).now()
        elevated = await verify_test_totp(runtime_client, code, csrf)
        assert elevated.status_code == 200, elevated.text
        # The helper set a fresh CSRF header. The missing-header test below
        # needs to send no CSRF token.
        runtime_client.headers.pop("X-CSRF-Token")
    me = await runtime_client.get("/api/v1/auth/me")
    assert me.status_code == 200 and me.json()["account"]["id"] == account_id
    csrf = me.json()["csrf_token"]
    bad = await runtime_client.post("/api/v1/auth/logout")
    assert bad.status_code == 403
    headers = {"origin": "http://localhost:5173", "x-csrf-token": csrf}
    bad_origin = await runtime_client.post("/api/v1/auth/logout", headers={
        **headers, "origin": "https://untrusted.invalid",
    })
    assert bad_origin.status_code == 403
    if role in {"PA", "OA"}:
        replay = await runtime_client.post("/api/v1/auth/totp/verify", headers=headers,
                                          json={"code": code})
        assert replay.status_code == 401
        assert replay.json()["error"]["code"] == "MFA_FAILED"
    assert (await runtime_client.post("/api/v1/auth/logout", headers=headers)).status_code == 204
    with runtime_control.owner() as owner:
        assert owner.execute("SELECT totp_last_step IS NOT NULL FROM accounts WHERE id = %s",
                             (account_id,)).fetchone() == (role in {"PA", "OA"},)
        sessions = owner.execute(
            "SELECT mfa_pending, revoked_at IS NOT NULL, totp_failures FROM sessions "
            "WHERE account_id = %s ORDER BY mfa_pending DESC", (account_id,)
        ).fetchall()
        assert sessions == (
            [(True, True, 0), (False, True, 1)] if role in {"PA", "OA"}
            else [(False, True, 0)]
        )
        events = owner.execute("SELECT event, result FROM security_audit WHERE actor = %s", (login,)).fetchall()
        if role in {"PA", "OA"}:
            assert ("mfa", "success") in events and ("mfa", "denied") in events
        assert ("session", "success") in events


async def test_REQ_AUTHN_009_runtime_five_failures_persist_challenge_closure(
    runtime_control: RuntimeControl, runtime_client: AsyncClient,
) -> None:
    """T16 failed-MFA counters and audit still commit using the production ACL."""
    account_id, login, secret = runtime_control.account()
    response = await runtime_client.post("/api/v1/auth/login", json={
        "login": login, "password": _PASSWORD, "persistent": False,
    })
    assert response.status_code == 200, response.text
    headers = {"origin": "http://localhost:5173", "x-csrf-token": response.json()["csrf_token"]}
    bad_code = str((int(pyotp.TOTP(secret).now()) + 1) % 1_000_000).zfill(6)
    for attempt in range(5):
        denied = await runtime_client.post("/api/v1/auth/totp/verify", headers=headers,
                                           json={"code": bad_code})
        assert denied.status_code == (401 if attempt < 4 else 429)
    closed = await runtime_client.post("/api/v1/auth/totp/verify", headers=headers,
                                       json={"code": pyotp.TOTP(secret).now()})
    assert closed.status_code == 401
    assert closed.json()["error"]["code"] == "SESSION_INVALID"
    with runtime_control.owner() as owner:
        assert owner.execute("SELECT totp_failures, elevated_until FROM sessions WHERE account_id = %s",
                             (account_id,)).fetchone() == (5, None)
        assert owner.execute("SELECT count(*) FROM security_audit WHERE actor = %s AND result = 'closed'",
                             (login,)).fetchone() == (1,)


async def test_REQ_RBAC_009_012_runtime_existing_platform_request_boundary(
    runtime_control: RuntimeControl, runtime_client: AsyncClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """AC-P09-C prerequisite only: existing T19 request/query, never the runner or new endpoint."""
    lookups = 0

    async def no_tenant(self: TenantResolver, principal: Any) -> Any:
        nonlocal lookups
        lookups += 1
        raise AssertionError("PA web request must not resolve an operational tenant")

    monkeypatch.setattr(TenantResolver, "resolve", no_tenant)
    account_id, login, secret = runtime_control.account()
    logged_in = await runtime_client.post("/api/v1/auth/login", json={
        "login": login, "password": _PASSWORD, "persistent": False,
    })
    assert logged_in.status_code == 200, logged_in.text
    headers = {"origin": "http://localhost:5173", "x-csrf-token": logged_in.json()["csrf_token"]}
    payload = {"slug": "runtime_request", "display_name": "Runtime request",
               "first_oa_login": "pending.runtime", "first_oa_name": "Pending OA"}
    denied = await runtime_client.post("/api/v1/plataforma/organizaciones", headers=headers, json=payload)
    assert denied.status_code == 401 and denied.json()["error"]["code"] == "MFA_LOGIN_REQUIRED"
    elevated = await verify_test_totp(
        runtime_client, pyotp.TOTP(secret).now(), logged_in.json()["csrf_token"]
    )
    assert elevated.status_code == 200, elevated.text
    headers["x-csrf-token"] = runtime_client.headers["X-CSRF-Token"]
    requested = await runtime_client.post("/api/v1/plataforma/organizaciones", headers=headers, json=payload)
    assert requested.status_code == 202, requested.text
    assert requested.json()["status"] == "PENDING" and requested.json()["requested_by"] == login
    listed = await runtime_client.get("/api/v1/plataforma/organizaciones")
    assert listed.status_code == 200
    assert any(row["id"] == requested.json()["id"] for row in listed.json()["requests"])
    detail = await runtime_client.get(f"/api/v1/plataforma/organizaciones/{runtime_control.organization_id}")
    assert detail.status_code == 200 and detail.json()["state"] == "ACTIVE"
    audit = await runtime_client.get("/api/v1/plataforma/auditoria", params={"actor": login})
    assert audit.status_code == 200
    assert any(row["event"] == "provisioning" and row["result"] == "requested" for row in audit.json())
    operational = await runtime_client.get("/api/v1/catalogo")
    assert operational.status_code == 403 and operational.json()["error"]["code"] == "PERMISSION_DENIED"
    with runtime_control.owner() as owner:
        owner.execute(
            "UPDATE sessions SET elevated_until = now() - interval '1 second' "
            "WHERE account_id = %s AND revoked_at IS NULL",
            (account_id,),
        )
    denied = await runtime_client.post("/api/v1/plataforma/organizaciones", headers=headers, json=payload)
    assert denied.status_code == 403 and denied.json()["error"]["code"] == "MFA_REQUIRED"
    assert lookups == 0
    with runtime_control.owner() as owner:
        assert owner.execute("SELECT status, result FROM provisioning_requests WHERE id = %s",
                             (requested.json()["id"],)).fetchone() == ("PENDING", None)
        assert owner.execute("SELECT count(*) FROM organizations WHERE slug = 'runtime_request'").fetchone() == (0,)
        assert owner.execute("SELECT count(*) FROM accounts WHERE login = 'pending.runtime'").fetchone() == (0,)


async def test_REQ_AUTHN_003_runtime_failed_login_throttle(
    runtime_control: RuntimeControl, runtime_session: AsyncSession,
) -> None:
    """Failed attempts append evidence and throttle reads use the real runtime."""
    _, login, _ = runtime_control.account()
    for _ in range(5):
        with pytest.raises(AuthenticationError):
            await authenticate_login(runtime_session, login=login, password="wrong")
        await runtime_session.commit()
    with pytest.raises(AuthenticationThrottledError):
        await authenticate_login(runtime_session, login=login, password=_PASSWORD)
    await runtime_session.commit()
    with runtime_control.owner() as owner:
        assert owner.execute("SELECT count(*) FROM security_audit WHERE actor = %s AND result = 'denied'",
                             (login,)).fetchone() == (5,)


def test_REQ_PROV_004_RBAC_009_runtime_lifecycle_sql_and_audit_atomicity(
    runtime_control: RuntimeControl,
) -> None:
    """Permission prerequisite only: direct SQL exercises no new API/workflow."""
    with runtime_control.runtime() as conn:
        for target in ("SUSPENDED", "ACTIVE"):
            with conn.transaction():
                assert conn.execute("SELECT state FROM organizations WHERE id = %s FOR UPDATE",
                                    (runtime_control.organization_id,)).fetchone() is not None
                conn.execute("UPDATE organizations SET state = %s, updated_at = now() WHERE id = %s",
                             (target, runtime_control.organization_id))
                write_security_event_sync(conn, event=SecurityEventKind.ORGANIZATION,
                    actor="runtime-sql", result="success", organization_id=runtime_control.organization_id,
                    target=runtime_control.organization_id, details={"state": target})
        with pytest.raises(RuntimeError, match="rollback probe"):
            with conn.transaction():
                conn.execute("SELECT state FROM organizations WHERE id = %s FOR UPDATE",
                             (runtime_control.organization_id,))
                conn.execute("UPDATE organizations SET state = 'SUSPENDED', updated_at = now() WHERE id = %s",
                             (runtime_control.organization_id,))
                write_security_event_sync(conn, event=SecurityEventKind.ORGANIZATION,
                    actor="runtime-rollback", result="success", target=runtime_control.organization_id)
                raise RuntimeError("rollback probe")
    with runtime_control.owner() as owner:
        assert owner.execute("SELECT state FROM organizations WHERE id = %s",
                             (runtime_control.organization_id,)).fetchone() == ("ACTIVE",)
        assert owner.execute("SELECT count(*) FROM security_audit WHERE actor = 'runtime-sql'").fetchone() == (2,)
        assert owner.execute("SELECT count(*) FROM security_audit WHERE actor = 'runtime-rollback'").fetchone() == (0,)
        with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
            owner.execute("UPDATE security_audit SET result = 'forged'")


def test_REQ_RBAC_009_bootstrap_grants_rollback_with_failed_audit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A second fresh cluster proves ACL/audit atomicity and existing-DB repair."""
    if pg_tool("initdb") is None or pg_tool("pg_ctl") is None:
        pytest.skip("binarios de PostgreSQL no disponibles")
    with cluster_temporal() as info:
        control_url = f"postgresql+psycopg://p2admin@/dms_runtime_rollback?host={info['sock']}"
        runtime_url = control_url.replace("+psycopg", "").replace("p2admin@", "dms_control_rt@")

        def fail_audit(*args: Any, **kwargs: Any) -> None:
            raise RuntimeError("bootstrap audit unavailable")

        with monkeypatch.context() as patch:
            patch.setattr(cli, "_audit", fail_audit)
            with pytest.raises(RuntimeError, match="bootstrap audit unavailable"):
                init_control(admin_url=info["admin_url"], control_url=control_url)
        with psycopg.connect(runtime_url, autocommit=True) as conn:
            assert conn.execute(
                "SELECT has_column_privilege(current_user, 'organizations', 'state', 'UPDATE'), "
                "has_column_privilege(current_user, 'accounts', 'password_hash', 'UPDATE'), "
                "has_column_privilege(current_user, 'sessions', 'token_hash', 'INSERT')"
            ).fetchone() == (False, False, False)
            assert conn.execute("SELECT count(*) FROM security_audit").fetchone() == (0,)
        repaired = init_control(admin_url=info["admin_url"], control_url=control_url)
        assert not repaired.database_created and not repaired.role_created
        with psycopg.connect(runtime_url, autocommit=True) as conn:
            assert conn.execute("SELECT current_user, session_user").fetchone() == (
                "dms_control_rt", "dms_control_rt")
            assert conn.execute(
                "SELECT has_column_privilege(current_user, 'organizations', 'state', 'UPDATE'), "
                "has_column_privilege(current_user, 'accounts', 'password_hash', 'UPDATE'), "
                "has_column_privilege(current_user, 'sessions', 'token_hash', 'INSERT')"
            ).fetchone() == (True, True, True)
            assert conn.execute("SELECT count(*) FROM security_audit").fetchone() == (1,)
