"""T21A — real runtime HTTP, central atomicity and complete AC-P09-C.

REQ-PROV-004, REQ-RBAC-002/005/006/009/011/012, REQ-AUTHN-004/006/009/012,
REQ-ROUTE-002/003: private T6 clones, production bootstrap grants only.
Owner connections arrange/inspect data; every HTTP request authenticates
through actual dms_control_rt and operational pools use T8 runtime grants.
"""

from __future__ import annotations

import asyncio
import json
import secrets
from contextlib import AsyncExitStack
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, AsyncIterator, Iterator
from uuid import uuid4

import psycopg
import pyotp
import pytest
from httpx import ASGITransport, AsyncClient, Response
from psycopg import sql
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncSession, AsyncSessionTransaction, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool
from sqlalchemy.util.concurrency import greenlet_spawn

from app.auth.passwords import hash_password
from app.auth import principal as principal_module
from app.auth.tokens import hash_opaque_token
from app.auth.totp import TOTP_STEP_SECONDS, encrypt_totp_secret
from app.control import organizations as lifecycle
from app.control.audit import SecurityEventKind
from app.control.engine import get_control_session
from app.main import app
from app.provisioning.cli import CliIO, activate_org_admin, init_control
from app.provisioning.grants import apply_tenant_runtime_grants
from app.provisioning.runner import run_pending_requests
from app.services import catalogo as catalogo_service
from app.tenancy.cache import TenantEngineCache
from app.tenancy.resolver import TenantResolver, get_tenant_resolver
from tests.helpers.authenticated import verify_test_totp
from tests.helpers.cluster_temporal import pg_tool
from tests.helpers.entorno_aislado import crear_entorno_aislado

pytestmark = pytest.mark.critical
_PASSWORD = "Lifecycle-T21A-2026!"
_HASH = hash_password(_PASSWORD)
_PATH = "/api/v1/plataforma/organizaciones/{id}/estado"


def _execute(url: str, query: str, params: tuple[Any, ...] = ()) -> list[Any]:
    with psycopg.connect(url, autocommit=True) as conn:
        cur = conn.execute(query, params)
        return cur.fetchall() if cur.description is not None else []


def _fingerprint(url: str) -> dict[str, str]:
    """All operational rows, including immutable history, without mutating them."""
    with psycopg.connect(url, autocommit=True) as conn:
        tables = conn.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename"
        ).fetchall()
        result = {}
        for (table,) in tables:
            row = conn.execute(sql.SQL(
                "SELECT md5(COALESCE(jsonb_agg(to_jsonb(t) ORDER BY to_jsonb(t)::text)::text, '[]')) "
                "FROM public.{} t"
            ).format(sql.Identifier(table))).fetchone()
            assert row is not None
            result[table] = str(row[0])
        return result


class _CountingCache(TenantEngineCache):
    def __init__(self, checkouts: list[str]) -> None:
        super().__init__(max_entries=4, pool_size=2, max_overflow=0,
                         pool_recycle_seconds=1800, pool_timeout_seconds=5,
                         global_connection_limit=8)
        self.checkouts = checkouts
        self.test_owned_pools: list[Any] = []

    def _build_engine(self, entry: Any, secret: str) -> Any:
        engine = super()._build_engine(entry, secret)
        # Disposal during the in-flight test detaches its old pool. Keep
        # test ownership so teardown can close it AFTER requests drain,
        # rather than relying on garbage collection before DROP DATABASE.
        self.test_owned_pools.append(engine.sync_engine.pool)

        def checkout(*args: Any) -> None:
            self.checkouts.append(entry.organization_id)

        event.listen(engine.sync_engine, "checkout", checkout)
        return engine


@dataclass
class _Identity:
    id: str
    login: str
    secret: str | None


class _World:
    def __init__(self, info: dict[str, Any], suffix: str, directory: Path) -> None:
        self.info = info
        self.control_db = "dms_lctl_" + suffix
        self.databases = {"a": "dms_la_" + suffix, "b": "dms_lb_" + suffix}
        self.organizations = {"a": str(uuid4()), "b": str(uuid4())}
        self.roles = {key: f"dms_l_{suffix}_{key}_rt" for key in ("a", "b")}
        self.control_native = self.url(self.control_db)
        self.control_url = self.control_native.replace("postgresql://", "postgresql+psycopg://")
        runtime_url = self.control_url.replace("p2admin@", "dms_control_rt@")
        self.engine = create_async_engine(runtime_url, poolclass=NullPool)
        self.sm = async_sessionmaker(self.engine, expire_on_commit=False)
        self.secrets_path = directory / "lifecycle-secrets.json"
        self.checkouts: list[str] = []
        self.caches: list[_CountingCache] = []
        self.resolver = self.new_resolver()
        self.identities: dict[str, _Identity] = {}
        self.clients = AsyncExitStack()
        self.overrides: dict[Any, Any] = {}

    def url(self, database: str) -> str:
        return f"postgresql://p2admin@/{database}?host={self.info['sock']}"

    def execute(self, query: str, params: tuple[Any, ...] = ()) -> list[Any]:
        return _execute(self.control_native, query, params)

    def new_resolver(self) -> TenantResolver:
        cache = _CountingCache(self.checkouts)
        self.caches.append(cache)
        return TenantResolver(control_session_factory=self.sm,
                              secrets_file=self.secrets_path, cache=cache)

    def identity(self, role: str, tenant: str = "a") -> _Identity:
        login = "life_" + uuid4().hex
        secret = pyotp.random_base32() if role in {"PA", "OA"} else None
        row = self.execute(
            "INSERT INTO accounts (login, display_name, role, organization_id, active, "
            "password_hash, totp_secret_enc) VALUES (%s,%s,%s,%s,true,%s,%s) RETURNING id::text",
            (login, login, role, None if role == "PA" else self.organizations[tenant],
             _HASH, encrypt_totp_secret(secret) if secret else None),
        )[0]
        return _Identity(str(row[0]), login, secret)

    async def open_client(self, login: str, password: str = _PASSWORD, *,
                          persistent: bool = False, secret: str | None = None) -> AsyncClient:
        client = await self.clients.enter_async_context(AsyncClient(
            transport=ASGITransport(app=app), base_url="http://localhost",
            headers={"Origin": "http://localhost:5173"},
        ))
        response = await client.post("/api/v1/auth/login", json={
            "login": login, "password": password, "persistent": persistent,
        })
        assert response.status_code == 200, response.text
        client.headers["X-CSRF-Token"] = response.json()["csrf_token"]
        if response.json()["role"] in {"OA", "PA"}:
            assert secret is not None
            verified = await verify_test_totp(
                client, pyotp.TOTP(secret).now(), client.headers["X-CSRF-Token"],
            )
            assert verified.status_code == 200, verified.text
        return client

    async def client(self, role: str = "PA", *, elevated: bool = True, persistent: bool = False) -> AsyncClient:
        identity = self.identities[role]
        client = await self.open_client(identity.login, persistent=persistent, secret=identity.secret)
        if identity.secret is not None and not elevated:
            self.execute(
                "UPDATE sessions SET elevated_until = NULL WHERE token_hash = %s",
                (hash_opaque_token(client.cookies["p2_session"]),),
            )
        return client

    async def change(self, client: AsyncClient, state: str, *, target: str | None = None,
                     trace: str | None = None) -> Response:
        return await client.patch(_PATH.format(id=target or self.organizations["a"]),
                                  json={"state": state}, headers={"X-Trace-Id": trace or uuid4().hex})

    def organization(self, tenant: str = "a") -> tuple[Any, ...]:
        return self.execute("SELECT state, updated_at FROM organizations WHERE id = %s",
                            (self.organizations[tenant],))[0]

    def state_events(self) -> list[Any]:
        return self.execute(
            "SELECT actor, organization_id::text, target, result, details, correlation_id, at "
            "FROM security_audit WHERE details->>'action' = 'state_change' ORDER BY id"
        )


@pytest.fixture(scope="module")
def lifecycle_cluster() -> Iterator[dict[str, Any]]:
    if pg_tool("initdb") is None or pg_tool("pg_ctl") is None:
        pytest.skip("binarios de PostgreSQL no disponibles")
    with crear_entorno_aislado() as info:
        init_control(admin_url=info["admin_url"], control_url=info["control_url"], os_user="t21a-operator")
        yield info


@pytest.fixture
async def world(lifecycle_cluster: dict[str, Any], tmp_path: Path) -> AsyncIterator[_World]:
    info = lifecycle_cluster
    world = _World(info, uuid4().hex[:16], tmp_path)
    with psycopg.connect(info["admin_url"], autocommit=True) as admin:
        # The control clone starts from the pristine approved control template, not
        # from the bootstrapped dms_ctl_test: the T26 account-admin installer binds its
        # capability-key file to the database OID, so a clone of an already
        # bootstrapped control database would carry another database's key reference.
        for database, template in ((world.control_db, "dms_ctl_tpl"),
                                   (world.databases["a"], "dms_t_a_test"),
                                   (world.databases["b"], "dms_t_b_test")):
            admin.execute(sql.SQL("CREATE DATABASE {} TEMPLATE {}").format(
                sql.Identifier(database), sql.Identifier(template)))
    # The production bootstrap, not broad fixture DML, grants control access.
    init_control(admin_url=info["admin_url"], control_url=world.control_url, os_user="t21a-operator")
    for key in ("a", "b"):
        with psycopg.connect(world.url(world.databases[key]), autocommit=True) as tenant:
            apply_tenant_runtime_grants(tenant, world.roles[key], "p2admin",
                                       control_database=world.control_db, control_runtime_role="dms_control_rt")
        world.execute(
            "INSERT INTO organizations (id, slug, display_name, db_name, db_host, db_port, runtime_role, state) "
            "VALUES (%s,%s,%s,%s,%s,5432,%s,'ACTIVE')",
            (world.organizations[key], "life-" + key, "Life " + key,
             world.databases[key], info["sock"], world.roles[key]),
        )
    world.secrets_path.write_text(json.dumps({"life-a": secrets.token_urlsafe(24),
                                             "life-b": secrets.token_urlsafe(24)}))
    world.secrets_path.chmod(0o600)
    for role in ("PA", "OA", "SZ", "TC"):
        world.identities[role] = world.identity(role)
    world.identities["OB"] = world.identity("OA", "b")

    async def control_session() -> AsyncIterator[AsyncSession]:
        async with world.sm() as session:
            yield session

    world.overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_control_session] = control_session
    app.dependency_overrides[get_tenant_resolver] = lambda: world.resolver
    try:
        yield world
    finally:
        await world.clients.aclose()
        app.dependency_overrides.clear()
        app.dependency_overrides.update(world.overrides)
        await world.resolver.dispose()
        for cache in world.caches:
            await cache.dispose_all()
            for pool in cache.test_owned_pools:
                await greenlet_spawn(pool.dispose)
        await world.engine.dispose()
        with psycopg.connect(info["admin_url"], autocommit=True) as admin:
            for database in (world.control_db, *world.databases.values()):
                admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(database)))


async def test_REQ_PROV_004_RBAC_009_lifecycle_contract_atomic_audit_and_data(world: _World) -> None:
    pa = await world.client()
    before_a = _fingerprint(world.url(world.databases["a"]))
    before_b = _fingerprint(world.url(world.databases["b"]))
    before_org = world.organization()
    for state in ("SUSPENDED", "ACTIVE"):
        response = await world.change(pa, state, trace="life-" + state)
        assert response.status_code == 200, response.text
        assert set(response.json()) == {"id", "slug", "display_name", "state", "failed_step", "created_at", "updated_at"}
        assert response.json()["state"] == state and response.json()["id"] == world.organizations["a"]
        assert datetime.fromisoformat(response.json()["updated_at"]) == world.organization()[1]
        assert world.organization()[1] != before_org[1]
        assert world.organization()[0] == state
        before_org = world.organization()
    events = world.state_events()
    assert len(events) == 2
    for row, before, after in zip(events, ("ACTIVE", "SUSPENDED"), ("SUSPENDED", "ACTIVE")):
        actor, organization, target, result, details, correlation, at = row
        assert actor == world.identities["PA"].login
        assert organization == target == world.organizations["a"]
        assert result == "success" and at.tzinfo is not None
        assert details == {"action": "state_change", "before": {"state": before}, "after": {"state": after}}
        assert correlation == "life-" + after
    assert _fingerprint(world.url(world.databases["a"])) == before_a
    assert _fingerprint(world.url(world.databases["b"])) == before_b
    assert world.checkouts == []
    async with world.sm() as runtime:
        assert (await runtime.execute(text("SELECT current_user, session_user"))).one() == ("dms_control_rt",) * 2
    # Contract snapshot is inspection only, not the later T25 freeze.
    operation = app.openapi()["paths"][_PATH.replace("{id}", "{organizacion_id}")]["patch"]
    assert "200" in operation["responses"] and "422" in operation["responses"]


@pytest.mark.parametrize(("source", "target"), [
    (source, target) for source in ("PROVISIONING", "PENDING_ADMIN_ACTIVATION", "ACTIVE", "FAILED", "SUSPENDED")
    for target in ("ACTIVE", "SUSPENDED") if (source, target) not in {("ACTIVE", "SUSPENDED"), ("SUSPENDED", "ACTIVE")}
])
async def test_REQ_PROV_002_invalid_and_repeated_transition(world: _World, source: str, target: str) -> None:
    """REQ-PROV-004 / AC-PROV-002.1: the merged identifier's scenario stays active."""
    pa = await world.client()
    world.execute("UPDATE organizations SET state = %s WHERE id = %s", (source, world.organizations["a"]))
    before = world.organization()
    response = await world.change(pa, target)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "ORGANIZATION_STATE_CONFLICT"
    assert world.organization() == before
    events = world.state_events()
    assert len(events) == 1 and events[0][3] == "denied"
    assert events[0][4]["before"] == {"state": source}
    assert events[0][4]["requested_state"] == target
    assert events[0][5] == response.headers["X-Trace-Id"]
    assert world.checkouts == []


@pytest.mark.parametrize("target", ["not-a-uuid", str(uuid4())])
async def test_REQ_PROV_004_missing_organization_is_audited(world: _World, target: str) -> None:
    pa = await world.client()
    before = world.organization()
    response = await world.change(pa, "SUSPENDED", target=target)
    assert response.status_code == 404 and response.json()["error"]["code"] == "ORGANIZATION_NOT_FOUND"
    assert world.organization() == before
    events = world.state_events()
    assert len(events) == 1 and events[0][3] == "denied" and events[0][1] is None
    assert events[0][5] == response.headers["X-Trace-Id"]


@pytest.mark.parametrize("payload", [
    {}, {"state": None}, {"state": True}, {"state": 1}, {"state": "active"},
    {"state": "FAILED"}, {"state": "PROVISIONING"}, {"state": "PENDING_ADMIN_ACTIVATION"},
    {"state": "SUSPENDED", "role": "PA"}, {"state": "SUSPENDED", "db_host": "forged"},
    [], "SUSPENDED",
])
async def test_REQ_AUTHN_012_strict_state_payload(world: _World, payload: Any) -> None:
    pa = await world.client()
    before = world.organization()
    response = await pa.patch(_PATH.format(id=world.organizations["a"]), json=payload)
    assert response.status_code == 422
    assert world.organization() == before and world.state_events() == []
    assert world.checkouts == []


@pytest.mark.parametrize("role", ["anonymous", "invalid", "OA", "SZ", "TC", "OB", "missing_mfa", "expired_mfa", "csrf", "origin"])
async def test_REQ_RBAC_005_AUTHN_009_012_lifecycle_boundary(world: _World, role: str) -> None:
    if role in {"anonymous", "invalid"}:
        client = await world.clients.enter_async_context(AsyncClient(
            transport=ASGITransport(app=app), base_url="http://localhost"))
        if role == "invalid":
            client.cookies.set("p2_session", "untrusted-session")
    else:
        selected = role if role in {"OA", "SZ", "TC", "OB"} else "PA"
        client = await world.client(selected, elevated=(role not in {"missing_mfa"}))
        if role == "expired_mfa":
            world.execute("UPDATE sessions SET elevated_until = now() - interval '1 second' WHERE account_id = %s",
                          (world.identities["PA"].id,))
        if role == "csrf":
            client.headers["X-CSRF-Token"] = "forged"
        if role == "origin":
            client.headers["Origin"] = "https://untrusted.invalid"
    before = world.organization()
    response = await world.change(client, "SUSPENDED")
    expected = 401 if role in {"anonymous", "invalid"} else 403
    assert response.status_code == expected, response.text
    if role in {"OA", "SZ", "TC", "OB"}:
        assert response.json()["error"]["code"] == "PERMISSION_DENIED"
    elif role in {"missing_mfa", "expired_mfa"}:
        assert response.json()["error"]["code"] == "MFA_REQUIRED"
    elif role in {"csrf", "origin"}:
        assert response.json()["error"]["code"] == "CSRF_FAILED"
    assert world.organization() == before and world.state_events() == []
    assert world.checkouts == []
    if role in {"OA", "SZ", "TC", "OB", "missing_mfa", "expired_mfa", "csrf", "origin"}:
        denial = world.execute("SELECT result, correlation_id FROM security_audit "
                               "WHERE event = 'denial' AND target = %s ORDER BY id DESC LIMIT 1",
                               (_PATH.format(id=world.organizations["a"]),))
        assert denial == [("denied", response.headers["X-Trace-Id"])]


@pytest.mark.parametrize("phase", ["before_audit", "after_audit", "commit", "denial_audit"])
async def test_REQ_RBAC_009_state_and_evidence_roll_back(world: _World, monkeypatch: pytest.MonkeyPatch, phase: str) -> None:
    pa = await world.client()
    before = world.organization()
    original_writer = lifecycle.write_security_event
    original_exit = AsyncSessionTransaction.__aexit__

    async def writer(session: AsyncSession, **kwargs: Any) -> int:
        if phase == "before_audit":
            raise RuntimeError("audit unavailable")
        result = await original_writer(session, **kwargs)
        if phase in {"after_audit", "denial_audit"}:
            raise RuntimeError("audit flush interrupted")
        session.info["fail_lifecycle_commit"] = True
        return result

    async def fail_commit(transaction: AsyncSessionTransaction, type_: Any, value: Any, traceback: Any) -> Any:
        if transaction.session.info.get("fail_lifecycle_commit"):
            failure = RuntimeError("commit unavailable")
            await original_exit(transaction, RuntimeError, failure, None)
            raise failure
        return await original_exit(transaction, type_, value, traceback)

    monkeypatch.setattr(lifecycle, "write_security_event", writer)
    if phase == "commit":
        monkeypatch.setattr(AsyncSessionTransaction, "__aexit__", fail_commit)
    response = await world.change(pa, "ACTIVE" if phase == "denial_audit" else "SUSPENDED")
    assert response.status_code == 503 and response.json()["error"]["code"] == "SERVICE_UNAVAILABLE"
    assert world.organization() == before and world.state_events() == []
    assert world.checkouts == []


@pytest.mark.parametrize("opposing", [False, True])
async def test_REQ_PROV_004_postgresql_concurrent_transitions(world: _World, monkeypatch: pytest.MonkeyPatch, opposing: bool) -> None:
    pa = await world.client()
    entered, release = asyncio.Event(), asyncio.Event()
    original = lifecycle.write_security_event

    async def hold_lock(session: AsyncSession, **kwargs: Any) -> int:
        if kwargs["event"] == SecurityEventKind.ORGANIZATION:
            entered.set()
            await release.wait()
        return await original(session, **kwargs)

    monkeypatch.setattr(lifecycle, "write_security_event", hold_lock)
    first = asyncio.create_task(world.change(pa, "SUSPENDED", trace="first"))
    await asyncio.wait_for(entered.wait(), timeout=10)
    second = asyncio.create_task(world.change(pa, "ACTIVE" if opposing else "SUSPENDED", trace="second"))
    try:
        for _ in range(300):
            waits = world.execute("SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() "
                                  "AND wait_event_type = 'Lock' AND query LIKE %s",
                                  ("%organizations%FOR UPDATE%",))
            if waits[0][0] > 0:
                break
            await asyncio.sleep(0.01)
        else:
            pytest.fail("second runtime transaction did not wait for PostgreSQL row lock")
        assert not second.done()
    finally:
        release.set()
        responses = await asyncio.wait_for(asyncio.gather(first, second), timeout=10)
    a, b = responses
    assert a.status_code == 200
    assert b.status_code == (200 if opposing else 409), b.text
    assert world.organization()[0] == ("ACTIVE" if opposing else "SUSPENDED")
    events = world.state_events()
    assert len(events) == 2 and [row[5] for row in events] == ["first", "second"]
    assert events[0][4]["before"] == {"state": "ACTIVE"}
    assert events[0][4]["after"] == {"state": "SUSPENDED"}
    assert events[1][4]["before"] == {"state": "SUSPENDED"}
    if opposing:
        assert events[1][4]["after"] == {"state": "ACTIVE"}
    else:
        assert events[1][3] == "denied"


async def test_REQ_ROUTE_002_003_warm_pools_early_denial_and_other_worker(world: _World) -> None:
    pa = await world.client()
    oa = await world.client("OA", elevated=False)
    ob = await world.client("OB", elevated=False)
    assert (await oa.get("/api/v1/catalogo")).status_code == 200
    assert (await ob.get("/api/v1/catalogo")).status_code == 200
    before = world.resolver.cache.snapshot()
    peer = world.new_resolver()
    try:
        app.dependency_overrides[get_tenant_resolver] = lambda: peer
        assert (await oa.get("/api/v1/catalogo")).status_code == 200
        app.dependency_overrides[get_tenant_resolver] = lambda: world.resolver
        assert (await world.change(pa, "SUSPENDED")).status_code == 200
        assert world.organizations["a"] not in world.resolver.cache.snapshot()
        assert world.resolver.cache.snapshot()[world.organizations["b"]] == before[world.organizations["b"]]
        assert world.organizations["a"] in peer.cache.snapshot()  # lazy worker invalidation
        app.dependency_overrides[get_tenant_resolver] = lambda: peer
        count = len(world.checkouts)
        denied = await oa.get("/api/v1/catalogo", headers={"X-Trace-Id": "suspended-peer"})
        assert denied.status_code == 403 and denied.json()["error"]["code"] == "TENANT_NOT_ACTIVE"
        assert len(world.checkouts) == count and peer.cache.snapshot() == {}
        event_row = world.execute("SELECT actor, organization_id::text, target, correlation_id FROM security_audit "
                                  "WHERE event = 'denial' AND correlation_id = 'suspended-peer'")
        assert event_row == [(world.identities["OA"].login, world.organizations["a"], "/api/v1/catalogo", "suspended-peer")]
        app.dependency_overrides[get_tenant_resolver] = lambda: world.resolver
        assert (await world.change(pa, "ACTIVE")).status_code == 200
        assert (await oa.get("/api/v1/catalogo")).status_code == 200
        assert (await ob.get("/api/v1/catalogo")).status_code == 200
    finally:
        await peer.dispose()
        app.dependency_overrides[get_tenant_resolver] = lambda: world.resolver


@pytest.mark.parametrize("mode", ["normal", "persistent", "idle", "persistent_idle", "absolute", "persistent_absolute", "revoked", "inactive"])
async def test_REQ_AUTHN_004_006_session_validity_across_suspension(world: _World, mode: str) -> None:
    pa = await world.client()
    oa = await world.client("OA", elevated=False, persistent=("persistent" in mode))
    token = hash_opaque_token(oa.cookies["p2_session"])
    session_before = world.execute("SELECT created_at, last_seen_at, expires_at, revoked_at FROM sessions WHERE token_hash = %s", (token,))[0]
    assert (await world.change(pa, "SUSPENDED")).status_code == 200
    count = len(world.checkouts)
    assert (await oa.get("/api/v1/catalogo")).status_code == 403
    assert len(world.checkouts) == count
    assert world.execute("SELECT created_at, last_seen_at, expires_at, revoked_at FROM sessions WHERE token_hash = %s", (token,))[0] == session_before
    if "idle" in mode:
        hours = 13 if mode.startswith("persistent") else 1
        world.execute("UPDATE sessions SET last_seen_at = now() - (%s * interval '1 hour') WHERE token_hash = %s", (hours, token))
    if "absolute" in mode:
        world.execute("UPDATE sessions SET expires_at = now() - interval '1 second' WHERE token_hash = %s", (token,))
    if mode == "revoked":
        world.execute("UPDATE sessions SET revoked_at = now() WHERE token_hash = %s", (token,))
    if mode == "inactive":
        world.execute("UPDATE accounts SET active = false WHERE id = %s", (world.identities["OA"].id,))
    before_reactivation = world.execute("SELECT created_at, last_seen_at, expires_at, revoked_at FROM sessions WHERE token_hash = %s", (token,))[0]
    assert (await world.change(pa, "ACTIVE")).status_code == 200
    assert world.execute("SELECT created_at, last_seen_at, expires_at, revoked_at FROM sessions WHERE token_hash = %s", (token,))[0] == before_reactivation
    response = await oa.get("/api/v1/catalogo")
    assert response.status_code == (200 if mode in {"normal", "persistent"} else 401), response.text


async def test_REQ_ROUTE_003_already_authorized_inflight_request_finishes(world: _World, monkeypatch: pytest.MonkeyPatch) -> None:
    pa = await world.client()
    oa = await world.client("OA", elevated=False)
    entered, release = asyncio.Event(), asyncio.Event()
    original = catalogo_service.listar

    async def held_read(session: AsyncSession, **kwargs: Any) -> Any:
        await session.execute(text("SELECT 1"))  # keep an actual tenant checkout in flight
        entered.set()
        await release.wait()
        return await original(session, **kwargs)

    monkeypatch.setattr(catalogo_service, "listar", held_read)
    pending = asyncio.create_task(oa.get("/api/v1/catalogo"))
    try:
        await asyncio.wait_for(entered.wait(), timeout=10)
        count = len(world.checkouts)
        assert count > 0
        assert (await world.change(pa, "SUSPENDED")).status_code == 200
        assert world.resolver.cache.snapshot() == {}
        denied = await oa.get("/api/v1/catalogo")
        assert denied.status_code == 403 and denied.json()["error"]["code"] == "TENANT_NOT_ACTIVE"
        assert len(world.checkouts) == count and not pending.done()
    finally:
        release.set()
        response = await asyncio.wait_for(pending, timeout=10)
    assert response.status_code == 200, response.text
    assert world.organization()[0] == "SUSPENDED"
    assert len(world.checkouts) == count


@pytest.mark.parametrize("scope", ["role", "grant", "unit"])
async def test_REQ_RBAC_002_004_reactivation_reloads_current_authority(world: _World, scope: str) -> None:
    pa = await world.client()
    identity = world.identities["OA" if scope == "role" else "SZ"]
    unit = int(world.info["seed"]["dms_t_a_test"]["equipo_id"])
    if scope == "grant":
        world.execute("INSERT INTO account_permissions (account_id, permission) VALUES (%s, 'inv_general.ver')", (identity.id,))
    if scope == "unit":
        _execute(world.url(world.databases["a"]), "INSERT INTO equipos_integrantes (equipo_id, usuario, account_id) VALUES (%s,%s,%s)",
                 (unit, identity.login, identity.id))
    user = await world.open_client(identity.login, secret=identity.secret)
    path = {"role": "/api/v1/auditoria", "grant": "/api/v1/inventario/secciones",
            "unit": f"/api/v1/equipos/{unit}/inventario"}[scope]
    assert (await user.get(path)).status_code == 200
    assert (await world.change(pa, "SUSPENDED")).status_code == 200
    if scope == "role":
        world.execute("UPDATE accounts SET role = 'SZ' WHERE id = %s", (identity.id,))
    elif scope == "grant":
        world.execute("DELETE FROM account_permissions WHERE account_id = %s", (identity.id,))
    else:
        _execute(world.url(world.databases["a"]), "DELETE FROM equipos_integrantes WHERE account_id = %s", (identity.id,))
    assert (await world.change(pa, "ACTIVE")).status_code == 200
    denied = await user.get(path)
    assert denied.status_code == 403, denied.text
    assert denied.json()["error"]["actor"] == identity.login
    token = hash_opaque_token(user.cookies["p2_session"])
    sessions = world.execute(
        "SELECT mfa_pending, revoked_at IS NOT NULL, token_hash = %s "
        "FROM sessions WHERE account_id = %s ORDER BY mfa_pending",
        (token, identity.id),
    )
    expected = [(False, False, True)]
    if scope == "role":
        expected.append((True, True, False))
    assert sessions == expected


async def test_REQ_ROUTE_003_postcommit_cleanup_failure_does_not_fake_rollback(world: _World, monkeypatch: pytest.MonkeyPatch) -> None:
    pa = await world.client()
    oa = await world.client("OA", elevated=False)
    assert (await oa.get("/api/v1/catalogo")).status_code == 200
    count = len(world.checkouts)

    async def broken_evict(organization_id: str) -> None:
        raise RuntimeError("pool cleanup unavailable")

    with monkeypatch.context() as patch:
        patch.setattr(world.resolver.cache, "evict", broken_evict)
        response = await world.change(pa, "SUSPENDED")
        assert response.status_code == 503 and response.json()["error"]["code"] == "SERVICE_UNAVAILABLE"
        assert world.organization()[0] == "SUSPENDED"
        assert len(world.state_events()) == 1 and world.state_events()[0][3] == "success"
        assert world.execute("SELECT result FROM security_audit WHERE details->>'action' = 'state_change_cache_cleanup'") == [("cleanup_failed",)]
        assert (await oa.get("/api/v1/catalogo")).status_code == 503
        assert len(world.checkouts) == count
    assert (await oa.get("/api/v1/catalogo")).status_code == 403
    assert world.resolver.cache.snapshot() == {} and len(world.checkouts) == count


async def test_REQ_RBAC_009_suspended_denial_audit_failure_is_fail_closed(world: _World, monkeypatch: pytest.MonkeyPatch) -> None:
    pa = await world.client()
    oa = await world.client("OA", elevated=False)
    assert (await world.change(pa, "SUSPENDED")).status_code == 200

    async def failed_audit(*args: Any, **kwargs: Any) -> int:
        raise RuntimeError("central denial audit unavailable")

    monkeypatch.setattr(principal_module, "write_security_event", failed_audit)
    denied = await oa.get("/api/v1/catalogo")
    assert denied.status_code == 503 and denied.json()["error"]["code"] == "SERVICE_UNAVAILABLE"
    assert world.checkouts == [] and world.organization()[0] == "SUSPENDED"


async def test_REQ_PROV_004_runtime_is_not_owner_and_cannot_open_operational_db(world: _World) -> None:
    with psycopg.connect(world.control_native.replace("p2admin@", "dms_control_rt@"), autocommit=True) as runtime:
        assert runtime.execute("SELECT current_user, session_user").fetchone() == ("dms_control_rt",) * 2
        for query in ("UPDATE security_audit SET result = 'forged'", "DELETE FROM security_audit", "TRUNCATE security_audit",
                      "CREATE DATABASE forbidden_lifecycle", "CREATE ROLE forbidden_lifecycle"):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                runtime.execute(query)
    for key in ("a", "b"):
        with pytest.raises(psycopg.OperationalError, match="permission denied"):
            psycopg.connect(world.url(world.databases[key]).replace("p2admin@", "dms_control_rt@"))


async def test_REQ_RBAC_012_AC_P09_C_real_provision_activate_suspend_reactivate(world: _World, caplog: pytest.LogCaptureFixture) -> None:
    """Full residual: PA HTTP -> real operator runner/metadata check -> CLI -> HTTP lifecycle."""
    pa = await world.client()
    baseline_a = _fingerprint(world.url(world.databases["a"]))
    baseline_b = _fingerprint(world.url(world.databases["b"]))
    payload = {"slug": "t21a_full", "display_name": "T21A full lifecycle",
               "first_oa_login": "oa.t21a.full", "first_oa_name": "First OA"}
    requested = await pa.post("/api/v1/plataforma/organizaciones", json=payload)
    assert requested.status_code == 202 and requested.json()["status"] == "PENDING"
    assert world.checkouts == []
    report = await asyncio.to_thread(run_pending_requests,
        admin_url=world.info["admin_url"], control_url=world.control_url,
        operator="t21a-operator", correlation_id="t21a-full-provision")
    assert len(report.outcomes) == 1 and report.outcomes[0].status == "COMPLETED"
    org_id, database, runtime_role, state = world.execute(
        "SELECT id::text, db_name, runtime_role, state FROM organizations WHERE slug = 't21a_full'"
    )[0]
    assert state == "PENDING_ADMIN_ACTIVATION"
    verification = world.execute(
        "SELECT details FROM security_audit WHERE organization_id = %s AND details->>'step' = 'verification' AND result = 'success'",
        (org_id,),
    )
    assert len(verification) == 1
    assert verification[0][0]["checks"]["metadata_only"] is True
    assert verification[0][0]["operational_tables_with_select"] == []
    premature = await world.change(pa, "ACTIVE", target=org_id)
    assert premature.status_code == 409 and premature.json()["error"]["code"] == "ORGANIZATION_STATE_CONFLICT"
    account = world.execute("SELECT active, password_hash, totp_secret_enc FROM accounts WHERE login = %s", (payload["first_oa_login"],))[0]
    assert account == (False, None, None)
    secret = pyotp.random_base32()
    password = secrets.token_urlsafe(24)
    now = datetime.now(timezone.utc)
    enrollment_step = now - timedelta(seconds=TOTP_STEP_SECONDS)
    answers = iter((password, password, pyotp.TOTP(secret).at(enrollment_step)))
    output: list[str] = []
    activated = await asyncio.to_thread(activate_org_admin,
        tenant=payload["slug"], control_url=world.control_url, os_user="t21a-operator", now=now,
        io=CliIO(prompt_secret=lambda _: next(answers), write=output.append),
        totp_secret_factory=lambda: secret)
    assert activated.tenant_state == "ACTIVE"
    assert world.execute(
        "SELECT actor, target FROM security_audit WHERE organization_id = %s "
        "AND event = 'identity' AND result = 'success' "
        "AND details->>'action' = 'activate-org-admin'", (org_id,),
    ) == [("t21a-operator", payload["first_oa_login"])]
    # Protected operator supplies runtime secret metadata; PA never receives credentials.
    secrets_data = json.loads(world.secrets_path.read_text())
    secrets_data[payload["slug"]] = secrets.token_urlsafe(24)
    world.secrets_path.write_text(json.dumps(secrets_data))
    world.secrets_path.chmod(0o600)
    _execute(world.url(database), "INSERT INTO categorias (nombre) VALUES ('T21A preserved data')")
    baseline = _fingerprint(world.url(database))
    oa = await world.open_client(payload["first_oa_login"], password, secret=secret)
    assert (await oa.get("/api/v1/catalogo")).status_code == 200
    checkout_count = len(world.checkouts)
    suspended = await world.change(pa, "SUSPENDED", target=org_id, trace="ac-p09-c-suspend")
    assert suspended.status_code == 200 and suspended.json()["state"] == "SUSPENDED"
    detail = await pa.get(f"/api/v1/plataforma/organizaciones/{org_id}")
    assert detail.status_code == 200 and detail.json()["state"] == "SUSPENDED"
    assert (await oa.get("/api/v1/catalogo")).status_code == 403
    for path in ("/api/v1/catalogo", "/api/v1/equipos", "/api/v1/movimientos", "/api/v1/fibra",
                 "/api/v1/auditoria", "/api/v1/usuarios", "/api/v1/permisos", "/api/v1/organizacion/auditoria"):
        response = await pa.get(path)
        assert response.status_code == 403 and response.json()["error"]["code"] == "PERMISSION_DENIED"
    role_assignment = await pa.patch(f"/api/v1/usuarios/{world.identities['PA'].id}", json={"role": "OA"})
    assert role_assignment.status_code == 403
    assert world.execute("SELECT role, organization_id FROM accounts WHERE id = %s", (world.identities["PA"].id,)) == [("PA", None)]
    assert len(world.checkouts) == checkout_count
    assert (await world.change(pa, "ACTIVE", target=org_id, trace="ac-p09-c-reactivate")).status_code == 200
    assert (await oa.get("/api/v1/catalogo")).status_code == 200
    assert _fingerprint(world.url(database)) == baseline
    assert _fingerprint(world.url(world.databases["a"])) == baseline_a
    assert _fingerprint(world.url(world.databases["b"])) == baseline_b
    with psycopg.connect(world.url(database), autocommit=True) as verifier:
        verifier.execute("SET ROLE dms_verify")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            verifier.execute("SELECT * FROM catalogo_materiales")
    with pytest.raises(psycopg.OperationalError, match="permission denied"):
        psycopg.connect(world.url(database).replace("p2admin@", "dms_control_rt@"))
    blob = json.dumps(world.execute("SELECT actor, target, details FROM security_audit"), default=str)
    for protected in (password, secret):
        assert protected not in blob and protected not in detail.text and protected not in suspended.text
        assert protected not in caplog.text
    assert "t21a-operator" in blob
