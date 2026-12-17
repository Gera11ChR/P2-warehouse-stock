"""T19 — API de plataforma, auditoría y runner de solicitudes.

Cubre AC-PROV-001.1, AC-PROV-010.1, AC-RBAC-009.2/.3, AC-RBAC-012.1 y
AC-P09-C sobre el entorno PostgreSQL aislado de T6: solo el Administrador
de Plataforma solicita aprovisionamientos con MFA, el runner ejecuta la
solicitud con el servicio compartido del CLI, la auditoría de organización
se filtra por el principal, la auditoría central exige elevación y una
sesión PA no obtiene acceso operativo ni abre conexiones de tenant.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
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

from app.auth.passwords import hash_password
from app.auth.totp import TOTP_STEP_SECONDS, encrypt_totp_secret
from app.control.engine import get_control_session
from app.main import app
from app.provisioning import runner as runner_module
from app.provisioning.runner import run_pending_requests
from app.provisioning.service import (
    ProvisioningError,
    TenantProvisioningRequest,
    provision_tenant,
)
from app.revision import EXPECTED_TENANT_REVISION
from app.tenancy.resolver import get_tenant_resolver
from tests.helpers.authenticated import verify_test_totp
from tests.helpers.cluster_temporal import pg_tool
from tests.helpers.entorno_aislado import crear_entorno_aislado

pytestmark = pytest.mark.critical

_PASSWORD = "T19Password-2026!"
_PA_TOTP_SECRET = "JBSWY3DPEHPK3PXP"
_PA_LOGIN = "pa.t19"
_OA_LOGIN = "oa.t19"
_SZ_LOGIN = "sz.t19"
_OA_B_LOGIN = "oa.b19"
_SLUG_A = "tenant-a"
_SLUG_B = "tenant-b"
_CONTROL_RUNTIME_ROLE = "dms_control_rt"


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
    totp_secret: str | None = None,
) -> str:
    row = _sql(
        control_native,
        "INSERT INTO accounts "
        "(login, display_name, role, organization_id, active, "
        "password_hash, totp_secret_enc, totp_last_step) "
        "VALUES (%s, %s, %s, %s, true, %s, %s, NULL) "
        "RETURNING id::text",
        (
            login,
            f"Display {login}",
            role,
            organization_id,
            hash_password(_PASSWORD),
            encrypt_totp_secret(totp_secret) if totp_secret else None,
        ),
    )
    return str(row[0][0])


def _insert_event(
    control_native: str,
    *,
    organization_id: str | None,
    actor: str,
    event: str,
    target: str,
) -> None:
    _sql(
        control_native,
        "INSERT INTO security_audit "
        "(organization_id, actor, event, result, target, details, "
        "correlation_id) VALUES (%s, %s, %s, 'success', %s, "
        "CAST(%s AS jsonb), %s)",
        (
            organization_id,
            actor,
            event,
            target,
            json.dumps({"marker": target}),
            f"corr-{target}",
        ),
    )


class _SpyResolver:
    """Resolver centinela: el acceso PA nunca debe abrir una conexión."""

    def __init__(self) -> None:
        self.calls = 0

    async def tenant_session(self, principal: Any) -> AsyncIterator[Any]:
        self.calls += 1
        raise AssertionError("se intentó abrir una conexión operativa")
        yield  # pragma: no cover


@pytest.fixture(scope="module")
def entorno_t19(
    tmp_path_factory: pytest.TempPathFactory,
) -> Iterator[dict[str, Any]]:
    if pg_tool("initdb") is None or pg_tool("pg_ctl") is None:
        pytest.skip("binarios de PostgreSQL no disponibles")

    with crear_entorno_aislado() as info:
        _sql(
            info["admin_url"],
            "CREATE ROLE dms_control_rt LOGIN NOSUPERUSER NOCREATEDB "
            "NOCREATEROLE NOREPLICATION NOBYPASSRLS",
        )
        org_a = str(uuid4())
        org_b = str(uuid4())
        with psycopg.connect(
            info["control_native_url"], autocommit=True
        ) as conn:
            for org_id, slug in ((org_a, _SLUG_A), (org_b, _SLUG_B)):
                conn.execute(
                    "INSERT INTO organizations "
                    "(id, slug, display_name, db_name, db_host, db_port, "
                    "runtime_role, state) "
                    "VALUES (%s, %s, %s, %s, %s, 5432, %s, 'ACTIVE')",
                    (
                        org_id,
                        slug,
                        f"Tenant {slug}",
                        f"dms_{slug.replace('-', '_')}",
                        info["sock"],
                        f"dms_{slug.replace('-', '_')}_rt",
                    ),
                )

        _insert_account(
            info["control_native_url"],
            login=_PA_LOGIN,
            role="PA",
            organization_id=None,
            totp_secret=_PA_TOTP_SECRET,
        )
        _insert_account(
            info["control_native_url"],
            login=_OA_LOGIN,
            role="OA",
            organization_id=org_a,
            totp_secret=_PA_TOTP_SECRET,
        )
        _insert_account(
            info["control_native_url"],
            login=_SZ_LOGIN,
            role="SZ",
            organization_id=org_a,
        )
        _insert_account(
            info["control_native_url"],
            login=_OA_B_LOGIN,
            role="OA",
            organization_id=org_b,
            totp_secret=_PA_TOTP_SECRET,
        )

        secrets_dir = tmp_path_factory.mktemp("t19-secrets")
        secrets_path = secrets_dir / "tenant-secrets.json"
        secrets_path.write_text(
            json.dumps(
                {
                    _SLUG_A: "secret-a",
                    _SLUG_B: "secret-b",
                    "t19panel": "secret-panel",
                    "t19cli": "secret-cli",
                }
            ),
            encoding="utf-8",
        )
        secrets_path.chmod(0o600)

        yield {
            **info,
            "org_a": org_a,
            "org_b": org_b,
            "secrets_path": secrets_path,
        }


@pytest.fixture(autouse=True)
def _reset_totp_replay(entorno_t19: dict[str, Any]) -> Iterator[None]:
    _sql(
        entorno_t19["control_native_url"],
        "UPDATE accounts SET totp_last_step = NULL "
        "WHERE login IN (%s, %s, %s)",
        (_PA_LOGIN, _OA_LOGIN, _OA_B_LOGIN),
    )
    yield


@pytest.fixture
async def cliente(
    entorno_t19: dict[str, Any],
) -> AsyncIterator[dict[str, Any]]:
    control_engine = create_async_engine(entorno_t19["control_url"])
    control_sm = async_sessionmaker(
        control_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    spy = _SpyResolver()

    async def _control_override() -> AsyncIterator[AsyncSession]:
        async with control_sm() as session:
            yield session

    previous = dict(app.dependency_overrides)
    app.dependency_overrides[get_control_session] = _control_override
    app.dependency_overrides[get_tenant_resolver] = lambda: spy
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            yield {"client": client, "resolver": spy}
    finally:
        app.dependency_overrides = previous
        await control_engine.dispose()


def _headers(csrf: str) -> dict[str, str]:
    return {"X-CSRF-Token": csrf, "Origin": "http://localhost:5173"}


async def _login(
    client: AsyncClient, login: str
) -> dict[str, Any]:
    response = await client.post(
        "/api/v1/auth/login",
        json={"login": login, "password": _PASSWORD},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    if data["role"] in {"PA", "OA"}:
        verified = await verify_test_totp(
            client, pyotp.TOTP(_PA_TOTP_SECRET).now(), data["csrf_token"]
        )
        assert verified.status_code == 200, verified.text
        data["csrf_token"] = client.headers["X-CSRF-Token"]
    return data


def _expire_elevation(entorno: dict[str, Any], login: str) -> None:
    _sql(
        entorno["control_native_url"],
        "UPDATE sessions SET elevated_until = now() - interval '1 second' "
        "WHERE account_id = (SELECT id FROM accounts WHERE login = %s)",
        (login,),
    )


def _account_id(entorno: dict[str, Any], login: str) -> str:
    return str(
        _sql(
            entorno["control_native_url"],
            "SELECT id::text FROM accounts WHERE lower(login) = lower(%s)",
            (login,),
        )[0][0]
    )


def _new_payload(slug: str) -> dict[str, str]:
    return {
        "slug": slug,
        "display_name": f"Tenant {slug}",
        "first_oa_login": f"oa.{slug}",
        "first_oa_name": f"OA {slug}",
    }


async def test_REQ_PROV_001_1_oa_no_puede_solicitar_aprovisionamiento(
    entorno_t19: dict[str, Any], cliente: dict[str, Any]
) -> None:
    client = cliente["client"]
    data = await _login(client, _OA_LOGIN)
    response = await client.post(
        "/api/v1/plataforma/organizaciones",
        headers=_headers(data["csrf_token"]),
        json=_new_payload("t19denied"),
    )
    assert response.status_code == 403, response.text
    assert response.json()["error"]["code"] == "PERMISSION_DENIED"

    assert _sql(
        entorno_t19["control_native_url"],
        "SELECT count(*) FROM organizations WHERE slug = 't19denied'",
    ) == [(0,)]
    assert _sql(
        entorno_t19["control_native_url"],
        "SELECT count(*) FROM provisioning_requests "
        "WHERE slug = 't19denied'",
    ) == [(0,)]
    denials = _sql(
        entorno_t19["control_native_url"],
        "SELECT count(*) FROM security_audit WHERE event = 'denial' "
        "AND actor = %s AND details->>'code' = 'PERMISSION_DENIED'",
        (_OA_LOGIN,),
    )[0][0]
    assert int(denials) >= 1


async def test_REQ_PROV_001_solicitud_pa_exige_mfa(
    entorno_t19: dict[str, Any], cliente: dict[str, Any]
) -> None:
    client = cliente["client"]
    data = await _login(client, _PA_LOGIN)
    _expire_elevation(entorno_t19, _PA_LOGIN)
    response = await client.post(
        "/api/v1/plataforma/organizaciones",
        headers=_headers(data["csrf_token"]),
        json=_new_payload("t19mfa"),
    )
    assert response.status_code == 403, response.text
    assert response.json()["error"]["code"] == "MFA_REQUIRED"
    assert _sql(
        entorno_t19["control_native_url"],
        "SELECT count(*) FROM provisioning_requests WHERE slug = 't19mfa'",
    ) == [(0,)]


async def test_AC_PROV_010_1_panel_y_cli_usan_el_mismo_servicio(
    entorno_t19: dict[str, Any], cliente: dict[str, Any]
) -> None:
    client = cliente["client"]
    headers = _headers((await _login(client, _PA_LOGIN))["csrf_token"])
    panel_payload = _new_payload("t19panel")

    invalid_payload = _new_payload("T19 Invalido")
    invalid = await client.post(
        "/api/v1/plataforma/organizaciones",
        headers=headers,
        json=invalid_payload,
    )
    assert invalid.status_code == 422, invalid.text
    assert (
        invalid.json()["error"]["code"]
        == "INVALID_PROVISIONING_REQUEST"
    )
    assert _sql(
        entorno_t19["control_native_url"],
        "SELECT count(*) FROM provisioning_requests "
        "WHERE slug = 'T19 Invalido'",
    ) == [(0,)]

    requested = await client.post(
        "/api/v1/plataforma/organizaciones",
        headers=headers,
        json=panel_payload,
    )
    assert requested.status_code == 202, requested.text
    body = requested.json()
    assert body["slug"] == "t19panel"
    assert body["status"] == "PENDING"
    assert body["result"] is None
    request_id = body["id"]

    listing = await client.get("/api/v1/plataforma/organizaciones")
    assert listing.status_code == 200, listing.text
    listed = listing.json()
    assert any(
        item["id"] == request_id and item["status"] == "PENDING"
        for item in listed["requests"]
    )

    report = run_pending_requests(
        admin_url=entorno_t19["admin_url"],
        control_url=entorno_t19["control_url"],
        control_runtime_role=_CONTROL_RUNTIME_ROLE,
        operator="qa-t19",
        limit=10,
    )
    panel_outcome = [
        outcome for outcome in report.outcomes
        if outcome.slug == "t19panel"
    ]
    assert len(panel_outcome) == 1
    assert panel_outcome[0].status == "COMPLETED"
    assert panel_outcome[0].organization_id is not None

    stored = _sql(
        entorno_t19["control_native_url"],
        "SELECT status, result FROM provisioning_requests WHERE id = %s",
        (request_id,),
    )[0]
    assert stored[0] == "COMPLETED"
    panel_result = json.loads(stored[1])
    assert panel_result["state"] == "PENDING_ADMIN_ACTIVATION"
    assert panel_result["revision"] == EXPECTED_TENANT_REVISION
    assert "password" not in stored[1].lower()
    assert "totp" not in stored[1].lower()

    detail = await client.get(
        f"/api/v1/plataforma/organizaciones/"
        f"{panel_outcome[0].organization_id}"
    )
    assert detail.status_code == 200, detail.text
    detail_body = detail.json()
    assert detail_body["state"] == "PENDING_ADMIN_ACTIVATION"
    assert any(
        item["id"] == request_id and item["status"] == "COMPLETED"
        for item in detail_body["requests"]
    )

    cli_request = TenantProvisioningRequest(
        slug="t19cli",
        display_name="Tenant t19cli",
        first_oa_login="oa.t19cli",
        first_oa_name="OA t19cli",
        requested_by="qa-cli",
    )
    cli_result = provision_tenant(
        cli_request,
        admin_url=entorno_t19["admin_url"],
        control_url=entorno_t19["control_url"],
        control_runtime_role=_CONTROL_RUNTIME_ROLE,
    )
    assert cli_result.state == panel_result["state"]
    assert cli_result.revision == panel_result["revision"]
    assert runner_module.provision_tenant is provision_tenant

    panel_steps = _sql(
        entorno_t19["control_native_url"],
        "SELECT details->>'step', result FROM security_audit "
        "WHERE organization_id = %s AND event = 'provisioning' "
        "AND details ? 'step' ORDER BY id",
        (panel_outcome[0].organization_id,),
    )
    cli_steps = _sql(
        entorno_t19["control_native_url"],
        "SELECT details->>'step', result FROM security_audit "
        "WHERE organization_id = %s AND event = 'provisioning' "
        "AND details ? 'step' ORDER BY id",
        (cli_result.organization_id,),
    )
    assert panel_steps == cli_steps
    assert {step for step, _result in panel_steps} == {
        "registry",
        "roles",
        "database",
        "migrations",
        "grants",
        "verification",
        "first_oa",
        "activation",
    }

    second = run_pending_requests(
        admin_url=entorno_t19["admin_url"],
        control_url=entorno_t19["control_url"],
        control_runtime_role=_CONTROL_RUNTIME_ROLE,
        operator="qa-t19",
        limit=10,
    )
    assert all(outcome.slug != "t19panel" for outcome in second.outcomes)
    assert _sql(
        entorno_t19["control_native_url"],
        "SELECT count(*) FROM organizations WHERE slug = 't19panel'",
    ) == [(1,)]


async def test_REQ_RBAC_009_2_auditoria_de_organizacion_filtrada(
    entorno_t19: dict[str, Any], cliente: dict[str, Any]
) -> None:
    _insert_event(
        entorno_t19["control_native_url"],
        organization_id=entorno_t19["org_a"],
        actor="qa-a",
        event="identity",
        target="marca-a",
    )
    _insert_event(
        entorno_t19["control_native_url"],
        organization_id=entorno_t19["org_b"],
        actor="qa-b",
        event="identity",
        target="marca-b",
    )
    _insert_event(
        entorno_t19["control_native_url"],
        organization_id=None,
        actor="qa-pa",
        event="mfa",
        target="marca-central",
    )

    client = cliente["client"]
    await _login(client, _OA_LOGIN)
    response = await client.get("/api/v1/organizacion/auditoria")
    assert response.status_code == 200, response.text
    events = response.json()
    targets = {event["target"] for event in events}
    assert "marca-a" in targets
    assert "marca-b" not in targets
    assert "marca-central" not in targets
    assert {
        event["organization_id"] for event in events
    } == {entorno_t19["org_a"]}

    cross = await client.get(
        "/api/v1/organizacion/auditoria",
        params={"organization_id": entorno_t19["org_b"]},
    )
    assert cross.status_code == 403
    assert cross.json()["error"]["code"] == "CROSS_TENANT_AUDIT_DENIED"


async def test_REQ_RBAC_009_3_auditoria_central_exige_mfa_y_no_es_operativa(
    entorno_t19: dict[str, Any], cliente: dict[str, Any]
) -> None:
    secreto_operativo = "SECRETO_OPERATIVO_T19"
    _sql(
        entorno_t19["tenant_a_native_url"],
        "INSERT INTO secciones (nombre, tipo) VALUES (%s, 'GENERAL')",
        (secreto_operativo,),
    )
    _insert_event(
        entorno_t19["control_native_url"],
        organization_id=entorno_t19["org_a"],
        actor="qa-central-a",
        event="identity",
        target="central-a",
    )
    _insert_event(
        entorno_t19["control_native_url"],
        organization_id=entorno_t19["org_b"],
        actor="qa-central-b",
        event="identity",
        target="central-b",
    )
    _insert_event(
        entorno_t19["control_native_url"],
        organization_id=None,
        actor="qa-central-pa",
        event="mfa",
        target="central-pa",
    )

    client = cliente["client"]
    data = await _login(client, _PA_LOGIN)
    _expire_elevation(entorno_t19, _PA_LOGIN)
    without_mfa = await client.get("/api/v1/plataforma/auditoria")
    assert without_mfa.status_code == 403
    assert without_mfa.json()["error"]["code"] == "MFA_REQUIRED"

    next_step = datetime.now(timezone.utc) + timedelta(seconds=TOTP_STEP_SECONDS)
    code = pyotp.TOTP(_PA_TOTP_SECRET).at(next_step)
    elevated = await verify_test_totp(client, code, data["csrf_token"])
    assert elevated.status_code == 200, elevated.text

    response = await client.get("/api/v1/plataforma/auditoria")
    assert response.status_code == 200, response.text
    targets = {event["target"] for event in response.json()}
    assert {"central-a", "central-b", "central-pa"} <= targets
    assert secreto_operativo not in response.text
    assert cliente["resolver"].calls == 0

    oa_client = AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    )
    async with oa_client:
        await _login(oa_client, _OA_LOGIN)
        denied = await oa_client.get("/api/v1/plataforma/auditoria")
        assert denied.status_code == 403
        assert denied.json()["error"]["code"] == "PERMISSION_DENIED"


async def test_AC_RBAC_012_1_y_P09_C_pa_sin_acceso_operativo(
    entorno_t19: dict[str, Any], cliente: dict[str, Any]
) -> None:
    client = cliente["client"]
    await _login(client, _PA_LOGIN)

    organizations = await client.get("/api/v1/plataforma/organizaciones")
    assert organizations.status_code == 200, organizations.text
    slugs = {item["slug"] for item in organizations.json()["organizations"]}
    assert {_SLUG_A, _SLUG_B} <= slugs

    detail = await client.get(
        f"/api/v1/plataforma/organizaciones/{entorno_t19['org_a']}"
    )
    assert detail.status_code == 200, detail.text
    assert detail.json()["state"] == "ACTIVE"

    _sql(
        entorno_t19["control_native_url"],
        "UPDATE organizations SET state = 'SUSPENDED' WHERE id = %s",
        (entorno_t19["org_b"],),
    )
    suspended = await client.get(
        f"/api/v1/plataforma/organizaciones/{entorno_t19['org_b']}"
    )
    assert suspended.status_code == 200, suspended.text
    assert suspended.json()["state"] == "SUSPENDED"

    for path in (
        "/api/v1/inventario/secciones",
        "/api/v1/inventario/resumen-general",
        "/api/v1/equipos",
        "/api/v1/movimientos",
        "/api/v1/fibra",
        "/api/v1/reportes/inventario",
        "/api/v1/auditoria",
    ):
        response = await client.get(path)
        assert response.status_code == 403, (path, response.text)
        assert response.json()["error"]["code"] == "PERMISSION_DENIED"

    injected_login = f"pa.operativo.{uuid4().hex[:8]}"
    created = await client.post(
        "/api/v1/usuarios",
        headers=_headers(client.headers["X-CSRF-Token"]),
        json={
            "login": injected_login,
            "display_name": "PA Operativo",
            "role": "OA",
            "password": "T19Injected-Password!",
        },
    )
    assert created.status_code == 403
    assert _sql(
        entorno_t19["control_native_url"],
        "SELECT count(*) FROM accounts WHERE lower(login) = lower(%s)",
        (injected_login,),
    ) == [(0,)]
    assert cliente["resolver"].calls == 0


async def test_runner_marca_fallos_sin_filtrar_secretos(
    entorno_t19: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    marker = f"t19fail{uuid4().hex[:8]}"
    row = _sql(
        entorno_t19["control_native_url"],
        "INSERT INTO provisioning_requests "
        "(slug, display_name, first_oa_login, first_oa_name, requested_by, "
        "status, created_at) "
        "VALUES (%s, %s, %s, %s, 'qa-t19', 'PENDING', now() - interval '1 day') "
        "RETURNING id::text",
        (
            marker,
            f"Tenant {marker}",
            f"oa.{marker}",
            f"OA {marker}",
        ),
    )
    request_id = str(row[0][0])

    def _fallo(*args: Any, **kwargs: Any) -> Any:
        raise ProvisioningError(
            "database",
            "postgresql://usuario:supersecreto@host/db no disponible",
        )

    monkeypatch.setattr(runner_module, "provision_tenant", _fallo)
    report = run_pending_requests(
        admin_url=entorno_t19["admin_url"],
        control_url=entorno_t19["control_url"],
        control_runtime_role=_CONTROL_RUNTIME_ROLE,
        operator="qa-t19",
        limit=1,
    )
    assert len(report.outcomes) == 1
    outcome = report.outcomes[0]
    assert outcome.request_id == request_id
    assert outcome.status == "FAILED"
    assert report.has_failures is True

    stored = _sql(
        entorno_t19["control_native_url"],
        "SELECT status, result FROM provisioning_requests WHERE id = %s",
        (request_id,),
    )[0]
    assert stored[0] == "FAILED"
    result_text = str(stored[1])
    assert "supersecreto" not in result_text
    assert "usuario:" not in result_text
    assert "postgresql://[REDACTED]" in result_text
    assert '"step": "database"' in result_text

    events = _sql(
        entorno_t19["control_native_url"],
        "SELECT details->>'action', result FROM security_audit "
        "WHERE target = %s AND event = 'provisioning' ORDER BY id",
        (marker,),
    )
    assert ("runner", "failed") in events
