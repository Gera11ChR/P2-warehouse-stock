"""REQ-RBAC-011 / T20 E01: bounded compatibility, no global error rewrite."""

import pytest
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
