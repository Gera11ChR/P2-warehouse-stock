"""T20 reusable real accounts, login, CSRF, offline TOTP and tenant routing.

Database-owner connections are restricted to fixture arrangement/inspection.
HTTP uses least-privilege runtime roles and the unmodified S01 dependencies.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import secrets
import time
from typing import Any
from uuid import uuid4

import psycopg
from psycopg import sql
import pyotp
from httpx import ASGITransport, AsyncClient, Response, URL
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.auth.passwords import hash_password
from app.auth.permissions import ADMIN_ROLES, ceiling_for_role
from app.auth.sessions import SESSION_COOKIE_NAME
from app.auth.tokens import hash_opaque_token
from app.auth.totp import TOTP_STEP_SECONDS, encrypt_totp_secret
from app.control.engine import get_control_session
from app.main import app
from app.provisioning.account_admin import install_account_admin
from app.provisioning.grants import apply_tenant_runtime_grants
from app.tenancy.cache import TenantEngineCache
from app.tenancy.resolver import TenantResolver, get_tenant_resolver


async def verify_test_totp(client: AsyncClient, code: str, csrf: str) -> Response:
    """Submit a real TOTP and refresh CSRF when the login rotates its cookie."""
    response = await AsyncClient.request(
        client, "POST", "/api/v1/auth/totp/verify", json={"code": code},
        headers={"Origin": "http://localhost:5173", "X-CSRF-Token": csrf},
    )
    if response.status_code == 200 and SESSION_COOKIE_NAME in response.cookies:
        me = await AsyncClient.request(client, "GET", "/api/v1/auth/me")
        if me.status_code != 200:
            raise RuntimeError(f"Test session after MFA failed: {me.status_code}: {me.text}")
        client.headers["X-CSRF-Token"] = me.json()["csrf_token"]
    return response


@lru_cache(maxsize=1)
def _credentials() -> tuple[str, str]:
    password = secrets.token_urlsafe(24)
    return password, hash_password(password)


@dataclass(frozen=True)
class TestAccount:
    id: str
    login: str
    role: str
    organization_id: str | None
    totp_secret: str | None


class AuthContext:
    def __init__(self, info: dict[str, Any], directory: Path) -> None:
        self.info = info
        self.directory = directory
        self.database = "dms_t20_ctl_" + uuid4().hex
        self.accounts: dict[str, TestAccount] = {}
        self._totp_locks: dict[str, asyncio.Lock] = {}
        self.organizations = {"a": str(uuid4()), "b": str(uuid4())}
        self.password, self.password_hash = _credentials()
        self.control_native = (
            f"postgresql://p2admin@/{self.database}?host={info['sock']}"
        )
        self.control_url = self.control_native.replace(
            "postgresql://p2admin", "postgresql+psycopg://dms_test_control_rt"
        )
        self.control_engine = create_async_engine(self.control_url, poolclass=NullPool)
        self.control_sm = async_sessionmaker(self.control_engine, expire_on_commit=False)
        self.secrets_path = directory / "tenant-secrets.json"
        self.resolver = TenantResolver(
            control_session_factory=self.control_sm,
            secrets_file=self.secrets_path,
            cache=TenantEngineCache(
                max_entries=2, pool_size=2, max_overflow=0,
                pool_recycle_seconds=1800, pool_timeout_seconds=5,
                global_connection_limit=4,
            ),
        )
        self.previous_overrides: dict[Any, Any] = {}

    async def __aenter__(self) -> AuthContext:
        with psycopg.connect(self.info["admin_url"], autocommit=True) as conn:
            if conn.execute(
                "SELECT 1 FROM pg_roles WHERE rolname = 'dms_test_control_rt'"
            ).fetchone() is None:
                conn.execute("CREATE ROLE dms_test_control_rt LOGIN NOSUPERUSER "
                             "NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS")
            conn.execute(sql.SQL("CREATE DATABASE {} TEMPLATE dms_ctl_tpl").format(
                sql.Identifier(self.database)
            ))
            conn.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(
                sql.Identifier(self.database)
            ))
            conn.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO dms_test_control_rt").format(
                sql.Identifier(self.database)
            ))
        with psycopg.connect(self.control_native, autocommit=True) as conn:
            conn.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
            conn.execute("GRANT USAGE ON SCHEMA public TO dms_test_control_rt")
            conn.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES "
                         "IN SCHEMA public TO dms_test_control_rt")
            conn.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public "
                         "TO dms_test_control_rt")
            conn.execute("REVOKE ALL ON security_audit FROM dms_test_control_rt")
            conn.execute("GRANT SELECT, INSERT ON security_audit TO dms_test_control_rt")
            # The runtime role is not the database owner, so the application takes the
            # restricted account-administration path (T26). Install the approved
            # production gate, exactly as init_control does, instead of broad table DML.
            install_account_admin(conn, "dms_test_control_rt")
            for key, database, role, native in (
                ("a", "p2_test", "dms_suite_a_rt", self.info["legacy_native_url"]),
                ("b", "dms_t_b_test", "dms_suite_b_rt", self.info["tenant_b_native_url"]),
            ):
                with psycopg.connect(native, autocommit=True) as tenant:
                    apply_tenant_runtime_grants(tenant, role, "p2admin")
                conn.execute(
                    "INSERT INTO organizations (id, slug, display_name, db_name, "
                    "db_host, db_port, runtime_role, state) "
                    "VALUES (%s, %s, %s, %s, %s, 5432, %s, 'ACTIVE')",
                    (self.organizations[key], f"suite-{key}", f"Suite {key}",
                     database, self.info["sock"], role),
                )
        self.secrets_path.write_text(json.dumps({
            "suite-a": secrets.token_urlsafe(24),
            "suite-b": secrets.token_urlsafe(24),
        }), encoding="utf-8")
        self.secrets_path.chmod(0o600)
        for login, role in (("qa", "SZ"), ("intruso", "SZ"),
                            ("admin-qa", "OA"), ("tc-qa", "TC"), ("pa-qa", "PA")):
            self.account(login, role=role)

        async def control_session():
            async with self.control_sm() as session:
                yield session

        self.previous_overrides = app.dependency_overrides.copy()
        app.dependency_overrides[get_control_session] = control_session
        app.dependency_overrides[get_tenant_resolver] = lambda: self.resolver
        return self

    async def __aexit__(self, *args: Any) -> None:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(self.previous_overrides)
        await self.resolver.dispose()
        await self.control_engine.dispose()
        with psycopg.connect(self.info["admin_url"], autocommit=True) as conn:
            conn.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(self.database)))

    def account(self, login: str, *, role: str = "SZ", tenant: str = "a") -> TestAccount:
        existing = self.accounts.get(login)
        if existing is not None:
            return existing
        account_id = str(uuid4())
        organization_id = None if role == "PA" else self.organizations[tenant]
        totp_secret = pyotp.random_base32() if role in ADMIN_ROLES else None
        self.execute(
            "INSERT INTO accounts (id, login, display_name, role, organization_id, "
            "active, password_hash, totp_secret_enc) VALUES (%s,%s,%s,%s,%s,TRUE,%s,%s)",
            (account_id, login, login, role, organization_id, self.password_hash,
             encrypt_totp_secret(totp_secret) if totp_secret else None),
        )
        account = TestAccount(account_id, login, role, organization_id, totp_secret)
        self.accounts[login] = account
        return account

    def totp_lock(self, account_id: str) -> asyncio.Lock:
        return self._totp_locks.setdefault(account_id, asyncio.Lock())

    def execute(self, query: str, params: tuple[Any, ...] = ()) -> list[tuple[Any, ...]]:
        with psycopg.connect(self.control_native, autocommit=True) as conn:
            cursor = conn.execute(query, params)
            return cursor.fetchall() if cursor.description is not None else []

    def grant(self, login: str, *permissions: str) -> None:
        account = self.account(login)
        if account.role not in {"SZ", "TC"} or not set(permissions) <= ceiling_for_role(account.role):
            raise ValueError("Test grant exceeds the approved SZ/TC ceiling")
        for permission in permissions:
            self.execute("INSERT INTO account_permissions (account_id, permission) "
                         "VALUES (%s, %s) ON CONFLICT DO NOTHING", (account.id, permission))

    def assign_unit(self, login: str, unit_id: int, *, tenant: str = "a") -> None:
        account = self.account(login)
        if account.organization_id != self.organizations[tenant]:
            raise ValueError("Cannot assign a Unit across tenants")
        url = self.info["legacy_native_url"] if tenant == "a" else self.info["tenant_b_native_url"]
        with psycopg.connect(url, autocommit=True) as conn:
            conn.execute("INSERT INTO equipos_integrantes (equipo_id, usuario, account_id) "
                         "VALUES (%s, %s, %s) ON CONFLICT (equipo_id, usuario) "
                         "DO UPDATE SET account_id = EXCLUDED.account_id",
                         (unit_id, login, account.id))


class AuthenticatedClient(AsyncClient):
    def __init__(self, context: AuthContext, login: str, *,
                 raise_app_exceptions: bool = True) -> None:
        super().__init__(transport=ASGITransport(app=app, raise_app_exceptions=raise_app_exceptions),
                         base_url="http://localhost", headers={"Origin": "http://localhost:5173"})
        self.context = context
        self.identity = context.account(login)
        self._logged_in = False
        self._login_lock = asyncio.Lock()
        self._elevation: Response | None = None

    async def authenticate(self) -> None:
        async with self._login_lock:
            if self._logged_in:
                return
            response = await super().request("POST", "/api/v1/auth/login", json={
                "login": self.identity.login, "password": self.context.password, "persistent": False,
            })
            if response.status_code != 200:
                raise RuntimeError(f"Test login failed: {response.status_code}: {response.text}")
            self.headers["X-CSRF-Token"] = response.json()["csrf_token"]
            if self.identity.role in ADMIN_ROLES:
                elevation = await self._verify_totp()
                if elevation.status_code != 200:
                    raise RuntimeError(f"Test login TOTP failed: {elevation.status_code}: {elevation.text}")
            self._logged_in = True

    async def request(self, method: str, url: URL | str, **kwargs: Any) -> Response:
        await self.authenticate()
        return await super().request(method, url, **kwargs)

    async def elevate(self) -> Response:
        await self.authenticate()
        if self._elevation is not None:
            token_hash = hash_opaque_token(self.cookies[SESSION_COOKIE_NAME])
            if self.context.execute(
                "SELECT 1 FROM sessions WHERE token_hash = %s "
                "AND revoked_at IS NULL AND elevated_until > now()",
                (token_hash,),
            ):
                return self._elevation
        return await self._verify_totp()

    def expire_elevation(self) -> None:
        token_hash = hash_opaque_token(self.cookies[SESSION_COOKIE_NAME])
        assert self.context.execute(
            "UPDATE sessions SET elevated_until = now() - interval '1 second' "
            "WHERE token_hash = %s AND revoked_at IS NULL RETURNING 1", (token_hash,)
        ) == [(1,)]

    async def _verify_totp(self) -> Response:
        if self.identity.totp_secret is None:
            raise ValueError("Only enrolled OA/PA test accounts can elevate")
        async with self.context.totp_lock(self.identity.id):
            [(last_step,)] = self.context.execute(
                "SELECT totp_last_step FROM accounts WHERE id = %s", (self.identity.id,)
            )
            now = time.time()
            step = int(now) // TOTP_STEP_SECONDS
            if last_step is not None:
                step = max(step, last_step + 1)
            # Tests can expire elevation before another TOTP step would be available.
            # Wait only if the next unused step is outside the verifier's one-step window.
            wait = (step - 1) * TOTP_STEP_SECONDS - now
            if wait > 0:
                await asyncio.sleep(wait + 0.05)
            code = pyotp.TOTP(self.identity.totp_secret).generate_otp(step)
            response = await verify_test_totp(self, code, self.headers["X-CSRF-Token"])
            if response.status_code == 200:
                self._elevation = response
            return response
