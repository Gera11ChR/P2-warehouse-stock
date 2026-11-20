"""REQ-RBAC-011 / T20 E01: bounded compatibility, no global error rewrite."""

from decimal import Decimal

import pytest
from sqlalchemy import text
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest.mark.parametrize(("method", "path", "code", "login"), [
    ("POST", "/api/v1/catalogo", "AUTHORIZATION_FAILED", "qa"),
    ("GET", "/api/v1/inventario/resumen-general", "AUTHORIZATION_FAILED", "qa"),
    ("GET", "/api/v1/usuarios", "PERMISSION_DENIED", "qa"),
    ("GET", "/api/v1/plataforma/organizaciones", "PERMISSION_DENIED", "qa"),
    ("POST", "/api/v1/catalogo", "PERMISSION_DENIED", "pa-qa"),
    ("GET", "/api/v1/inventario/resumen-general", "PERMISSION_DENIED", "pa-qa"),
])
async def test_REQ_RBAC_011_bounded_permission_error_contract(
    client_factory, auth_context, tenant_access_spy, method, path, code, login,
):
    client = client_factory(login)
    response = await client.request(method, path, json={} if method == "POST" else None)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == code
    assert response.json()["error"]["actor"] == login
    assert tenant_access_spy.checkouts == 0
    assert auth_context.execute(
        "SELECT details->>'code' FROM security_audit "
        "WHERE event='denial' AND actor=%s AND target=%s", (login, path),
    ) == [(code,)]
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost") as raw:
        missing = await raw.request(method, path, json={} if method == "POST" else None)
    assert missing.status_code == 401
    assert missing.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"
    assert tenant_access_spy.checkouts == 0


# --- E03: catalog PATCH carrying `valor_unitario` (openspec.yaml 358-362) ---

_CATALOG_PATCH = "/api/v1/catalogo/{id}"


async def _material_y_valor(client_factory, session):
    from tests.helpers.fabrica import crear_material, patch_material

    admin = client_factory("admin-qa")
    material = await crear_material(admin, descripcion="Material E03")
    resp = await patch_material(admin, material["id_lista"], valor_unitario=3.5)
    assert resp.status_code == 200, resp.text

    async def valor() -> Decimal:
        return Decimal((await session.execute(
            text("SELECT valor_unitario FROM catalogo_materiales "
                 "WHERE id_lista=:m"), {"m": material["id_lista"]},
        )).scalar_one())

    assert await valor() == Decimal("3.500")
    return material["id_lista"], valor, admin


def _denials(auth_context, login, path):
    """Committed central denials for (actor, target): code, method, result,
    organization (text), actor, target, correlation id, timestamp."""
    return auth_context.execute(
        "SELECT details->>'code', details->>'method', result, "
        "organization_id::text, actor, target, correlation_id, at "
        "FROM security_audit WHERE event='denial' AND actor=%s AND target=%s "
        "ORDER BY id",
        (login, path),
    )


def _assert_exact_denial(auth_context, response, login, path, code):
    """F2: exactly one persisted denial with exact principal, tenant, route,
    result, code, nonempty correlation equal to X-Trace-Id, and a timestamp."""
    rows = _denials(auth_context, login, path)
    assert len(rows) == 1, rows
    (row_code, method, result, organization_id, actor, target,
     correlation_id, at) = rows[0]
    assert row_code == code
    assert method == "PATCH"
    assert result == "denied"
    assert organization_id == auth_context.accounts[login].organization_id
    assert organization_id == auth_context.organizations["a"]
    assert actor == login
    assert target == path
    assert correlation_id
    assert correlation_id == response.headers["X-Trace-Id"]
    assert at is not None


@pytest.mark.parametrize("login", ["qa", "tc-qa"])
@pytest.mark.parametrize("body", [
    {"valor_unitario": 2.5},
    {"valor_unitario": 0},
    {"valor_unitario": None},
    {"valor_unitario": 2.5, "descripcion": "Intento mixto"},
    {"descripcion": "Intento mixto", "valor_unitario": None},
])
async def test_REQ_RBAC_011_E03_catalog_patch_with_valor_unitario(
    client_factory, auth_context, tenant_access_spy, session, login, body,
):
    material_id, valor, _admin = await _material_y_valor(client_factory, session)

    async def descripcion(mid):
        await session.rollback()
        return (await session.execute(
            text("SELECT descripcion FROM catalogo_materiales WHERE id_lista=:m"),
            {"m": mid})).scalar_one()

    path = f"/api/v1/catalogo/{material_id}"
    desc_antes = await descripcion(material_id)
    client = client_factory(login)
    await client.authenticate()
    tenant_access_spy.checkouts = 0

    response = await client.patch(path, json=body)

    assert response.status_code == 403, response.text
    error = response.json()["error"]
    assert error["code"] == "AUTHORIZATION_FAILED"
    assert error["actor"] == login
    assert error["message"] == "Permiso insuficiente"
    assert tenant_access_spy.checkouts == 0
    await session.rollback()
    assert await valor() == Decimal("3.500")
    assert await descripcion(material_id) == desc_antes
    _assert_exact_denial(auth_context, response, login, path, "AUTHORIZATION_FAILED")


@pytest.mark.parametrize("login", ["qa", "tc-qa"])
async def test_REQ_RBAC_011_E03_without_valor_unitario_keeps_permission_denied(
    client_factory, auth_context, tenant_access_spy, session, login,
):
    material_id, valor, _admin = await _material_y_valor(client_factory, session)
    path = f"/api/v1/catalogo/{material_id}"
    client = client_factory(login)
    response = await client.patch(path, json={"descripcion": "Sin valor"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "PERMISSION_DENIED"
    assert response.json()["error"]["actor"] == login
    _assert_exact_denial(auth_context, response, login, path, "PERMISSION_DENIED")


async def test_REQ_RBAC_011_E03_not_extended_to_other_routes_or_pa(
    client_factory, auth_context, tenant_access_spy, session,
):
    material_id, _valor, _admin = await _material_y_valor(client_factory, session)
    tenant_access_spy.checkouts = 0
    qa = client_factory("qa")
    await qa.authenticate()
    # Other FO routes with the same payload key are not part of the contract.
    other = await qa.post(
        "/api/v1/fibra/carga-inicial",
        json={"material_id": material_id, "cantidad": 1, "valor_unitario": 2.5},
    )
    assert other.status_code == 403
    assert other.json()["error"]["code"] == "PERMISSION_DENIED"
    # FO DELETE keeps PERMISSION_DENIED (only PATCH is covered by E04).
    fo_delete = await qa.delete(f"/api/v1/fibra/materiales/{material_id}")
    assert fo_delete.status_code == 403
    assert fo_delete.json()["error"]["code"] == "PERMISSION_DENIED"
    # Different method on the same path: unchanged.
    delete = await qa.delete(f"/api/v1/catalogo/{material_id}")
    assert delete.status_code == 403
    assert delete.json()["error"]["code"] == "PERMISSION_DENIED"
    # Platform administrator keeps PERMISSION_DENIED.
    pa = client_factory("pa-qa")
    denied = await pa.patch(
        f"/api/v1/catalogo/{material_id}", json={"valor_unitario": None}
    )
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "PERMISSION_DENIED"
    assert denied.json()["error"]["actor"] == "pa-qa"
    assert tenant_access_spy.checkouts == 0


@pytest.mark.parametrize("raw", [b"{not json", b"[1, 2]", b'"valor_unitario"', b"null"])
async def test_REQ_RBAC_011_E03_malformed_or_non_object_body_is_not_a_trigger(
    client_factory, session, raw,
):
    material_id, _valor, _admin = await _material_y_valor(client_factory, session)
    qa = client_factory("qa")
    response = await qa.patch(
        f"/api/v1/catalogo/{material_id}", content=raw,
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code in {403, 422}
    if response.status_code == 403:
        assert response.json()["error"]["code"] == "PERMISSION_DENIED"


async def test_REQ_RBAC_011_E03_unauthenticated_and_csrf_still_enforced(
    client_factory, tenant_access_spy, session,
):
    material_id, _valor, _admin = await _material_y_valor(client_factory, session)
    path = f"/api/v1/catalogo/{material_id}"
    tenant_access_spy.checkouts = 0
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost") as raw:
        missing = await raw.patch(path, json={"valor_unitario": 1})
    assert missing.status_code == 401
    assert missing.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"
    qa = client_factory("qa")
    await qa.authenticate()
    token = qa.headers.pop("X-CSRF-Token")
    try:
        no_csrf = await qa.patch(path, json={"valor_unitario": 1})
    finally:
        qa.headers["X-CSRF-Token"] = token
    assert no_csrf.status_code == 403
    assert no_csrf.json()["error"]["code"] == "CSRF_FAILED"
    assert tenant_access_spy.checkouts == 0


async def test_REQ_RBAC_011_E03_administrator_value_update_and_null_noop(
    client_factory, session,
):
    from tests.helpers.fabrica import patch_material

    material_id, valor, admin = await _material_y_valor(client_factory, session)
    ok = await patch_material(admin, material_id, valor_unitario=2.5)
    assert ok.status_code == 200, ok.text
    await session.rollback()
    assert await valor() == Decimal("2.500")
    noop = await patch_material(admin, material_id, valor_unitario=None)
    assert noop.status_code == 200, noop.text
    await session.rollback()
    assert await valor() == Decimal("2.500")


# --- E04: FO material PATCH carrying `valor_unitario` (openspec.yaml 1360-1361) ---


@pytest.mark.parametrize("login", ["qa", "tc-qa"])
@pytest.mark.parametrize("body", [
    {"valor_unitario": 2.5},
    {"valor_unitario": 0},
    {"valor_unitario": None},
    {"valor_unitario": 2.5, "descripcion": "Intento mixto"},
    {"descripcion": "Intento mixto", "valor_unitario": None},
])
async def test_REQ_RBAC_011_E04_fibra_patch_with_valor_unitario(
    client_factory, auth_context, tenant_access_spy, session, login, body,
):
    from tests.helpers.fabrica import fibra_carga_inicial

    material_id, valor, admin = await _material_y_valor(client_factory, session)
    await fibra_carga_inicial(admin, material_id=material_id, cantidad=5)
    path = f"/api/v1/fibra/materiales/{material_id}"

    async def estado():
        await session.rollback()
        return (await session.execute(
            text("SELECT descripcion, valor_unitario FROM catalogo_materiales "
                 "WHERE id_lista=:m"), {"m": material_id})).one()

    antes = await estado()
    client = client_factory(login)
    await client.authenticate()
    tenant_access_spy.checkouts = 0

    response = await client.patch(path, json=body)

    assert response.status_code == 403, response.text
    error = response.json()["error"]
    assert error["code"] == "AUTHORIZATION_FAILED"
    assert error["actor"] == login
    assert error["message"] == "Permiso insuficiente"
    assert tenant_access_spy.checkouts == 0
    assert tuple(await estado()) == tuple(antes)
    assert await valor() == Decimal("3.500")
    _assert_exact_denial(auth_context, response, login, path, "AUTHORIZATION_FAILED")


@pytest.mark.parametrize("login", ["qa", "tc-qa"])
async def test_REQ_RBAC_011_E04_fibra_patch_without_valor_unitario_keeps_permission_denied(
    client_factory, auth_context, tenant_access_spy, session, login,
):
    material_id, _valor, _admin = await _material_y_valor(client_factory, session)
    path = f"/api/v1/fibra/materiales/{material_id}"
    client = client_factory(login)
    response = await client.patch(path, json={"descripcion": "Sin valor"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "PERMISSION_DENIED"
    assert response.json()["error"]["actor"] == login
    _assert_exact_denial(auth_context, response, login, path, "PERMISSION_DENIED")


async def test_REQ_RBAC_011_E04_pa_and_malformed_bodies_not_triggers(
    client_factory, tenant_access_spy, session,
):
    material_id, _valor, _admin = await _material_y_valor(client_factory, session)
    path = f"/api/v1/fibra/materiales/{material_id}"
    tenant_access_spy.checkouts = 0
    pa = client_factory("pa-qa")
    denied = await pa.patch(path, json={"valor_unitario": None})
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "PERMISSION_DENIED"
    assert denied.json()["error"]["actor"] == "pa-qa"
    assert tenant_access_spy.checkouts == 0
    qa = client_factory("qa")
    for raw in (b"{not json", b"[1, 2]", b'"valor_unitario"', b"null"):
        response = await qa.patch(
            path, content=raw, headers={"Content-Type": "application/json"}
        )
        assert response.status_code in {403, 422}
        if response.status_code == 403:
            assert response.json()["error"]["code"] == "PERMISSION_DENIED"


async def test_REQ_RBAC_011_E04_unauthenticated_and_csrf_still_enforced(
    client_factory, tenant_access_spy, session,
):
    material_id, _valor, _admin = await _material_y_valor(client_factory, session)
    path = f"/api/v1/fibra/materiales/{material_id}"
    tenant_access_spy.checkouts = 0
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost") as raw:
        missing = await raw.patch(path, json={"valor_unitario": 1})
    assert missing.status_code == 401
    assert missing.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"
    qa = client_factory("qa")
    await qa.authenticate()
    token = qa.headers.pop("X-CSRF-Token")
    try:
        no_csrf = await qa.patch(path, json={"valor_unitario": 1})
    finally:
        qa.headers["X-CSRF-Token"] = token
    assert no_csrf.status_code == 403
    assert no_csrf.json()["error"]["code"] == "CSRF_FAILED"
    assert tenant_access_spy.checkouts == 0


async def test_REQ_RBAC_011_E04_administrator_fibra_value_update_null_noop_and_mixed(
    client_factory, session,
):
    from tests.helpers.fabrica import fibra_carga_inicial

    material_id, valor, admin = await _material_y_valor(client_factory, session)
    await fibra_carga_inicial(admin, material_id=material_id, cantidad=5)
    path = f"/api/v1/fibra/materiales/{material_id}"
    ok = await admin.patch(path, json={"valor_unitario": 2.5})
    assert ok.status_code == 200, ok.text
    await session.rollback()
    assert await valor() == Decimal("2.500")
    noop = await admin.patch(path, json={"valor_unitario": None})
    assert noop.status_code == 200, noop.text
    await session.rollback()
    assert await valor() == Decimal("2.500")
    mixed = await admin.patch(
        path, json={"valor_unitario": 4.25, "descripcion": "Mixto OA"}
    )
    assert mixed.status_code == 200, mixed.text
    await session.rollback()
    assert await valor() == Decimal("4.250")
