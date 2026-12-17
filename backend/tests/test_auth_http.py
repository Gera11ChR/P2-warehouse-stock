"""T16 — autenticación, sesión, CSRF, RBAC y routing por tenant sobre HTTP.

Cubre REQ-AUTHN-001/003/004/006/008/012, REQ-RBAC-006/011 y REQ-ROUTE-001:
login local con cookie/sesión, CSRF, logout/replay, identidad solo desde la
sesión (X-Actor ignorado), deny-by-default por ruta, resolución de tenant
solo desde el principal, permisos PA/OA/SZ y paths fail-closed.

El clúster es efímero (`initdb`/`pg_ctl` en /tmp/opencode) y se destruye al
terminar el módulo; `p2` y `p2_test` no participan.
"""

from __future__ import annotations

import asyncio
import json
import re
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any, AsyncIterator, Iterator, cast
from uuid import uuid4

import psycopg
import pyotp
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.auth.errors import MfaRequiredError
from app.auth.passwords import hash_password
from app.auth.permissions import (
    PUBLIC_ROUTES,
    ROLE_PA,
    Permission,
)
from app.auth.principal import Principal
from app.auth.tokens import hash_opaque_token
from app.auth.totp import encrypt_totp_secret
from app.control.engine import get_control_session
from app.errors import AuthorizationError
from app.main import app
from app.provisioning.grants import apply_tenant_runtime_grants
from app.revision import EXPECTED_TENANT_REVISION
from app.security import authorize
from app.tenancy.resolver import (
    TenantEngineCache,
    TenantResolver,
    get_tenant_resolver,
)
from tests.helpers.cluster_temporal import pg_tool
from tests.helpers.authenticated import verify_test_totp
from tests.helpers.entorno_aislado import crear_entorno_aislado

pytestmark = pytest.mark.critical

_DB_A = "dms_t_a_test"
_DB_B = "dms_t_b_test"
_ROLE_A = "dms_t16_a_rt"
_ROLE_B = "dms_t16_b_rt"
_SLUG_A = "tenant-a"
_SLUG_B = "tenant-b"
_MARK_B = "T16-B-ONLY"

_PASSWORD = "T16Password-2026!"
_PA_LOGIN = "pa.t16"
_OA_LOGIN = "oa.t16"
_OA_TOTP_LOGIN = "oa.totp"
_SZ_LOGIN = "sz.t16"
_SZ_GENERAL_LOGIN = "sz.general"
_INACTIVE_LOGIN = "inactive.t16"
_OA_TOTP_SECRET = "KRSXG5CTMVRXEZLU"


def _sql(
    url: str,
    query: str,
    params: tuple[Any, ...] = (),
) -> list[tuple[Any, ...]]:
    with psycopg.connect(url, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(query, params)
            if cur.description is not None:
                return cur.fetchall()
            return []


def _insert_account(
    control_native: str,
    *,
    login: str,
    role: str,
    organization_id: str | None,
    password: str,
    active: bool = True,
    totp_secret: str | None = None,
) -> str:
    row = _sql(
        control_native,
        "INSERT INTO accounts "
        "(login, display_name, role, organization_id, active, "
        "password_hash, totp_secret_enc, totp_last_step) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, NULL) "
        "RETURNING id::text",
        (
            login,
            f"Display {login}",
            role,
            organization_id,
            active,
            hash_password(password),
            encrypt_totp_secret(totp_secret) if totp_secret else None,
        ),
    )
    return str(row[0][0])


def _write_secrets(path: Any, data: dict[str, str]) -> None:
    path.write_text(json.dumps(data), encoding="utf-8")
    path.chmod(0o600)


@pytest.fixture(scope="module")
def entorno_t16(
    tmp_path_factory: pytest.TempPathFactory,
) -> Iterator[dict[str, Any]]:
    if pg_tool("initdb") is None or pg_tool("pg_ctl") is None:
        pytest.skip("binarios de PostgreSQL no disponibles")

    with crear_entorno_aislado() as info:
        for native_key, role in (
            ("tenant_a_native_url", _ROLE_A),
            ("tenant_b_native_url", _ROLE_B),
        ):
            with psycopg.connect(info[native_key], autocommit=True) as conn:
                apply_tenant_runtime_grants(conn, role, "p2admin")

        organization_a = str(uuid4())
        organization_b = str(uuid4())
        with psycopg.connect(
            info["control_native_url"], autocommit=True
        ) as conn:
            for org_id, slug, database, role in (
                (organization_a, _SLUG_A, _DB_A, _ROLE_A),
                (organization_b, _SLUG_B, _DB_B, _ROLE_B),
            ):
                conn.execute(
                    "INSERT INTO organizations "
                    "(id, slug, display_name, db_name, db_host, db_port, "
                    "runtime_role, state) "
                    "VALUES (%s, %s, %s, %s, %s, 5432, %s, 'ACTIVE')",
                    (
                        org_id,
                        slug,
                        f"Tenant {slug}",
                        database,
                        info["sock"],
                        role,
                    ),
                )

        _insert_account(
            info["control_native_url"],
            login=_PA_LOGIN,
            role=ROLE_PA,
            organization_id=None,
            password=_PASSWORD,
            totp_secret=_OA_TOTP_SECRET,
        )
        _insert_account(
            info["control_native_url"],
            login=_OA_LOGIN,
            role="OA",
            organization_id=organization_a,
            password=_PASSWORD,
            totp_secret=_OA_TOTP_SECRET,
        )
        totp_account = _insert_account(
            info["control_native_url"],
            login=_OA_TOTP_LOGIN,
            role="OA",
            organization_id=organization_a,
            password=_PASSWORD,
            totp_secret=_OA_TOTP_SECRET,
        )
        _insert_account(
            info["control_native_url"],
            login=_SZ_LOGIN,
            role="SZ",
            organization_id=organization_a,
            password=_PASSWORD,
        )
        sz_general = _insert_account(
            info["control_native_url"],
            login=_SZ_GENERAL_LOGIN,
            role="SZ",
            organization_id=organization_a,
            password=_PASSWORD,
        )
        _insert_account(
            info["control_native_url"],
            login=_INACTIVE_LOGIN,
            role="SZ",
            organization_id=organization_a,
            password=_PASSWORD,
            active=False,
        )
        _sql(
            info["control_native_url"],
            "INSERT INTO account_permissions (account_id, permission) "
            "VALUES (%s, %s)",
            (sz_general, Permission.INV_GENERAL_VER),
        )

        secrets_dir = tmp_path_factory.mktemp("t16-secrets")
        secrets_path = secrets_dir / "tenant-secrets.json"
        _write_secrets(
            secrets_path, {_SLUG_A: "secret-a", _SLUG_B: "secret-b"}
        )

        _sql(
            info["tenant_b_native_url"],
            "INSERT INTO secciones (nombre, tipo) VALUES (%s, 'GENERAL')",
            (_MARK_B,),
        )
        _sql(
            info["tenant_a_native_url"],
            "INSERT INTO secciones (nombre, tipo) "
            "VALUES ('T16-A-ONLY', 'GENERAL')",
        )

        yield {
            **info,
            "org_a": organization_a,
            "org_b": organization_b,
            "secrets_path": secrets_path,
            "totp_account": totp_account,
        }


@pytest.fixture
async def cliente(
    entorno_t16: dict[str, Any],
) -> AsyncIterator[AsyncClient]:
    _sql(
        entorno_t16["control_native_url"],
        "UPDATE accounts SET totp_last_step = NULL WHERE login IN (%s, %s, %s)",
        (_OA_LOGIN, _OA_TOTP_LOGIN, _PA_LOGIN),
    )
    control_engine = create_async_engine(entorno_t16["control_url"])
    control_sm = async_sessionmaker(
        control_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    cache = TenantEngineCache(
        max_entries=10,
        pool_size=5,
        max_overflow=5,
        pool_recycle_seconds=1800,
        pool_timeout_seconds=30,
        global_connection_limit=100,
    )
    resolver = TenantResolver(
        control_session_factory=control_sm,
        secrets_file=entorno_t16["secrets_path"],
        cache=cache,
        expected_revision=EXPECTED_TENANT_REVISION,
    )

    async def _control_override() -> AsyncIterator[AsyncSession]:
        async with control_sm() as session:
            yield session

    previous = dict(app.dependency_overrides)
    app.dependency_overrides[get_control_session] = _control_override
    app.dependency_overrides[get_tenant_resolver] = lambda: resolver
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            yield client
    finally:
        app.dependency_overrides = previous
        await cache.dispose_all()
        await control_engine.dispose()


def _headers(csrf: str, origin: str = "http://localhost:5173") -> dict[str, str]:
    return {"X-CSRF-Token": csrf, "Origin": origin}


async def _login(
    client: AsyncClient,
    login: str = _OA_LOGIN,
    password: str = _PASSWORD,
    *,
    pending: bool = False,
) -> dict[str, Any]:
    response = await client.post(
        "/api/v1/auth/login",
        json={"login": login, "password": password},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    if data["role"] in {"PA", "OA"} and not pending:
        verified = await verify_test_totp(
            client, pyotp.TOTP(_OA_TOTP_SECRET).now(), data["csrf_token"]
        )
        assert verified.status_code == 200, verified.text
        data["csrf_token"] = client.headers.pop("X-CSRF-Token")
    return data


def _set_org_state(
    control_native: str, organization_id: str, state: str
) -> None:
    _sql(
        control_native,
        "UPDATE organizations SET state = %s, updated_at = now() "
        "WHERE id = %s",
        (state, organization_id),
    )


async def test_REQ_AUTHN_001_login_me_y_cookie(
    entorno_t16: dict[str, Any], cliente: AsyncClient
) -> None:
    data = await _login(cliente)
    assert data["account"]["login"] == _OA_LOGIN
    assert data["role"] == "OA"
    assert data["organization"]["slug"] == _SLUG_A
    assert data["permissions"] == []
    assert data["csrf_token"]
    assert data["mfa_enrolled"] is True

    assert cliente.cookies.get("p2_session")

    response = await cliente.get("/api/v1/auth/me")
    assert response.status_code == 200, response.text
    me = response.json()
    assert me["account"]["login"] == _OA_LOGIN
    assert me["organization"]["slug"] == _SLUG_A
    assert me["csrf_token"] != data["csrf_token"]
    assert Permission.INV_GENERAL_VER in me["permissions"]
    assert me["elevated_until"] is not None


async def test_REQ_AUTHN_001_2_fallos_genericos_y_sin_tenant(
    entorno_t16: dict[str, Any], cliente: AsyncClient
) -> None:
    sentinel = lambda: (_ for _ in ()).throw(
        AssertionError("login no debe resolver tenant")
    )
    app.dependency_overrides[get_tenant_resolver] = sentinel

    wrong = await cliente.post(
        "/api/v1/auth/login",
        json={"login": "desconocido.t16", "password": "incorrecta"},
    )
    inactive = await cliente.post(
        "/api/v1/auth/login",
        json={"login": _INACTIVE_LOGIN, "password": _PASSWORD},
    )
    assert wrong.status_code == 401
    assert inactive.status_code == 401
    assert wrong.json() == inactive.json()
    assert wrong.json()["error"]["code"] == "AUTHENTICATION_FAILED"

    denied = _sql(
        entorno_t16["control_native_url"],
        "SELECT count(*) FROM security_audit "
        "WHERE event = 'authentication' AND result = 'denied'",
    )
    assert int(denied[0][0]) >= 2


async def test_REQ_AUTHN_008_1_x_actor_ignorado(
    entorno_t16: dict[str, Any], cliente: AsyncClient
) -> None:
    await _login(cliente, _SZ_LOGIN)
    response = await cliente.get(
        "/api/v1/auth/me",
        headers={"X-Actor": _OA_LOGIN},
    )
    assert response.status_code == 200, response.text
    assert response.json()["account"]["login"] == _SZ_LOGIN
    assert response.json()["role"] == "SZ"

    denied = await cliente.get(
        "/api/v1/inventario/secciones",
        headers={"X-Actor": _OA_LOGIN},
    )
    assert denied.status_code == 403, denied.text


async def test_REQ_AUTHN_008_2_sin_sesion_todas_las_rutas(
    cliente: AsyncClient,
) -> None:
    spec = app.openapi()
    pendientes: list[tuple[str, str]] = []
    for path, operations in spec["paths"].items():
        for method in operations:
            upper = method.upper()
            if upper not in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
                continue
            key = (upper, path)
            if key in PUBLIC_ROUTES:
                continue
            pendientes.append((upper, path))

    for method, path in pendientes:
        real_path = re.sub(r"\{[^}]+\}", "1", path)
        kwargs: dict[str, Any] = {}
        if method in {"POST", "PUT", "PATCH"}:
            kwargs["json"] = {}
        response = await cliente.request(method, real_path, **kwargs)
        assert response.status_code == 401, (
            method,
            path,
            response.status_code,
            response.text,
        )


async def test_REQ_AUTHN_012_csrf_y_rotacion(
    cliente: AsyncClient,
) -> None:
    data = await _login(cliente)
    csrf = data["csrf_token"]

    no_token = await cliente.post("/api/v1/auth/logout")
    assert no_token.status_code == 403
    wrong_origin = await cliente.post(
        "/api/v1/auth/logout",
        headers=_headers(csrf, origin="http://evil.example"),
    )
    assert wrong_origin.status_code == 403
    still_valid = await cliente.get("/api/v1/auth/me")
    assert still_valid.status_code == 200
    me = still_valid.json()
    old_token = csrf
    new_token = me["csrf_token"]
    assert new_token != old_token
    stale = await cliente.post(
        "/api/v1/auth/logout", headers=_headers(old_token)
    )
    assert stale.status_code == 403
    logged_out = await cliente.post(
        "/api/v1/auth/logout", headers=_headers(new_token)
    )
    assert logged_out.status_code == 204
    assert (await cliente.get("/api/v1/auth/me")).status_code == 401


async def test_REQ_AUTHN_006_logout_replay(
    cliente: AsyncClient,
) -> None:
    await _login(cliente)
    old_cookie = cliente.cookies.get("p2_session")
    assert old_cookie
    me = (await cliente.get("/api/v1/auth/me")).json()
    logout = await cliente.post(
        "/api/v1/auth/logout", headers=_headers(me["csrf_token"])
    )
    assert logout.status_code == 204

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as replay:
        replay.cookies.set("p2_session", old_cookie)
        response = await replay.get("/api/v1/auth/me")
        assert response.status_code == 401


async def test_REQ_RBAC_006_2_permisos_y_tenant(
    entorno_t16: dict[str, Any], cliente: AsyncClient
) -> None:
    await _login(cliente, _SZ_LOGIN)
    assert (await cliente.get("/api/v1/catalogo")).status_code == 200
    denied = await cliente.get("/api/v1/inventario/secciones")
    assert denied.status_code == 403

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as general:
        await _login(general, _SZ_GENERAL_LOGIN)
        response = await general.get("/api/v1/inventario/secciones")
        assert response.status_code == 200, response.text
        nombres = {
            str(item["nombre"]) for item in response.json()
        }
        assert "T16-A-ONLY" in nombres
        assert _MARK_B not in nombres

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as pa:
        await _login(pa, _PA_LOGIN)
        assert (await pa.get("/api/v1/catalogo")).status_code == 403
        assert (await pa.get("/api/v1/auth/me")).status_code == 200

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as oa:
        await _login(oa, _OA_LOGIN)
        assert (await oa.get("/api/v1/catalogo")).status_code == 200


async def test_REQ_ROUTE_001_selectores_de_tenant_forjados(
    entorno_t16: dict[str, Any], cliente: AsyncClient
) -> None:
    await _login(cliente, _SZ_GENERAL_LOGIN)
    response = await cliente.get(
        "/api/v1/inventario/secciones?tenant=tenant-b&db_name=dms_t_b_test",
        headers={
            "X-Tenant": "tenant-b",
            "X-Actor": _OA_LOGIN,
        },
    )
    assert response.status_code == 200, response.text
    nombres = {str(item["nombre"]) for item in response.json()}
    assert "T16-A-ONLY" in nombres
    assert _MARK_B not in nombres


async def test_REQ_AUTHN_009_totp_http(
    entorno_t16: dict[str, Any], cliente: AsyncClient
) -> None:
    data = await _login(cliente, _OA_TOTP_LOGIN, pending=True)
    assert data["mfa_enrolled"] is True
    code = pyotp.TOTP(_OA_TOTP_SECRET).now()
    response = await cliente.post(
        "/api/v1/auth/totp/verify",
        json={"code": code},
        headers=_headers(data["csrf_token"]),
    )
    assert response.status_code == 200, response.text
    assert response.json()["elevated_until"] is not None
    me = (await cliente.get("/api/v1/auth/me")).json()
    assert me["elevated_until"] is not None


async def test_REQ_ROUTE_002_tenant_no_activo_y_control_caido(
    entorno_t16: dict[str, Any], cliente: AsyncClient
) -> None:
    await _login(cliente)
    control = entorno_t16["control_native_url"]
    organization_a = entorno_t16["org_a"]
    try:
        _set_org_state(control, organization_a, "SUSPENDED")
        denied = await cliente.get("/api/v1/auth/me")
        assert denied.status_code == 403
        assert denied.json()["error"]["code"] == "TENANT_NOT_ACTIVE"
    finally:
        _set_org_state(control, organization_a, "ACTIVE")

    bad_engine = create_async_engine(
        "postgresql+psycopg://p2admin@127.0.0.1:1/dms_control"
        "?connect_timeout=1"
    )
    bad_sm = async_sessionmaker(
        bad_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    async def _bad_control() -> AsyncIterator[AsyncSession]:
        async with bad_sm() as session:
            yield session

    app.dependency_overrides[get_control_session] = _bad_control
    try:
        response = await cliente.get("/api/v1/auth/me")
        assert response.status_code == 503, response.text
    finally:
        await bad_engine.dispose()


async def test_authorize_default_deny_y_mfa_flag(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    principal = Principal(
        account_id="a",
        login=_OA_LOGIN,
        display_name="OA",
        role="OA",
        organization_id="00000000-0000-0000-0000-000000000001",
        organization=None,
        permissions=frozenset({Permission.CATALOGO_VER}),
        persistent=False,
        elevated_until=None,
        session_token="token",
        mfa_enrolled=False,
    )
    unknown = cast(
        Any,
        SimpleNamespace(
            scope={"route": SimpleNamespace(path="/api/v1/desconocida")},
            method="GET",
            url=SimpleNamespace(path="/api/v1/desconocida"),
        ),
    )
    with pytest.raises(AuthorizationError):
        await authorize(unknown, principal)

    monkeypatch.setattr(
        "app.security.route_requires_mfa", lambda _method, _path: True
    )
    catalogo = cast(
        Any,
        SimpleNamespace(
            scope={"route": SimpleNamespace(path="/api/v1/catalogo")},
            method="GET",
            url=SimpleNamespace(path="/api/v1/catalogo"),
        ),
    )
    with pytest.raises(MfaRequiredError):
        await authorize(catalogo, principal)

    elevated = Principal(
        account_id=principal.account_id,
        login=principal.login,
        display_name=principal.display_name,
        role=principal.role,
        organization_id=principal.organization_id,
        organization=None,
        permissions=principal.permissions,
        persistent=False,
        elevated_until=datetime.now(timezone.utc) + timedelta(minutes=1),
        session_token="token",
        mfa_enrolled=True,
    )
    await authorize(catalogo, elevated)


async def test_cors_csrf_token_y_no_x_actor(cliente: AsyncClient) -> None:
    allow = await cliente.options(
        "/api/v1/catalogo",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "X-CSRF-Token",
        },
    )
    assert allow.status_code == 200
    assert "x-csrf-token" in allow.headers.get(
        "access-control-allow-headers", ""
    ).lower()

    denied = await cliente.options(
        "/api/v1/catalogo",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "X-Actor",
        },
    )
    assert denied.status_code == 400


async def test_t16_f1_fallos_mfa_persisten_y_cierran_challenge(
    entorno_t16: dict[str, Any], cliente: AsyncClient
) -> None:
    login = f"mfa.{uuid4().hex}"
    account_id = _insert_account(
        entorno_t16["control_native_url"], login=login, role="OA",
        organization_id=entorno_t16["org_a"], password=_PASSWORD,
        totp_secret=_OA_TOTP_SECRET,
    )
    data = await _login(cliente, login)
    token = cliente.cookies.get("p2_session")
    assert token
    _sql(entorno_t16["control_native_url"],
         "UPDATE sessions SET elevated_until = now() + interval '5 minutes' WHERE token_hash = %s",
         (hash_opaque_token(token),))

    invalid = next(code for code in ("000000", "111111", "222222", "333333")
                   if not pyotp.TOTP(_OA_TOTP_SECRET).verify(code, valid_window=1))
    for attempt in range(1, 6):
        response = await cliente.post(
            "/api/v1/auth/totp/verify", json={"code": invalid},
            headers=_headers(data["csrf_token"]),
        )
        assert response.status_code == (429 if attempt == 5 else 401)
        row = _sql(entorno_t16["control_native_url"],
                   "SELECT totp_failures, elevated_until FROM sessions WHERE token_hash = %s",
                   (hash_opaque_token(token),))[0]
        assert row == (attempt, None)
        events = _sql(entorno_t16["control_native_url"],
                      "SELECT count(*) FROM security_audit WHERE event = 'mfa' AND target = %s AND result IN ('denied','closed')",
                      (account_id,))[0][0]
        assert events == attempt
    response = await cliente.post(
        "/api/v1/auth/totp/verify", json={"code": pyotp.TOTP(_OA_TOTP_SECRET).now()},
        headers=_headers(data["csrf_token"]),
    )
    assert response.status_code == 429


async def test_t16_f2_authenticated_write_transaction(
    entorno_t16: dict[str, Any], cliente: AsyncClient
) -> None:
    data = await _login(cliente)
    name = f"T16-{uuid4().hex}"
    response = await cliente.post(
        "/api/v1/catalogo/categorias", json={"nombre": name},
        headers=_headers(data["csrf_token"]),
    )
    assert response.status_code == 201, response.text
    assert _sql(entorno_t16["tenant_a_native_url"],
                "SELECT count(*) FROM categorias WHERE nombre = %s", (name,))[0][0] == 1


@pytest.mark.parametrize("grant", [Permission.INV_FO_VER, Permission.TRANSFERENCIAS_OPERAR])
async def test_t16_f3_general_requires_general_read(
    entorno_t16: dict[str, Any], cliente: AsyncClient, grant: str
) -> None:
    login = f"sz.{uuid4().hex}"
    account_id = _insert_account(
        entorno_t16["control_native_url"], login=login, role="SZ",
        organization_id=entorno_t16["org_a"], password=_PASSWORD,
    )
    _sql(entorno_t16["control_native_url"],
         "INSERT INTO account_permissions (account_id, permission) VALUES (%s, %s)",
         (account_id, grant))
    await _login(cliente, login)
    section_id = _sql(entorno_t16["tenant_a_native_url"],
                      "SELECT almacen_id FROM secciones WHERE nombre = 'T16-A-ONLY'")[0][0]
    response = await cliente.get(f"/api/v1/inventario/secciones/{section_id}")
    assert response.status_code == 403, response.text


async def test_t16_f4_validation_never_returns_auth_secrets(cliente: AsyncClient) -> None:
    secret = "SENTINEL-" + "a" * 129
    response = await cliente.post(
        "/api/v1/auth/login", json={"login": "test", "password": secret}
    )
    assert response.status_code == 422
    assert secret not in response.text


async def test_t16_f5_relogin_revokes_old_cookie(cliente: AsyncClient) -> None:
    await _login(cliente)
    old = cliente.cookies.get("p2_session")
    assert old
    await _login(cliente, pending=True)
    assert cliente.cookies.get("p2_session") != old
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as replay:
        replay.cookies.set("p2_session", old)
        assert (await replay.get("/api/v1/auth/me")).status_code == 401


async def test_t16_f6_permission_denial_persisted(
    entorno_t16: dict[str, Any], cliente: AsyncClient
) -> None:
    await _login(cliente, _SZ_LOGIN)
    response = await cliente.get("/api/v1/inventario/secciones", headers={"X-Trace-Id": "t16-denial-test"})
    assert response.status_code == 403
    rows = _sql(entorno_t16["control_native_url"],
                "SELECT actor, organization_id::text, target, correlation_id FROM security_audit WHERE event = 'denial' AND correlation_id = %s",
                ("t16-denial-test",))
    assert rows == [(_SZ_LOGIN, entorno_t16["org_a"], "/api/v1/inventario/secciones", "t16-denial-test")]


@pytest.mark.parametrize(
    ("grants", "general", "fiber", "summary"),
    [
        ((), 403, 403, 403),
        ((Permission.INV_GENERAL_VER,), 200, 403, 403),
        ((Permission.INV_FO_VER,), 403, 200, 403),
        ((Permission.TRANSFERENCIAS_OPERAR,), 403, 403, 403),
        ((Permission.INV_GENERAL_VER, Permission.INV_FO_VER), 200, 200, 200),
    ],
)
async def test_t16_f3_inventory_read_matrix(
    entorno_t16: dict[str, Any], cliente: AsyncClient,
    grants: tuple[str, ...], general: int, fiber: int, summary: int,
) -> None:
    login = f"matrix.{uuid4().hex}"
    account_id = _insert_account(
        entorno_t16["control_native_url"], login=login, role="SZ",
        organization_id=entorno_t16["org_a"], password=_PASSWORD,
    )
    for grant in grants:
        _sql(entorno_t16["control_native_url"],
             "INSERT INTO account_permissions (account_id, permission) VALUES (%s, %s)",
             (account_id, grant))
    await _login(cliente, login)
    assert (await cliente.get("/api/v1/inventario/secciones")).status_code == general
    assert (await cliente.get("/api/v1/fibra")).status_code == fiber
    assert (await cliente.get("/api/v1/inventario/resumen-general")).status_code == summary


@pytest.mark.parametrize("payload", [
    {"login": "test", "password": "SENTINEL-" + "x" * 129},
    {"login": "test", "password": {"nested": "SENTINEL-nested"}},
    {"login": "test", "password": "valid", "SENTINEL-key": "SENTINEL-value"},
    ["SENTINEL-body"],
])
async def test_t16_f4_validation_redacts_all_auth_input(
    cliente: AsyncClient, caplog: pytest.LogCaptureFixture, payload: Any
) -> None:
    with caplog.at_level("INFO", logger="p2.inventory"):
        response = await cliente.post("/api/v1/auth/login", json=payload)
    assert response.status_code == 422
    assert "SENTINEL" not in response.text
    assert "SENTINEL" not in caplog.text


async def test_t16_f4_totp_validation_redacted(cliente: AsyncClient) -> None:
    data = await _login(cliente)
    response = await cliente.post(
        "/api/v1/auth/totp/verify", json={"code": "SENTINEL-" * 4},
        headers=_headers(data["csrf_token"]),
    )
    assert response.status_code == 422
    assert "SENTINEL" not in response.text


async def test_t16_f6_denial_audit_failure_fails_closed(
    cliente: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _login(cliente, _SZ_LOGIN)
    async def fail_audit(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("private-audit-error")
    monkeypatch.setattr("app.main.write_security_event", fail_audit)
    response = await cliente.get("/api/v1/inventario/secciones")
    assert response.status_code == 503
    assert "private-audit-error" not in response.text


async def test_t16_f6_mfa_denial_is_audited(
    entorno_t16: dict[str, Any], cliente: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _login(cliente)
    _sql(entorno_t16["control_native_url"],
         "UPDATE sessions SET elevated_until = now() - interval '1 second' WHERE token_hash = %s",
         (hash_opaque_token(cliente.cookies["p2_session"]),))
    monkeypatch.setattr("app.security.route_requires_mfa", lambda method, path: True)
    response = await cliente.get("/api/v1/catalogo", headers={"X-Trace-Id": "t16-mfa-denial"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "MFA_REQUIRED"
    rows = _sql(entorno_t16["control_native_url"],
                "SELECT actor, organization_id::text, target, details->>'code' FROM security_audit WHERE event = 'denial' AND correlation_id = %s",
                ("t16-mfa-denial",))
    assert rows == [(_OA_LOGIN, entorno_t16["org_a"], "/api/v1/catalogo", "MFA_REQUIRED")]


async def test_t16_f1_audit_failure_rolls_back_failure_counter(
    entorno_t16: dict[str, Any], cliente: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    login = f"mfa.failure.{uuid4().hex}"
    _insert_account(entorno_t16["control_native_url"], login=login, role="OA",
                    organization_id=entorno_t16["org_a"], password=_PASSWORD,
                    totp_secret=_OA_TOTP_SECRET)
    data = await _login(cliente, login)
    token = cliente.cookies.get("p2_session")
    assert token
    async def fail_audit(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("audit-unavailable")
    monkeypatch.setattr("app.auth.totp.write_security_event", fail_audit)
    invalid = next(code for code in ("000000", "111111", "222222", "333333")
                   if not pyotp.TOTP(_OA_TOTP_SECRET).verify(code, valid_window=1))
    with pytest.raises(RuntimeError, match="audit-unavailable"):
        await cliente.post("/api/v1/auth/totp/verify", json={"code": invalid},
                           headers=_headers(data["csrf_token"]))
    assert _sql(entorno_t16["control_native_url"],
                "SELECT totp_failures FROM sessions WHERE token_hash = %s",
                (hash_opaque_token(token),))[0][0] == 0


async def test_t16_f2_stock_transfer_consumption_and_rollback(
    entorno_t16: dict[str, Any], cliente: AsyncClient
) -> None:
    data = await _login(cliente)
    headers = _headers(data["csrf_token"])
    seed = entorno_t16["seed"]["dms_t_a_test"]
    almacen, material, equipo = seed["almacen_id"], seed["id_lista"], seed["equipo_id"]
    native = entorno_t16["tenant_a_native_url"]
    load = await cliente.post("/api/v1/ajustes/carga-inicial", headers=headers,
                             json={"almacen_id": almacen, "material_id": material, "cantidad": 10})
    assert load.status_code == 200, load.text
    draft = await cliente.post("/api/v1/movimientos", headers=headers, json={
        "tipo_movimiento": "TEAMS", "origen_almacen_id": almacen,
        "destino_equipo_id": equipo, "detalle": [{"material_id": material, "cantidad": 4}],
    })
    assert draft.status_code == 201, draft.text
    confirm = await cliente.post("/api/v1/movimientos/procesar", headers=headers,
                                 json={"movimiento_id": draft.json()["id"]})
    assert confirm.status_code == 200, confirm.text
    assert _sql(native, "SELECT stock_actual FROM inventario_almacen WHERE almacen_id = %s AND material_id = %s", (almacen, material))[0][0] == 6
    assert _sql(native, "SELECT stock_actual FROM inventario_equipos WHERE equipo_id = %s AND material_id = %s", (equipo, material))[0][0] == 4
    oversized = await cliente.post("/api/v1/movimientos", headers=headers, json={
        "tipo_movimiento": "TEAMS", "origen_almacen_id": almacen,
        "destino_equipo_id": equipo, "detalle": [{"material_id": material, "cantidad": 50}],
    })
    assert oversized.status_code == 201, oversized.text
    denied = await cliente.post("/api/v1/movimientos/procesar", headers=headers,
                                json={"movimiento_id": oversized.json()["id"]})
    assert denied.status_code in (400, 422), denied.text
    assert _sql(native, "SELECT stock_actual FROM inventario_almacen WHERE almacen_id = %s AND material_id = %s", (almacen, material))[0][0] == 6
    closed = await cliente.post(
        f"/api/v1/equipos/{equipo}/consumos", headers=headers,
        json={"items": [{"material_id": material, "cantidad_consumida": 2}],
              "clave_idempotencia": "cierre-flujo-s01"},
    )
    assert closed.status_code == 201, closed.text
    assert _sql(native, "SELECT stock_actual FROM inventario_equipos WHERE equipo_id = %s AND material_id = %s", (equipo, material))[0][0] == 2
    assert _sql(native, "SELECT count(*) FROM auditoria_eventos WHERE tipo_accion = 'SEGUIMIENTO_CERRADO' AND usuario = %s", (_OA_LOGIN,))[0][0] >= 1
