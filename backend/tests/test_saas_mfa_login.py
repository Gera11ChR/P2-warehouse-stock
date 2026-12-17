"""T04 login MFA acceptance tests on the disposable control and tenant databases."""

from collections.abc import AsyncIterator
from datetime import datetime, timedelta, timezone
from http.cookies import SimpleCookie
from types import SimpleNamespace

import psycopg
import pyotp
import pytest
from httpx import ASGITransport, AsyncClient, Response

from app.auth.account_capability import COOKIE_NAME, matches_session
from app.auth.errors import AuthenticationError
from app.auth.permissions import permissions_for_role
from app.auth.sessions import SESSION_COOKIE_NAME, validate_session
from app.auth.tokens import hash_opaque_token
from app.config import LOGIN_MAX_ATTEMPTS, MFA_ELEVATION_TTL_SECONDS, TOTP_MAX_ATTEMPTS
from app.main import app
from tests.helpers.authenticated import AuthContext, AuthenticatedClient
from tests.helpers.fabrica import carga_inicial, crear_material

LOGIN = "/api/v1/auth/login"
ME = "/api/v1/auth/me"
VERIFY = "/api/v1/auth/totp/verify"
LOGOUT = "/api/v1/auth/logout"
UNITS = "/api/v1/equipos"
PA = "pa-qa"
OA = "admin-qa"


@pytest.fixture
async def raw_client(auth_context: AuthContext) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://localhost",
        headers={"Origin": "http://localhost:5173"},
    ) as client:
        yield client


@pytest.fixture
def totp_now(monkeypatch: pytest.MonkeyPatch) -> datetime:
    now = datetime.now(timezone.utc)
    monkeypatch.setattr("app.auth.totp._utcnow", lambda: now)
    return now


async def _password_login(
    client: AsyncClient, context: AuthContext, login: str, *, persistent: bool = False,
) -> str:
    response = await client.post(LOGIN, json={
        "login": login, "password": context.password, "persistent": persistent,
    })
    assert response.status_code == 200, response.text
    assert response.cookies[SESSION_COOKIE_NAME] == client.cookies[SESSION_COOKIE_NAME]
    csrf = response.json()["csrf_token"]
    assert csrf
    client.headers["X-CSRF-Token"] = csrf
    return csrf


def _error(response: Response, status: int, code: str) -> None:
    assert response.status_code == status, response.text
    assert response.json()["error"]["code"] == code


def _totp(context: AuthContext, login: str) -> pyotp.TOTP:
    secret = context.account(login).totp_secret
    assert secret
    return pyotp.TOTP(secret)


def _invalid_code(totp: pyotp.TOTP, now: datetime) -> str:
    return next(code for code in ("000000", "111111", "222222", "333333")
                if not totp.verify(code, for_time=now, valid_window=1))


def _session(context: AuthContext, token: str) -> tuple:
    [row] = context.execute(
        "SELECT mfa_pending, revoked_at, elevated_until, csrf_hash FROM sessions "
        "WHERE token_hash = %s", (hash_opaque_token(token),),
    )
    return row


@pytest.mark.parametrize(("login", "role"), [(OA, "OA"), (PA, "PA")])
async def test_MFA_001_1_2_admin_password_yields_pending_session(
    raw_client: AsyncClient, auth_context: AuthContext, login: str, role: str,
) -> None:
    response = await raw_client.post(
        LOGIN, json={"login": login, "password": auth_context.password},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["role"] == role and data["permissions"] == []
    token = response.cookies[SESSION_COOKIE_NAME]
    assert token and data["csrf_token"]
    assert _session(auth_context, token) == (
        True, None, None, hash_opaque_token(data["csrf_token"]),
    )


async def test_MFA_002_1_pending_me_is_denied(
    raw_client: AsyncClient, auth_context: AuthContext,
) -> None:
    await _password_login(raw_client, auth_context, OA)
    _error(await raw_client.get(ME), 401, "MFA_LOGIN_REQUIRED")


async def test_MFA_002_2_pending_business_routes_never_open_tenant(
    raw_client: AsyncClient, auth_context: AuthContext,
    client_admin: AuthenticatedClient, tenant_access_spy: SimpleNamespace,
) -> None:
    material = await crear_material(client_admin, descripcion="Stock MFA")
    material_id = material["id_lista"]
    await carga_inicial(client_admin, material_id=material_id, cantidad=3)
    await _password_login(raw_client, auth_context, OA)
    checkouts = tenant_access_spy.checkouts
    with psycopg.connect(auth_context.info["legacy_native_url"], autocommit=True) as conn:
        query = "SELECT stock_actual FROM inventario_almacen WHERE material_id = %s"
        assert conn.execute(query, (material_id,)).fetchall() == [(3,)]
        _error(await raw_client.get(UNITS), 401, "MFA_LOGIN_REQUIRED")
        _error(await raw_client.post("/api/v1/inventario/sumar-cantidad", json={
            "destino": "GENERAL", "material_id": material_id, "cantidad": 2,
        }), 401, "MFA_LOGIN_REQUIRED")
        assert conn.execute(query, (material_id,)).fetchall() == [(3,)]
    assert tenant_access_spy.checkouts == checkouts


async def test_MFA_002_3_pending_pa_cannot_use_platform(
    raw_client: AsyncClient, auth_context: AuthContext,
) -> None:
    await _password_login(raw_client, auth_context, PA)
    _error(await raw_client.get("/api/v1/plataforma/organizaciones"), 401, "MFA_LOGIN_REQUIRED")


async def test_MFA_002_4_pending_can_logout(
    raw_client: AsyncClient, auth_context: AuthContext,
) -> None:
    await _password_login(raw_client, auth_context, OA)
    token = raw_client.cookies[SESSION_COOKIE_NAME]
    assert (await raw_client.post(LOGOUT)).status_code == 204
    assert _session(auth_context, token)[1] is not None


async def test_MFA_003_1_3_rotation_changes_session_csrf_and_capability(
    raw_client: AsyncClient, auth_context: AuthContext, totp_now: datetime,
) -> None:
    old_csrf = await _password_login(raw_client, auth_context, OA, persistent=True)
    old_token = raw_client.cookies[SESSION_COOKIE_NAME]
    code = _totp(auth_context, OA).at(totp_now)
    response = await raw_client.post(VERIFY, json={"code": code})
    assert response.status_code == 200, response.text
    data = response.json()
    assert set(data) == {"elevated_until", "ttl_seconds"}
    assert data["ttl_seconds"] == MFA_ELEVATION_TTL_SECONDS
    elevated_until = totp_now + timedelta(seconds=MFA_ELEVATION_TTL_SECONDS)
    assert datetime.fromisoformat(data["elevated_until"]) == elevated_until

    token = response.cookies[SESSION_COOKIE_NAME]
    assert token and token != old_token
    assert _session(auth_context, old_token)[1] is not None
    pending, revoked, elevated, csrf_hash = _session(auth_context, token)
    assert (pending, revoked, elevated) == (False, None, elevated_until)
    assert csrf_hash != hash_opaque_token(old_csrf)
    assert auth_context.execute(
        "SELECT persistent FROM sessions WHERE token_hash = %s", (hash_opaque_token(token),),
    ) == [(True,)]

    account = auth_context.account(OA)
    cookies: SimpleCookie[str] = SimpleCookie()
    for header in response.headers.get_list("set-cookie"):
        cookies.load(header)
    capability = cookies[COOKIE_NAME].value
    identity = {"account_id": account.id, "organization_id": account.organization_id}
    assert matches_session(capability, **identity, session_token=token)
    assert not matches_session(capability, **identity, session_token=old_token)
    assert auth_context.execute(
        "SELECT event, result, details->>'rotated' FROM security_audit "
        "WHERE actor = %s AND event IN ('session', 'mfa') ORDER BY id", (OA,),
    ) == [("session", "success", "false"), ("session", "success", "true"), ("mfa", "success", None)]

    me = await raw_client.get(ME)
    assert me.status_code == 200, me.text
    assert set(me.json()["permissions"]) == permissions_for_role("OA")
    csrf = me.json()["csrf_token"]
    assert csrf != old_csrf and hash_opaque_token(csrf) == _session(auth_context, token)[3]
    _error(await raw_client.post(LOGOUT), 403, "CSRF_FAILED")
    assert (await raw_client.get(UNITS)).status_code == 200

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://localhost",
        cookies={SESSION_COOKIE_NAME: old_token}, headers=raw_client.headers,
    ) as replay:
        _error(await replay.get(ME), 401, "SESSION_INVALID")
        _error(await replay.get(UNITS), 401, "SESSION_INVALID")
        _error(await replay.post(VERIFY, json={"code": code}), 401, "SESSION_INVALID")
        _error(await replay.post(LOGOUT), 401, "SESSION_INVALID")
    assert (await raw_client.get(ME)).status_code == 200


async def test_MFA_003_2_wrong_code_keeps_session_pending(
    raw_client: AsyncClient, auth_context: AuthContext, totp_now: datetime,
) -> None:
    await _password_login(raw_client, auth_context, OA)
    token = raw_client.cookies[SESSION_COOKIE_NAME]
    code = _invalid_code(_totp(auth_context, OA), totp_now)
    _error(await raw_client.post(VERIFY, json={"code": code}), 401, "MFA_FAILED")
    assert _session(auth_context, token)[:3] == (True, None, None)
    _error(await raw_client.get(ME), 401, "MFA_LOGIN_REQUIRED")


@pytest.mark.parametrize("challenges", [1, 3], ids=["MFA-004.1", "MFA-004.2"])
async def test_MFA_004_closed_challenges_revoke_and_throttle(
    raw_client: AsyncClient, auth_context: AuthContext, totp_now: datetime, challenges: int,
) -> None:
    totp = _totp(auth_context, OA)
    invalid = _invalid_code(totp, totp_now)
    for _ in range(challenges):
        await _password_login(raw_client, auth_context, OA)
        token = raw_client.cookies[SESSION_COOKIE_NAME]
        for _ in range(TOTP_MAX_ATTEMPTS - 1):
            _error(await raw_client.post(VERIFY, json={"code": invalid}), 401, "MFA_FAILED")
        _error(await raw_client.post(VERIFY, json={"code": invalid}), 429, "MFA_CHALLENGE_CLOSED")
        assert _session(auth_context, token)[1] is not None
        _error(await raw_client.get(ME), 401, "SESSION_INVALID")
    if challenges == 3:
        await _password_login(raw_client, auth_context, OA)
        _error(await raw_client.post(VERIFY, json={"code": totp.at(totp_now)}), 429, "MFA_THROTTLED")
        assert _session(auth_context, raw_client.cookies[SESSION_COOKIE_NAME])[:3] == (True, None, None)
        _error(await raw_client.get(ME), 401, "MFA_LOGIN_REQUIRED")


async def test_MFA_005_1_pending_lifetime_runs_from_creation(
    raw_client: AsyncClient, auth_context: AuthContext,
) -> None:
    await _password_login(raw_client, auth_context, OA, persistent=True)
    token = raw_client.cookies[SESSION_COOKIE_NAME]
    async with auth_context.control_sm() as session:
        initial = await validate_session(session, token, touch=False)
        t = initial.created_at
        valid = await validate_session(session, token, now=t + timedelta(seconds=299))
        assert valid.mfa_pending and valid.last_seen_at == t + timedelta(seconds=299)
        for seconds in (300, 301):
            with pytest.raises(AuthenticationError) as expired:
                await validate_session(session, token, now=t + timedelta(seconds=seconds))
            assert expired.value.code == "SESSION_INVALID"


@pytest.mark.parametrize("login", [OA, PA])
async def test_MFA_006_1_enrollment_denials_do_not_lock_password_login(
    raw_client: AsyncClient, auth_context: AuthContext, login: str,
) -> None:
    account = auth_context.account(login)
    auth_context.execute("UPDATE accounts SET totp_secret_enc = NULL WHERE id = %s", (account.id,))
    for _ in range(LOGIN_MAX_ATTEMPTS + 1):
        response = await raw_client.post(LOGIN, json={"login": login, "password": auth_context.password})
        _error(response, 403, "MFA_ENROLLMENT_REQUIRED")
        assert SESSION_COOKIE_NAME not in response.cookies
    assert auth_context.execute("SELECT count(*) FROM sessions WHERE account_id = %s", (account.id,)) == [(0,)]
    assert auth_context.execute(
        "SELECT count(*) FROM security_audit WHERE actor = %s AND event = 'authentication' "
        "AND result = 'denied' AND details->>'reason' = 'mfa_not_enrolled'", (login,),
    ) == [(LOGIN_MAX_ATTEMPTS + 1,)]

    for _ in range(LOGIN_MAX_ATTEMPTS):
        response = await raw_client.post(LOGIN, json={"login": login, "password": "wrong-password"})
        _error(response, 401, "AUTHENTICATION_FAILED")
    blocked = await raw_client.post(LOGIN, json={"login": login, "password": auth_context.password})
    _error(blocked, 429, "AUTHENTICATION_THROTTLED")


@pytest.mark.parametrize(("login", "role"), [("qa", "SZ"), ("tc-qa", "TC")])
async def test_MFA_007_1_non_admin_login_remains_active(
    raw_client: AsyncClient, auth_context: AuthContext, login: str, role: str,
) -> None:
    assert auth_context.account(login).totp_secret is None
    response = await raw_client.post(LOGIN, json={"login": login, "password": auth_context.password})
    assert response.status_code == 200, response.text
    assert set(response.json()["permissions"]) == permissions_for_role(role)
    assert _session(auth_context, raw_client.cookies[SESSION_COOKIE_NAME])[:3] == (False, None, None)
    assert (await raw_client.get(ME)).status_code == 200
    assert (await raw_client.get(UNITS)).status_code == 200
