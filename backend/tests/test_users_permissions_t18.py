"""T18 — API de Usuarios y Permisos (REQ-RBAC-005/007/008/009, TENANT-005/008).

Cubre AC-RBAC-007.1, AC-RBAC-008.1, AC-RBAC-005.1, AC-TENANT-005.2,
AC-TENANT-008.1, AC-P09-D y AC-P09-E sobre el entorno aislado de T6:
organización tomada solo del principal, cuentas en el control, asignación
Unidad→cuenta por `account_id` en el tenant, MFA obligatoria en escrituras,
auditoría antes/después y ledger inmutable.

El clúster es efímero (`initdb`/`pg_ctl` en /tmp/opencode); `p2` y `p2_test`
no participan.
"""

from __future__ import annotations

import json
from typing import Any, AsyncIterator, Iterator
from uuid import uuid4

import psycopg
import pyotp
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.auth.administration import update_user
from app.auth.passwords import hash_password
from app.auth.permissions import (
    Permission,
    ceiling_for_role,
    permissions_for_role,
)
from app.auth.principal import Principal
from app.auth.totp import encrypt_totp_secret
from app.control.engine import get_control_session
from app.errors import AuthorizationError
from app.main import app
from app.provisioning.grants import apply_tenant_runtime_grants
from app.revision import EXPECTED_TENANT_REVISION
from app.tenancy.resolver import (
    TenantEngineCache,
    TenantResolver,
    get_tenant_resolver,
)
from tests.helpers.authenticated import verify_test_totp
from tests.helpers.cluster_temporal import pg_tool
from tests.helpers.entorno_aislado import crear_entorno_aislado

pytestmark = pytest.mark.critical

_DB_A = "dms_t_a_test"
_DB_B = "dms_t_b_test"
_ROLE_A = "dms_t18_a_rt"
_ROLE_B = "dms_t18_b_rt"
_SLUG_A = "tenant-a"
_SLUG_B = "tenant-b"

_PASSWORD = "T18Password-2026!"
_OA_TOTP_SECRET = "KRSXG5CTMVRXEZLU"
_PA_LOGIN = "pa.t18"
_OA_LOGIN = "oa.t18"
_OA2_LOGIN = "oa2.t18"
_SZ_LOGIN = "sz.t18"
_TC_LOGIN = "tc.t18"
_OA_B_LOGIN = "oa.b18"
_SZ_B_LOGIN = "sz.b18"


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
    password: str | None = _PASSWORD,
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
            hash_password(password) if password is not None else None,
            encrypt_totp_secret(totp_secret) if totp_secret else None,
        ),
    )
    return str(row[0][0])


def _create_unit(native_url: str, nombre: str, *, active: bool = True) -> int:
    row = _sql(
        native_url,
        "INSERT INTO equipos (nombre, is_active) VALUES (%s, %s) "
        "RETURNING equipo_id",
        (nombre, active),
    )
    return int(row[0][0])


def _write_secrets(path: Any, data: dict[str, str]) -> None:
    path.write_text(json.dumps(data), encoding="utf-8")
    path.chmod(0o600)


@pytest.fixture(scope="module")
def entorno_t18(tmp_path_factory: pytest.TempPathFactory) -> Iterator[dict[str, Any]]:
    if pg_tool("initdb") is None or pg_tool("pg_ctl") is None:
        pytest.skip("binarios de PostgreSQL no disponibles")

    with crear_entorno_aislado() as info:
        for native_key, role in (
            ("tenant_a_native_url", _ROLE_A),
            ("tenant_b_native_url", _ROLE_B),
        ):
            with psycopg.connect(info[native_key], autocommit=True) as conn:
                apply_tenant_runtime_grants(conn, role, "p2admin")

        org_a = str(uuid4())
        org_b = str(uuid4())
        with psycopg.connect(
            info["control_native_url"], autocommit=True
        ) as conn:
            for org_id, slug, database, role in (
                (org_a, _SLUG_A, _DB_A, _ROLE_A),
                (org_b, _SLUG_B, _DB_B, _ROLE_B),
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
            role="PA",
            organization_id=None,
        )
        _insert_account(
            info["control_native_url"],
            login=_OA_LOGIN,
            role="OA",
            organization_id=org_a,
            totp_secret=_OA_TOTP_SECRET,
        )
        _insert_account(
            info["control_native_url"],
            login=_OA2_LOGIN,
            role="OA",
            organization_id=org_a,
        )
        _insert_account(
            info["control_native_url"],
            login=_SZ_LOGIN,
            role="SZ",
            organization_id=org_a,
        )
        _insert_account(
            info["control_native_url"],
            login=_TC_LOGIN,
            role="TC",
            organization_id=org_a,
        )
        _insert_account(
            info["control_native_url"],
            login=_OA_B_LOGIN,
            role="OA",
            organization_id=org_b,
        )
        _insert_account(
            info["control_native_url"],
            login=_SZ_B_LOGIN,
            role="SZ",
            organization_id=org_b,
        )

        unit_a1 = _create_unit(info["tenant_a_native_url"], "Unidad T18 A1")
        unit_a2 = _create_unit(info["tenant_a_native_url"], "Unidad T18 A2")
        unit_a_inactive = _create_unit(
            info["tenant_a_native_url"],
            "Unidad T18 Inactiva",
            active=False,
        )
        unit_b1 = _create_unit(info["tenant_b_native_url"], "Unidad T18 B1")

        secrets_dir = tmp_path_factory.mktemp("t18-secrets")
        secrets_path = secrets_dir / "tenant-secrets.json"
        _write_secrets(
            secrets_path, {_SLUG_A: "secret-a", _SLUG_B: "secret-b"}
        )

        yield {
            **info,
            "org_a": org_a,
            "org_b": org_b,
            "secrets_path": secrets_path,
            "unit_a1": unit_a1,
            "unit_a2": unit_a2,
            "unit_a_inactive": unit_a_inactive,
            "unit_b1": unit_b1,
        }


@pytest.fixture
async def cliente(
    entorno_t18: dict[str, Any],
) -> AsyncIterator[AsyncClient]:
    control_engine = create_async_engine(entorno_t18["control_url"])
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
        secrets_file=entorno_t18["secrets_path"],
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


def _headers(csrf: str) -> dict[str, str]:
    return {"X-CSRF-Token": csrf, "Origin": "http://localhost:5173"}


async def _login(
    client: AsyncClient, login: str, password: str = _PASSWORD
) -> dict[str, Any]:
    response = await client.post(
        "/api/v1/auth/login",
        json={"login": login, "password": password},
    )
    assert response.status_code == 200, response.text
    return response.json()


async def _elevated_headers(
    client: AsyncClient, login: str
) -> dict[str, str]:
    data = await _login(client, login)
    code = pyotp.TOTP(_OA_TOTP_SECRET).now()
    response = await verify_test_totp(client, code, data["csrf_token"])
    assert response.status_code == 200, response.text
    return _headers(client.headers["X-CSRF-Token"])


def _new_oa(entorno: dict[str, Any], suffix: str) -> str:
    login = f"oa.{suffix}.{uuid4().hex[:8]}"
    _insert_account(
        entorno["control_native_url"],
        login=login,
        role="OA",
        organization_id=entorno["org_a"],
        totp_secret=_OA_TOTP_SECRET,
    )
    return login


def _new_account(
    entorno: dict[str, Any], *, role: str, suffix: str
) -> tuple[str, str]:
    login = f"{role.lower()}.{suffix}.{uuid4().hex[:8]}"
    account_id = _insert_account(
        entorno["control_native_url"],
        login=login,
        role=role,
        organization_id=entorno["org_a"],
    )
    return login, account_id


def _account_row(entorno: dict[str, Any], account_id: str) -> tuple[Any, ...]:
    return _sql(
        entorno["control_native_url"],
        "SELECT login, display_name, role, organization_id::text, active, "
        "password_hash, totp_secret_enc FROM accounts WHERE id = %s",
        (account_id,),
    )[0]


def _identity_events(
    entorno: dict[str, Any], target: str
) -> list[tuple[Any, ...]]:
    return _sql(
        entorno["control_native_url"],
        "SELECT actor, organization_id::text, result, details, "
        "correlation_id FROM security_audit "
        "WHERE event = 'identity' AND target = %s ORDER BY id",
        (target,),
    )


async def test_REQ_RBAC_007_1_ciclo_de_vida_auditado(
    entorno_t18: dict[str, Any], cliente: AsyncClient
) -> None:
    actor = _new_oa(entorno_t18, "lifecycle")
    headers = await _elevated_headers(cliente, actor)

    listing = await cliente.get("/api/v1/usuarios")
    assert listing.status_code == 200, listing.text
    logins = {item["login"] for item in listing.json()}
    assert actor in logins
    assert _OA2_LOGIN in logins
    assert _SZ_LOGIN in logins
    assert _TC_LOGIN in logins
    assert _PA_LOGIN not in logins
    assert _OA_B_LOGIN not in logins
    assert _SZ_B_LOGIN not in logins

    login = f"nuevo.{uuid4().hex[:8]}"
    created = await cliente.post(
        "/api/v1/usuarios",
        headers=headers,
        json={
            "login": login,
            "display_name": "Técnico Nuevo",
            "role": "TC",
            "password": "T18NewUser-Password!",
            "active": True,
            "unit_ids": [entorno_t18["unit_a1"]],
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    account_id = body["id"]
    assert body["login"] == login
    assert body["role"] == "TC"
    assert body["active"] is True
    assert [unit["equipo_id"] for unit in body["units"]] == [
        entorno_t18["unit_a1"]
    ]
    assert Permission.UNIDADES_VER in body["permissions"]
    assert "password" not in body
    assert "T18NewUser-Password!" not in created.text

    row = _account_row(entorno_t18, account_id)
    assert row[0] == login
    assert row[1] == "Técnico Nuevo"
    assert row[2] == "TC"
    assert row[3] == entorno_t18["org_a"]
    assert row[4] is True
    assert str(row[5]).startswith("$argon2id$")
    assert row[6] is None

    assignment = _sql(
        entorno_t18["tenant_a_native_url"],
        "SELECT equipo_id, usuario FROM equipos_integrantes "
        "WHERE account_id = %s",
        (account_id,),
    )
    assert assignment == [(entorno_t18["unit_a1"], login)]

    # Edición: rol, nombre y reasignación de Unidad.
    edited = await cliente.patch(
        f"/api/v1/usuarios/{account_id}",
        headers=headers,
        json={
            "display_name": "Supervisor Nuevo",
            "role": "SZ",
            "unit_ids": [entorno_t18["unit_a2"]],
        },
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["role"] == "SZ"
    assert edited.json()["display_name"] == "Supervisor Nuevo"
    assert [unit["equipo_id"] for unit in edited.json()["units"]] == [
        entorno_t18["unit_a2"]
    ]
    assert _sql(
        entorno_t18["tenant_a_native_url"],
        "SELECT count(*) FROM equipos_integrantes WHERE account_id = %s",
        (account_id,),
    )[0][0] == 1

    # Desactivación: la cuenta deja de autenticarse; reactivación posterior.
    deactivated = await cliente.patch(
        f"/api/v1/usuarios/{account_id}",
        headers=headers,
        json={"active": False},
    )
    assert deactivated.status_code == 200, deactivated.text
    assert deactivated.json()["active"] is False
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as other:
        denied = await other.post(
            "/api/v1/auth/login",
            json={"login": login, "password": "T18NewUser-Password!"},
        )
        assert denied.status_code == 401
    reactivated = await cliente.patch(
        f"/api/v1/usuarios/{account_id}",
        headers=headers,
        json={"active": True},
    )
    assert reactivated.status_code == 200, reactivated.text
    assert reactivated.json()["active"] is True

    events = _identity_events(entorno_t18, account_id)
    assert len(events) >= 3
    create_event = events[0]
    assert create_event[0] == actor
    assert create_event[1] == entorno_t18["org_a"]
    assert create_event[2] == "success"
    assert create_event[4]
    details = create_event[3]
    assert details["action"] == "create"
    assert details["before"] is None
    assert details["after"]["role"] == "TC"
    assert details["after"]["unit_ids"] == [entorno_t18["unit_a1"]]
    assert not any("password" in key.lower() for key in details)

    # El alta y la edición quedan también en el ledger inmutable del control.
    assert _sql(
        entorno_t18["control_native_url"],
        "SELECT count(*) FROM security_audit "
        "WHERE event = 'identity' AND target = %s",
        (account_id,),
    )[0][0] >= 3


async def test_REQ_RBAC_008_1_autoescalada_denegada_y_auditada(
    entorno_t18: dict[str, Any], cliente: AsyncClient
) -> None:
    actor = _new_oa(entorno_t18, "self")
    headers = await _elevated_headers(cliente, actor)
    account_id = _sql2id(entorno_t18, actor)

    for payload in (
        {"role": "SZ"},
        {"active": False},
        {"unit_ids": [entorno_t18["unit_a1"]]},
    ):
        response = await cliente.patch(
            f"/api/v1/usuarios/{account_id}",
            headers=headers,
            json=payload,
        )
        assert response.status_code == 403, response.text
        assert response.json()["error"]["code"] == "SELF_CHANGE_DENIED"

    self_permissions = await cliente.put(
        f"/api/v1/permisos/{account_id}",
        headers=headers,
        json={"permissions": [Permission.INV_GENERAL_VER]},
    )
    assert self_permissions.status_code == 403
    assert (
        self_permissions.json()["error"]["code"]
        == "SELF_CHANGE_DENIED"
    )

    denials = _sql(
        entorno_t18["control_native_url"],
        "SELECT details->>'code' FROM security_audit "
        "WHERE event = 'denial' AND actor = %s",
        (actor,),
    )
    codes = [row[0] for row in denials]
    assert codes.count("SELF_CHANGE_DENIED") >= 4


async def test_REQ_RBAC_008_permisos_techo_y_siguiente_request(
    entorno_t18: dict[str, Any], cliente: AsyncClient
) -> None:
    actor = _new_oa(entorno_t18, "perms")
    headers = await _elevated_headers(cliente, actor)
    sz_login, sz_id = _new_account(entorno_t18, role="SZ", suffix="perms")

    matrix = await cliente.get("/api/v1/permisos")
    assert matrix.status_code == 200, matrix.text
    payload = matrix.json()
    configurable_sz = set(payload["roles"]["SZ"]["configurable"])
    assert Permission.INV_GENERAL_VER in configurable_sz
    assert Permission.INV_STOCK_ADMIN not in configurable_sz
    assert set(payload["roles"]["SZ"]["initial"]) == set(
        permissions_for_role("SZ")
    )
    assert set(payload["roles"]["SZ"]["ceiling"]) == set(
        ceiling_for_role("SZ")
    )
    assert any(
        account["account_id"] == sz_id and account["grants"] == []
        for account in payload["accounts"]
    )

    granted = await cliente.put(
        f"/api/v1/permisos/{sz_id}",
        headers=headers,
        json={"permissions": [Permission.INV_GENERAL_VER]},
    )
    assert granted.status_code == 200, granted.text
    assert granted.json()["grants"] == [Permission.INV_GENERAL_VER]
    assert Permission.INV_GENERAL_VER in granted.json()["permissions"]

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as sz_client:
        await _login(sz_client, sz_login)
        allowed = await sz_client.get("/api/v1/inventario/secciones")
        assert allowed.status_code == 200, allowed.text

    outside = await cliente.put(
        f"/api/v1/permisos/{sz_id}",
        headers=headers,
        json={"permissions": [Permission.INV_STOCK_ADMIN]},
    )
    assert outside.status_code == 403
    assert (
        outside.json()["error"]["code"] == "PERMISSION_OUTSIDE_CEILING"
    )

    tc_login, tc_id = _new_account(entorno_t18, role="TC", suffix="perms")
    tc_outside = await cliente.put(
        f"/api/v1/permisos/{tc_id}",
        headers=headers,
        json={"permissions": [Permission.TRANSFERENCIAS_OPERAR]},
    )
    assert tc_outside.status_code == 403
    assert (
        tc_outside.json()["error"]["code"] == "PERMISSION_OUTSIDE_CEILING"
    )

    oa_target = _new_oa(entorno_t18, "fixed")
    fixed = await cliente.put(
        f"/api/v1/permisos/{_sql2id(entorno_t18, oa_target)}",
        headers=headers,
        json={"permissions": []},
    )
    assert fixed.status_code == 403
    assert fixed.json()["error"]["code"] == "FIXED_ROLE_PERMISSIONS"

    revoked = await cliente.put(
        f"/api/v1/permisos/{sz_id}",
        headers=headers,
        json={"permissions": []},
    )
    assert revoked.status_code == 200, revoked.text
    assert revoked.json()["grants"] == []
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as sz_client:
        await _login(sz_client, sz_login)
        denied = await sz_client.get("/api/v1/inventario/secciones")
        assert denied.status_code == 403

    events = _sql(
        entorno_t18["control_native_url"],
        "SELECT result, details->'before', details->'after', correlation_id "
        "FROM security_audit WHERE event = 'permission' AND target = %s "
        "ORDER BY id",
        (sz_id,),
    )
    assert len(events) == 2
    assert all(row[0] == "success" for row in events)
    assert events[0][1]["grants"] == []
    assert events[0][2]["grants"] == [Permission.INV_GENERAL_VER]
    assert events[1][2]["grants"] == []
    assert all(row[3] for row in events)


def _sql2id(entorno: dict[str, Any], login: str) -> str:
    return str(
        _sql(
            entorno["control_native_url"],
            "SELECT id::text FROM accounts WHERE lower(login) = lower(%s)",
            (login,),
        )[0][0]
    )


async def test_REQ_TENANT_005_2_login_global_unico(
    entorno_t18: dict[str, Any], cliente: AsyncClient
) -> None:
    actor = _new_oa(entorno_t18, "unique")
    headers = await _elevated_headers(cliente, actor)
    before = int(
        _sql(
            entorno_t18["control_native_url"],
            "SELECT count(*) FROM accounts",
        )[0][0]
    )

    duplicate_same_org = await cliente.post(
        "/api/v1/usuarios",
        headers=headers,
        json={
            "login": _OA_LOGIN.upper(),
            "display_name": "Duplicado",
            "role": "SZ",
            "password": "T18Duplicate-Password!",
        },
    )
    assert duplicate_same_org.status_code == 409
    assert (
        duplicate_same_org.json()["error"]["code"]
        == "LOGIN_ALREADY_EXISTS"
    )

    duplicate_other_org = await cliente.post(
        "/api/v1/usuarios",
        headers=headers,
        json={
            "login": _SZ_B_LOGIN,
            "display_name": "Duplicado B",
            "role": "SZ",
            "password": "T18Duplicate-Password!",
        },
    )
    assert duplicate_other_org.status_code == 409
    assert int(
        _sql(
            entorno_t18["control_native_url"],
            "SELECT count(*) FROM accounts",
        )[0][0]
    ) == before

    denied = _sql(
        entorno_t18["control_native_url"],
        "SELECT count(*) FROM security_audit WHERE event = 'identity' "
        "AND result = 'denied' AND actor = %s "
        "AND details->>'reason' = 'login_taken'",
        (actor,),
    )[0][0]
    assert int(denied) == 2


async def test_REQ_TENANT_008_1_segunda_membresia_y_cross_tenant(
    entorno_t18: dict[str, Any], cliente: AsyncClient
) -> None:
    actor = _new_oa(entorno_t18, "tenant")
    headers = await _elevated_headers(cliente, actor)
    before_b = _sql(
        entorno_t18["control_native_url"],
        "SELECT login, role, organization_id::text, active FROM accounts "
        "WHERE lower(login) = lower(%s)",
        (_SZ_B_LOGIN,),
    )[0]

    cross = await cliente.patch(
        f"/api/v1/usuarios/{_sql2id(entorno_t18, _SZ_B_LOGIN)}",
        headers=headers,
        json={"display_name": "Intento Cross Tenant"},
    )
    assert cross.status_code == 403
    assert cross.json()["error"]["code"] == "ACCOUNT_NOT_FOUND"

    after_b = _sql(
        entorno_t18["control_native_url"],
        "SELECT login, role, organization_id::text, active, display_name "
        "FROM accounts WHERE lower(login) = lower(%s)",
        (_SZ_B_LOGIN,),
    )[0]
    assert after_b[:4] == before_b
    assert after_b[4] == f"Display {_SZ_B_LOGIN}"

    # La membresía no es un campo aceptado: no existe forma de añadir una
    # segunda organización por payload.
    injected = await cliente.post(
        "/api/v1/usuarios",
        headers=headers,
        json={
            "login": f"injected.{uuid4().hex[:8]}",
            "display_name": "Injected",
            "role": "SZ",
            "password": "T18Injected-Password!",
            "organization_id": entorno_t18["org_b"],
        },
    )
    assert injected.status_code == 422

    injected_patch = await cliente.patch(
        f"/api/v1/usuarios/{_sql2id(entorno_t18, _SZ_LOGIN)}",
        headers=headers,
        json={"organization_id": entorno_t18["org_b"]},
    )
    assert injected_patch.status_code == 422

    denial = _sql(
        entorno_t18["control_native_url"],
        "SELECT count(*) FROM security_audit WHERE event = 'denial' "
        "AND actor = %s AND details->>'code' = 'ACCOUNT_NOT_FOUND'",
        (actor,),
    )[0][0]
    assert int(denial) >= 1


async def test_REQ_RBAC_005_1_identidad_de_plataforma_protegida(
    entorno_t18: dict[str, Any], cliente: AsyncClient
) -> None:
    actor = _new_oa(entorno_t18, "platform")
    headers = await _elevated_headers(cliente, actor)
    before = _sql(
        entorno_t18["control_native_url"],
        "SELECT count(*) FROM accounts WHERE role = 'PA'",
    )[0][0]

    created = await cliente.post(
        "/api/v1/usuarios",
        headers=headers,
        json={
            "login": f"pa.injected.{uuid4().hex[:8]}",
            "display_name": "PA Injected",
            "role": "PA",
            "password": "T18Injected-Password!",
        },
    )
    assert created.status_code == 403
    assert (
        created.json()["error"]["code"] == "PLATFORM_IDENTITY_PROTECTED"
    )

    pa_id = _sql2id(entorno_t18, _PA_LOGIN)
    edited = await cliente.patch(
        f"/api/v1/usuarios/{pa_id}",
        headers=headers,
        json={"display_name": "PA Editado"},
    )
    assert edited.status_code == 403
    assert (
        edited.json()["error"]["code"] == "PLATFORM_IDENTITY_PROTECTED"
    )

    assert int(
        _sql(
            entorno_t18["control_native_url"],
            "SELECT count(*) FROM accounts WHERE role = 'PA'",
        )[0][0]
    ) == int(before)
    assert _account_row(entorno_t18, pa_id)[1] == f"Display {_PA_LOGIN}"
    denials = _sql(
        entorno_t18["control_native_url"],
        "SELECT count(*) FROM security_audit WHERE event = 'denial' "
        "AND actor = %s AND details->>'code' = 'PLATFORM_IDENTITY_PROTECTED'",
        (actor,),
    )[0][0]
    assert int(denials) >= 2


async def test_mfa_requerido_en_escrituras_y_lecturas_permitidas(
    entorno_t18: dict[str, Any], cliente: AsyncClient
) -> None:
    actor = _new_oa(entorno_t18, "mfa")
    headers = await _elevated_headers(cliente, actor)
    _sql(
        entorno_t18["control_native_url"],
        "UPDATE sessions SET elevated_until = now() - interval '1 second' "
        "WHERE account_id = (SELECT id FROM accounts WHERE login = %s)",
        (actor,),
    )

    assert (await cliente.get("/api/v1/usuarios")).status_code == 200
    assert (await cliente.get("/api/v1/permisos")).status_code == 200

    created = await cliente.post(
        "/api/v1/usuarios",
        headers=headers,
        json={
            "login": f"mfa.blocked.{uuid4().hex[:8]}",
            "display_name": "Bloqueado",
            "role": "SZ",
            "password": "T18Blocked-Password!",
        },
    )
    assert created.status_code == 403
    assert created.json()["error"]["code"] == "MFA_REQUIRED"

    patched = await cliente.patch(
        f"/api/v1/usuarios/{_sql2id(entorno_t18, _SZ_LOGIN)}",
        headers=headers,
        json={"display_name": "Bloqueado"},
    )
    assert patched.status_code == 403
    assert patched.json()["error"]["code"] == "MFA_REQUIRED"

    perms = await cliente.put(
        f"/api/v1/permisos/{_sql2id(entorno_t18, _SZ_LOGIN)}",
        headers=headers,
        json={"permissions": []},
    )
    assert perms.status_code == 403
    assert perms.json()["error"]["code"] == "MFA_REQUIRED"

    denials = _sql(
        entorno_t18["control_native_url"],
        "SELECT count(*) FROM security_audit WHERE event = 'denial' "
        "AND actor = %s AND details->>'code' = 'MFA_REQUIRED'",
        (actor,),
    )[0][0]
    assert int(denials) >= 3


async def test_unidades_invalidas_no_crean_cuenta(
    entorno_t18: dict[str, Any], cliente: AsyncClient
) -> None:
    actor = _new_oa(entorno_t18, "units")
    headers = await _elevated_headers(cliente, actor)
    before = int(
        _sql(
            entorno_t18["control_native_url"],
            "SELECT count(*) FROM accounts",
        )[0][0]
    )

    missing = await cliente.post(
        "/api/v1/usuarios",
        headers=headers,
        json={
            "login": f"unit.missing.{uuid4().hex[:8]}",
            "display_name": "Unidad Inexistente",
            "role": "SZ",
            "password": "T18Unit-Password!",
            "unit_ids": [999999],
        },
    )
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "UNIT_NOT_FOUND"

    inactive = await cliente.post(
        "/api/v1/usuarios",
        headers=headers,
        json={
            "login": f"unit.inactive.{uuid4().hex[:8]}",
            "display_name": "Unidad Inactiva",
            "role": "SZ",
            "password": "T18Unit-Password!",
            "unit_ids": [entorno_t18["unit_a_inactive"]],
        },
    )
    assert inactive.status_code == 404
    assert inactive.json()["error"]["code"] == "UNIT_NOT_FOUND"

    assert int(
        _sql(
            entorno_t18["control_native_url"],
            "SELECT count(*) FROM accounts",
        )[0][0]
    ) == before


async def test_AC_P09_E_ledger_de_permisos_inmutable(
    entorno_t18: dict[str, Any], cliente: AsyncClient
) -> None:
    actor = _new_oa(entorno_t18, "ledger")
    headers = await _elevated_headers(cliente, actor)
    _, sz_id = _new_account(entorno_t18, role="SZ", suffix="ledger")
    response = await cliente.put(
        f"/api/v1/permisos/{sz_id}",
        headers=headers,
        json={"permissions": [Permission.INV_GENERAL_VER]},
    )
    assert response.status_code == 200, response.text

    row_id = int(
        _sql(
            entorno_t18["control_native_url"],
            "SELECT id FROM security_audit WHERE event = 'permission' "
            "AND target = %s ORDER BY id DESC LIMIT 1",
            (sz_id,),
        )[0][0]
    )
    with pytest.raises(psycopg.Error):
        _sql(
            entorno_t18["control_native_url"],
            "UPDATE security_audit SET result = 'tampered' WHERE id = %s",
            (row_id,),
        )
    with pytest.raises(psycopg.Error):
        _sql(
            entorno_t18["control_native_url"],
            "DELETE FROM security_audit WHERE id = %s",
            (row_id,),
        )
    assert _sql(
        entorno_t18["control_native_url"],
        "SELECT result FROM security_audit WHERE id = %s",
        (row_id,),
    ) == [("success",)]


async def test_ultimo_oa_protegido_a_nivel_servicio(
    entorno_t18: dict[str, Any],
) -> None:
    org_c = str(uuid4())
    _sql(
        entorno_t18["control_native_url"],
        "INSERT INTO organizations "
        "(id, slug, display_name, db_name, db_host, db_port, runtime_role, "
        "state) VALUES (%s, %s, %s, %s, %s, 5432, %s, 'ACTIVE')",
        (
            org_c,
            f"tenant-c-{uuid4().hex[:8]}",
            "Tenant C",
            "unused",
            entorno_t18["sock"],
            "unused_rt",
        ),
    )
    ghost_login = f"ghost.{uuid4().hex[:8]}"
    ghost_id = _insert_account(
        entorno_t18["control_native_url"],
        login=ghost_login,
        role="OA",
        organization_id=org_c,
        active=False,
    )
    target_login = f"lastoa.{uuid4().hex[:8]}"
    target_id = _insert_account(
        entorno_t18["control_native_url"],
        login=target_login,
        role="OA",
        organization_id=org_c,
        active=True,
    )
    principal = Principal(
        account_id=ghost_id,
        login=ghost_login,
        display_name="Ghost",
        role="OA",
        organization_id=org_c,
        organization=None,
        permissions=frozenset(),
        persistent=False,
        elevated_until=None,
        session_token="not-a-real-session",
        mfa_enrolled=False,
    )

    control_engine = create_async_engine(entorno_t18["control_url"])
    tenant_engine = create_async_engine(entorno_t18["tenant_a_url"])
    control_sm = async_sessionmaker(
        control_engine, class_=AsyncSession, expire_on_commit=False
    )
    tenant_sm = async_sessionmaker(
        tenant_engine, class_=AsyncSession, expire_on_commit=False
    )
    try:
        async with control_sm() as control, tenant_sm() as tenant:
            try:
                async with control.begin():
                    await update_user(
                        control,
                        tenant,
                        principal,
                        target_id,
                        {"active": False},
                    )
            except AuthorizationError as exc:
                assert exc.code == "LAST_OA_PROTECTED"
            else:
                pytest.fail("el último OA activo no quedó protegido")
        assert _account_row(entorno_t18, target_id)[4] is True
    finally:
        await control_engine.dispose()
        await tenant_engine.dispose()


async def test_password_invalida_no_se_refleja(
    entorno_t18: dict[str, Any], cliente: AsyncClient
) -> None:
    actor = _new_oa(entorno_t18, "redact")
    headers = await _elevated_headers(cliente, actor)
    sentinel = "SENT18"
    response = await cliente.post(
        "/api/v1/usuarios",
        headers=headers,
        json={
            "login": f"redact.{uuid4().hex[:8]}",
            "display_name": "Redact",
            "role": "SZ",
            "password": sentinel,
        },
    )
    assert response.status_code == 422
    assert sentinel not in response.text
