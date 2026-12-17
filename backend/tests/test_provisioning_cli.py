"""T12 — CLI local de bootstrap, activación y recuperación administrativa.

Cubre REQ-AUTHN-011 (bootstrap PA no repetible, sin credenciales demo),
REQ-PROV-011 (activación del primer OA), REQ-AUTHN-014 (recuperación
excepcional con revocación y re-enrollment), REQ-AUTHN-009 (TOTP offline)
y AC-AUTHN-014.3/AC-PROV-011.2 (sin ruta web/panel).

El clúster es efímero (`initdb`/`pg_ctl` en /tmp/opencode) y se destruye
al terminar el módulo; `p2` y `p2_test` no participan.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterator
from uuid import uuid4

import psycopg
import pyotp
import pytest
from cryptography.fernet import Fernet, MultiFernet
from sqlalchemy.engine import make_url

import app.auth.totp as totp_module
import app.provisioning.cli as provisioning_cli
from app.auth.passwords import verify_password
from app.auth.tokens import hash_opaque_token
from app.config import MFA_ENCRYPTION_KEYS
from app.provisioning.cli import (
    CliError,
    CliIO,
    _enroll_totp,
    activate_org_admin,
    create_platform_admin,
    init_control,
    recover_admin,
)
from app.provisioning.service import (
    TenantProvisioningRequest,
    provision_tenant,
)
from tests.helpers.cluster_temporal import cluster_temporal, pg_tool

pytestmark = pytest.mark.critical

_CONTROL_DATABASE = "dms_ctl_t12"
_CONTROL_URL = "dms_ctl_t12"
_CONTROL_CLOCK_DATABASE = "dms_ctl_t12_clock"
_CONTROL_RUNTIME_ROLE = "dms_control_rt"
_TENANT_SLUG = "t12ten"
_TENANT_OA_LOGIN = "oa.t12"
_PA_LOGIN = "pa.t12"
_PA_CLOCK_LOGIN = "pa.reloj"

_OLD_PA_PASSWORD = "PaPassword-T12!"
_OLD_PA_SECRET = "JBSWY3DPEHPK3PXP"
_NEW_PA_PASSWORD = "NewPaPassword-T12!"
_NEW_PA_SECRET = "MFRGGZDFMZTWQ2LK"
_OA_PASSWORD = "OaPassword-T12!"
_OA_SECRET = "KRSXG5CTMVRXEZLU"
_PA_CLOCK_PASSWORD = "PaRelojPassword-T12!"
_PA_CLOCK_SECRET = "GEZDGNBVGY3TQOJQ"
_CLOCK_PASSWORD_1 = "ClockRecovery1!"
_CLOCK_PASSWORD_2 = "ClockRecovery2!"
_CLOCK_PASSWORD_3 = "ClockRecovery3!"
_CLOCK_SECRET_1 = "JBSWY3DPEHPK3PXP"
_CLOCK_SECRET_2 = "MFRGGZDFMZTWQ2LK"
_CLOCK_SECRET_3 = "KRSXG5CTMVRXEZLU"
_CLOCK_SECRET_4 = "GEZDGNBVGY3TQOJQ"
_ENROLL_ACTION = "enroll-admin-totp"
_ENROLL_NOW = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)
_ENROLL_SECRET = "IZHU6QSBKJCEGRCF"


def _native(url: str) -> str:
    return (
        make_url(url)
        .set(drivername="postgresql")
        .render_as_string(hide_password=False)
    )


def _sql(
    url: str,
    query: str,
    params: tuple[Any, ...] = (),
) -> list[tuple[Any, ...]]:
    with psycopg.connect(_native(url), autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(query, params)
            if cur.description is not None:
                return cur.fetchall()
            return []


def _decrypt(secret_enc: str) -> str:
    fernet = MultiFernet([Fernet(key) for key in MFA_ENCRYPTION_KEYS])
    return fernet.decrypt(secret_enc.encode()).decode()


def _code(secret: str, now: datetime) -> str:
    return pyotp.TOTP(secret).at(now)


def _io(
    *,
    secrets: tuple[str, ...] = (),
    prompts: tuple[str, ...] = (),
    outputs: list[str] | None = None,
) -> CliIO:
    secret_iter = iter(secrets)
    prompt_iter = iter(prompts)

    def _secret(_prompt: str) -> str:
        return next(secret_iter)

    def _prompt(_prompt: str) -> str:
        return next(prompt_iter)

    def _write(line: str) -> None:
        if outputs is not None:
            outputs.append(line)

    return CliIO(
        prompt=_prompt,
        prompt_secret=_secret,
        write=_write,
    )


def _must_not_prompt(_prompt: str) -> str:
    raise AssertionError("el comando no debía solicitar entrada")


def _account(control_url: str, login: str) -> dict[str, Any]:
    rows = _sql(
        control_url,
        "SELECT id::text, login, role, organization_id::text, active, "
        "password_hash, totp_secret_enc, totp_last_step "
        "FROM accounts WHERE lower(login) = lower(%s)",
        (login,),
    )
    assert len(rows) == 1
    keys = (
        "id",
        "login",
        "role",
        "organization_id",
        "active",
        "password_hash",
        "totp_secret_enc",
        "totp_last_step",
    )
    return dict(zip(keys, rows[0]))


def _org(control_url: str, slug: str) -> dict[str, Any]:
    rows = _sql(
        control_url,
        "SELECT id::text, state, db_name FROM organizations "
        "WHERE slug = %s",
        (slug,),
    )
    assert len(rows) == 1
    return dict(zip(("id", "state", "db_name"), rows[0]))


def _oa(control_url: str, organization_id: str) -> dict[str, Any]:
    rows = _sql(
        control_url,
        "SELECT id::text, login, active, password_hash, "
        "totp_secret_enc, totp_last_step FROM accounts "
        "WHERE organization_id = %s AND role = 'OA'",
        (organization_id,),
    )
    assert len(rows) == 1
    keys = (
        "id",
        "login",
        "active",
        "password_hash",
        "totp_secret_enc",
        "totp_last_step",
    )
    return dict(zip(keys, rows[0]))


def _audit_rows(
    control_url: str, action: str
) -> list[tuple[Any, ...]]:
    return [
        row
        for row in _sql(
            control_url,
            "SELECT actor, result, target, details::text "
            "FROM security_audit WHERE event = 'identity' "
            "ORDER BY id",
        )
        if f'"action": "{action}"' in row[3]
    ]


def _assert_sin_secretos(
    rows: list[tuple[Any, ...]], *secretos: str
) -> None:
    for actor, result, target, details in rows:
        blob = f"{actor} {result} {target} {details}"
        for secreto in secretos:
            assert secreto not in blob
        assert "password_hash" not in blob
        assert "$argon2" not in blob


@pytest.fixture(scope="module")
def entorno() -> Iterator[dict[str, Any]]:
    if pg_tool("initdb") is None or pg_tool("pg_ctl") is None:
        pytest.skip("binarios de PostgreSQL no disponibles")

    with cluster_temporal() as info:
        admin_url = info["admin_url"]
        control_url = (
            f"postgresql+psycopg://p2admin@/{_CONTROL_URL}"
            f"?host={info['sock']}"
        )
        inicial = init_control(
            admin_url=admin_url,
            control_url=control_url,
            control_runtime_role=_CONTROL_RUNTIME_ROLE,
            os_user="operador-t12",
        )
        tablas = {
            str(nombre)
            for (nombre,) in _sql(
                control_url,
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = 'public' "
                "AND table_type = 'BASE TABLE'",
            )
        }
        cuentas_iniciales = int(
            _sql(control_url, "SELECT count(*) FROM accounts")[0][0]
        )
        rol = _sql(
            admin_url,
            "SELECT rolcanlogin, rolsuper, rolcreatedb, rolcreaterole, "
            "rolreplication, rolbypassrls FROM pg_roles "
            "WHERE rolname = %s",
            (_CONTROL_RUNTIME_ROLE,),
        )[0]
        yield {
            "admin_url": admin_url,
            "control_url": control_url,
            "sock": info["sock"],
            "init": inicial,
            "tables": tablas,
            "accounts_initial": cuentas_iniciales,
            "role_attributes": tuple(bool(value) for value in rol),
        }


@pytest.fixture(scope="module")
def pa(entorno: dict[str, Any]) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    outputs: list[str] = []
    result = create_platform_admin(
        login=_PA_LOGIN,
        display_name="PA T12",
        control_url=entorno["control_url"],
        io=_io(
            secrets=(
                _OLD_PA_PASSWORD,
                _OLD_PA_PASSWORD,
                _code(_OLD_PA_SECRET, now),
            ),
            outputs=outputs,
        ),
        os_user="operador-t12",
        now=now,
        totp_secret_factory=lambda: _OLD_PA_SECRET,
    )
    return {
        "result": result,
        "password": _OLD_PA_PASSWORD,
        "secret": _OLD_PA_SECRET,
        "now": now,
        "outputs": outputs,
    }


@pytest.fixture(scope="module")
def tenant_pendiente(
    entorno: dict[str, Any],
) -> dict[str, Any]:
    request = TenantProvisioningRequest(
        slug=_TENANT_SLUG,
        display_name="Tenant T12",
        first_oa_login=_TENANT_OA_LOGIN,
        first_oa_name="OA T12",
        requested_by="qa-t12",
    )
    result = provision_tenant(
        request,
        admin_url=entorno["admin_url"],
        control_url=entorno["control_url"],
        control_runtime_role=_CONTROL_RUNTIME_ROLE,
        correlation_id="corr-t12-tenant",
    )
    return {"result": result, "org": _org(entorno["control_url"], _TENANT_SLUG)}


@pytest.fixture(scope="module")
def entorno_reloj(entorno: dict[str, Any]) -> dict[str, Any]:
    control_url = (
        f"postgresql+psycopg://p2admin@/{_CONTROL_CLOCK_DATABASE}"
        f"?host={entorno['sock']}"
    )
    init_control(
        admin_url=entorno["admin_url"],
        control_url=control_url,
        control_runtime_role=_CONTROL_RUNTIME_ROLE,
        os_user="operador-t12",
    )
    now = datetime.now(timezone.utc).replace(microsecond=0)
    create_platform_admin(
        login=_PA_CLOCK_LOGIN,
        display_name="PA Reloj",
        control_url=control_url,
        io=_io(
            secrets=(
                _PA_CLOCK_PASSWORD,
                _PA_CLOCK_PASSWORD,
                _code(_PA_CLOCK_SECRET, now),
            ),
        ),
        os_user="operador-t12",
        now=now,
        totp_secret_factory=lambda: _PA_CLOCK_SECRET,
    )
    return {
        "control_url": control_url,
        "login": _PA_CLOCK_LOGIN,
        "password": _PA_CLOCK_PASSWORD,
        "secret": _PA_CLOCK_SECRET,
        "now": now,
    }


def _parchear_reloj(
    monkeypatch: pytest.MonkeyPatch, clock: dict[str, datetime]
) -> None:
    monkeypatch.setattr(totp_module, "_utcnow", lambda: clock["now"])


def _insertar_sesion(
    control_url: str, account_id: str, token: str
) -> None:
    _sql(
        control_url,
        "INSERT INTO sessions "
        "(token_hash, account_id, csrf_hash, persistent, expires_at) "
        "VALUES (%s, %s, %s, false, now() + interval '1 hour')",
        (
            hash_opaque_token(token),
            account_id,
            hash_opaque_token(token + ":csrf"),
        ),
    )


def _sesion_revocada(control_url: str, token: str) -> bool:
    rows = _sql(
        control_url,
        "SELECT revoked_at IS NOT NULL FROM sessions "
        "WHERE token_hash = %s",
        (hash_opaque_token(token),),
    )
    return bool(rows and rows[0][0])


@pytest.fixture
def control_enrollment(
    entorno: dict[str, Any],
    request: pytest.FixtureRequest,
) -> tuple[str, str]:
    revision = getattr(request, "param", "0002")
    database = f"dms_ctl_t05_{uuid4().hex}"
    _sql(entorno["admin_url"], f"CREATE DATABASE {database}")
    url = f"postgresql+psycopg://p2admin@/{database}?host={entorno['sock']}"
    migration = subprocess.run(
        [
            sys.executable, "-m", "alembic", "-c", "alembic_control.ini",
            "upgrade", revision,
        ],
        cwd=Path(__file__).resolve().parents[1],
        env={
            **os.environ,
            "P2_ENV": "development",
            "P2_CONTROL_DATABASE_URL": url,
            "P2_DATABASE_URL": url,
            "P2_CONTROL_RUNTIME_ROLE": _CONTROL_RUNTIME_ROLE,
        },
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert migration.returncode == 0, migration.stderr
    assert _sql(url, "SELECT version_num FROM alembic_version") == [(revision,)]
    organization_id = _sql(
        url,
        "INSERT INTO organizations "
        "(slug, display_name, db_name, db_host, db_port, runtime_role, state) "
        "VALUES ('enroll', 'Enroll', 'dms_t05_unused', %s, 6543, 'unused', 'ACTIVE') "
        "RETURNING id::text",
        (entorno["sock"],),
    )[0][0]
    return url, organization_id


def _cuenta_enrollment(
    control: tuple[str, str],
    login: str,
    role: str,
    *,
    active: bool = True,
    password_hash: str | None = "hash-existente",
    secret_enc: str | None = None,
) -> str:
    url, organization_id = control
    (account_id,), = _sql(
        url,
        "INSERT INTO accounts (login, display_name, role, organization_id, "
        "active, password_hash, totp_secret_enc) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id::text",
        (
            login, login, role, None if role == "PA" else organization_id,
            active, password_hash, secret_enc,
        ),
    )
    return account_id


@pytest.mark.parametrize(
    ("control_enrollment", "role"), [("0001", "OA"), ("0002", "PA")],
    indirect=["control_enrollment"],
)
def test_ENR_001_1_y_002_1_enroll_admin_totp_sin_pin_de_revision(
    control_enrollment: tuple[str, str],
    role: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    url, _ = control_enrollment
    login = "admin.pendiente"
    account_id = _cuenta_enrollment(control_enrollment, login, role)
    enrolled_cipher = totp_module.encrypt_totp_secret(_OA_SECRET)
    _cuenta_enrollment(
        control_enrollment, "oa.enrolado", "OA", secret_enc=enrolled_cipher,
    )
    _cuenta_enrollment(control_enrollment, "oa.inactivo", "OA", active=False)
    sz_id = _cuenta_enrollment(control_enrollment, "sz.activo", "SZ")
    _insertar_sesion(url, account_id, "t05-activa-1")
    _insertar_sesion(url, account_id, "t05-activa-2")
    _insertar_sesion(url, sz_id, "t05-sz")
    original = _account(url, login)

    args = [_ENROLL_ACTION, "--control-url", url]
    assert provisioning_cli.main([*args, "--list"]) == 1
    preflight = capsys.readouterr()
    assert preflight.out == f"{role} {login}\n"
    assert preflight.err == ""
    assert _audit_rows(url, _ENROLL_ACTION) == []

    code = _code(_ENROLL_SECRET, _ENROLL_NOW)
    output: list[str] = []
    stream = _io(prompts=(login.upper(),), secrets=(code,), outputs=output)
    with monkeypatch.context() as mp:
        mp.setattr(provisioning_cli, "CliIO", lambda: stream)
        mp.setattr(provisioning_cli, "new_totp_secret", lambda: _ENROLL_SECRET)
        _parchear_reloj(mp, {"now": _ENROLL_NOW})
        assert provisioning_cli.main([*args, "--login", login]) == 0
    assert output == [
        f"Secreto TOTP (se muestra una sola vez): {_ENROLL_SECRET}",
        f"TOTP configurado para {login}; sesiones revocadas: 2",
    ]
    captured = capsys.readouterr()
    assert captured.out == captured.err == ""

    account = _account(url, login)
    encrypted = account["totp_secret_enc"]
    assert encrypted != _ENROLL_SECRET
    assert _decrypt(encrypted) == _ENROLL_SECRET
    step = int(_ENROLL_NOW.timestamp()) // 30
    assert account == {
        **original, "totp_secret_enc": encrypted, "totp_last_step": step,
    }
    assert _sesion_revocada(url, "t05-activa-1")
    assert _sesion_revocada(url, "t05-activa-2")
    assert not _sesion_revocada(url, "t05-sz")
    audit = _audit_rows(url, _ENROLL_ACTION)
    (_, result, target, details), = audit
    assert (result, target) == ("success", login)
    assert json.loads(details) == {
        "action": _ENROLL_ACTION,
        "role": role,
        "revoked_sessions": 2,
        "totp_enrolled": True,
    }
    _assert_sin_secretos(
        audit, _ENROLL_SECRET, encrypted, code, original["password_hash"],
    )

    assert provisioning_cli.main([*args, "--list"]) == 0
    preflight = capsys.readouterr()
    assert preflight.out == preflight.err == ""
    assert _audit_rows(url, _ENROLL_ACTION) == audit


@pytest.mark.parametrize(
    ("case", "reason"),
    [
        ("enrolled", "already_enrolled"),
        ("non-admin", "admin_not_found"),
        ("inactive", "inactive"),
        ("missing", "admin_not_found"),
        ("no-password", "not_enrolled"),
        ("wrong-login", "authorization_failed"),
        ("wrong-code", "invalid_input"),
        ("concurrent-enrollment", "changed_during_operation"),
    ],
)
def test_ENR_001_2_a_4_rechaza_enrollment_sin_cambiar_cuenta_ni_sesion(
    control_enrollment: tuple[str, str],
    case: str,
    reason: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    url, _ = control_enrollment
    login = "cuenta.t05"
    existing_cipher = totp_module.encrypt_totp_secret(_OA_SECRET)
    if case != "missing":
        account_id = _cuenta_enrollment(
            control_enrollment,
            login,
            "SZ" if case == "non-admin" else "OA",
            active=case != "inactive",
            password_hash=None if case == "no-password" else "hash-existente",
            secret_enc=existing_cipher if case == "enrolled" else None,
        )
        _insertar_sesion(url, account_id, "t05-no-revocar")
        original = _account(url, login)
    sessions = _sql(url, "SELECT * FROM sessions")
    code = _code(_ENROLL_SECRET, _ENROLL_NOW)

    def prompt_secret(_prompt: str) -> str:
        if case == "wrong-code":
            valid_codes = {
                _code(_ENROLL_SECRET, _ENROLL_NOW + timedelta(seconds=offset * 30))
                for offset in (-1, 0, 1)
            }
            return next(
                f"{candidate:06d}" for candidate in range(4)
                if f"{candidate:06d}" not in valid_codes
            )
        assert case == "concurrent-enrollment"
        # Simula otro enrolamiento mientras el operador introduce su código.
        _sql(
            url, "UPDATE accounts SET totp_secret_enc = %s, totp_last_step = 123 "
            "WHERE login = %s", (existing_cipher, login),
        )
        original.update(totp_secret_enc=existing_cipher, totp_last_step=123)
        return code

    def prompt(message: str) -> str:
        if case == "wrong-login":
            return "incorrecto"
        if case in {"wrong-code", "concurrent-enrollment"}:
            return login
        return _must_not_prompt(message)

    stream = CliIO(prompt=prompt, prompt_secret=prompt_secret)
    monkeypatch.setattr(provisioning_cli, "CliIO", lambda: stream)
    monkeypatch.setattr(provisioning_cli, "new_totp_secret", lambda: _ENROLL_SECRET)
    _parchear_reloj(monkeypatch, {"now": _ENROLL_NOW})
    assert provisioning_cli.main(
        [_ENROLL_ACTION, "--control-url", url, "--login", login],
    ) == 1

    captured = capsys.readouterr()
    if case in {"wrong-code", "concurrent-enrollment"}:
        assert captured.out == f"Secreto TOTP (se muestra una sola vez): {_ENROLL_SECRET}\n"
    else:
        assert captured.out == ""
    assert captured.err.startswith("ERROR: ")
    for secret in (_ENROLL_SECRET, existing_cipher, code):
        assert secret not in captured.err
    if case == "missing":
        assert _sql(url, "SELECT login FROM accounts") == []
    else:
        assert _account(url, login) == original
    assert _sql(url, "SELECT * FROM sessions") == sessions
    audit = _audit_rows(url, _ENROLL_ACTION)
    (_, result, target, details), = audit
    assert (result, target) == ("denied", login)
    assert json.loads(details) == {"action": _ENROLL_ACTION, "reason": reason}
    _assert_sin_secretos(audit, _ENROLL_SECRET, existing_cipher, code)


def test_REQ_AUTHN_011_1_init_control_y_sin_identidades_demo(
    entorno: dict[str, Any],
) -> None:
    """AC-AUTHN-011.1: el baseline de control no contiene cuentas demo ni
    credenciales por defecto; init-control crea esquema y rol runtime."""
    inicial = entorno["init"]
    assert inicial.database == _CONTROL_DATABASE
    assert inicial.runtime_role == _CONTROL_RUNTIME_ROLE
    assert inicial.revision == "0002"
    assert inicial.database_created is True
    assert inicial.role_created is True
    assert entorno["accounts_initial"] == 0
    assert entorno["role_attributes"] == (
        True,
        False,
        False,
        False,
        False,
        False,
    )
    assert _sql(
        entorno["control_url"],
        "SELECT has_table_privilege(%s, 'security_audit', 'INSERT'), "
        "has_table_privilege(%s, 'security_audit', 'SELECT'), "
        "has_table_privilege(%s, 'security_audit', 'UPDATE'), "
        "has_table_privilege(%s, 'security_audit', 'DELETE')",
        (
            _CONTROL_RUNTIME_ROLE,
            _CONTROL_RUNTIME_ROLE,
            _CONTROL_RUNTIME_ROLE,
            _CONTROL_RUNTIME_ROLE,
        ),
    ) == [(True, True, False, False)]
    assert {
        "accounts",
        "account_permissions",
        "sessions",
        "security_audit",
        "organizations",
        "legacy_actor_map",
        "provisioning_requests",
        "migration_manifest",
    } <= entorno["tables"]

    auditoria = _sql(
        entorno["control_url"],
        "SELECT actor, result, target, details::text "
        "FROM security_audit WHERE event = 'provisioning' "
        "AND details->>'action' = 'init-control'",
    )
    assert any(
        actor == "operador-t12"
        and result == "success"
        and target == _CONTROL_DATABASE
        for actor, result, target, _details in auditoria
    )

    otra = init_control(
        admin_url=entorno["admin_url"],
        control_url=entorno["control_url"],
        control_runtime_role=_CONTROL_RUNTIME_ROLE,
        os_user="operador-t12",
    )
    assert otra.database_created is False
    assert otra.role_created is False
    assert otra.revision == "0002"
    assert _sql(
        entorno["admin_url"],
        "SELECT count(*) FROM pg_database WHERE datname = %s",
        (_CONTROL_DATABASE,),
    ) == [(1,)]
    assert _sql(
        entorno["admin_url"],
        "SELECT count(*) FROM pg_roles WHERE rolname = %s",
        (_CONTROL_RUNTIME_ROLE,),
    ) == [(1,)]

    cli_module = __import__(
        "app.provisioning.cli", fromlist=["__file__"]
    )
    assert cli_module.__file__ is not None
    fuente = Path(cli_module.__file__).read_text(encoding="utf-8")
    assert "Demo123!" not in fuente
    assert "DEFAULT_PASSWORD" not in fuente
    assert "getpass.getpass" in fuente


def test_REQ_AUTHN_011_2_bootstrap_no_repetible(
    entorno: dict[str, Any], pa: dict[str, Any]
) -> None:
    """AC-AUTHN-011.2: el bootstrap no se repite, no crea identidad y
    registra el intento."""
    with pytest.raises(CliError):
        create_platform_admin(
            login="pa.otro",
            display_name="Otro PA",
            control_url=entorno["control_url"],
            io=CliIO(
                prompt=_must_not_prompt,
                prompt_secret=_must_not_prompt,
                write=lambda _line: None,
            ),
            os_user="operador-t12",
        )
    assert _sql(
        entorno["control_url"],
        "SELECT count(*) FROM accounts WHERE role = 'PA'",
    ) == [(1,)]
    assert _sql(
        entorno["control_url"],
        "SELECT count(*) FROM accounts WHERE lower(login) = 'pa.otro'",
    ) == [(0,)]
    auditoria = _audit_rows(
        entorno["control_url"], "create-platform-admin"
    )
    denegados = [
        row for row in auditoria if row[1] == "denied"
    ]
    assert any(
        row[0] == "operador-t12"
        and row[2] == "pa.otro"
        and '"reason": "platform_admin_exists"' in row[3]
        for row in denegados
    )


def test_REQ_AUTHN_011_1_y_014_2_credenciales_pa_y_recuperacion(
    entorno: dict[str, Any], pa: dict[str, Any]
) -> None:
    """AC-AUTHN-011.1 (credenciales TOTP/Argon2id sin exposición) y
    AC-AUTHN-014.2 (revocación de sesiones, re-enrollment y auditoría)."""
    cuenta = _account(entorno["control_url"], _PA_LOGIN)
    assert cuenta["role"] == "PA"
    assert cuenta["organization_id"] is None
    assert cuenta["active"] is True
    assert verify_password(pa["password"], cuenta["password_hash"])
    assert cuenta["totp_secret_enc"] != pa["secret"]
    assert _decrypt(cuenta["totp_secret_enc"]) == pa["secret"]
    assert cuenta["totp_last_step"] is not None
    assert sum(line.count(pa["secret"]) for line in pa["outputs"]) == 1

    auditoria_creacion = _audit_rows(
        entorno["control_url"], "create-platform-admin"
    )
    assert any(
        row[0] == "operador-t12"
        and row[1] == "success"
        and row[2] == _PA_LOGIN
        for row in auditoria_creacion
    )
    _assert_sin_secretos(
        auditoria_creacion, pa["password"], pa["secret"]
    )

    _sql(
        entorno["control_url"],
        "INSERT INTO sessions "
        "(token_hash, account_id, csrf_hash, persistent, expires_at) "
        "VALUES (%s, %s, %s, false, now() + interval '1 hour')",
        (
            hash_opaque_token("session-t12-antes"),
            cuenta["id"],
            hash_opaque_token("csrf-t12"),
        ),
    )

    now = datetime.now(timezone.utc)
    io_denegado = _io(
        prompts=("otro-login",),
        secrets=(_NEW_PA_PASSWORD, _NEW_PA_PASSWORD, _code(
            _NEW_PA_SECRET, now
        )),
    )
    with pytest.raises(CliError):
        recover_admin(
            login=_PA_LOGIN,
            control_url=entorno["control_url"],
            io=io_denegado,
            os_user="operador-t12",
            now=now,
            totp_secret_factory=lambda: _NEW_PA_SECRET,
        )
    assert _sql(
        entorno["control_url"],
        "SELECT count(*) FROM sessions WHERE token_hash = %s "
        "AND revoked_at IS NULL",
        (hash_opaque_token("session-t12-antes"),),
    ) == [(1,)]
    sin_cambios = _account(entorno["control_url"], _PA_LOGIN)
    assert verify_password(pa["password"], sin_cambios["password_hash"])
    assert _decrypt(sin_cambios["totp_secret_enc"]) == pa["secret"]
    denegados = [
        row
        for row in _audit_rows(entorno["control_url"], "recover-admin")
        if row[1] == "denied"
    ]
    assert any(
        row[0] == "operador-t12"
        and row[2] == _PA_LOGIN
        and '"reason": "authorization_failed"' in row[3]
        for row in denegados
    )

    outputs: list[str] = []
    recuperado = recover_admin(
        login=_PA_LOGIN,
        control_url=entorno["control_url"],
        io=_io(
            prompts=(_PA_LOGIN,),
            secrets=(
                _NEW_PA_PASSWORD,
                _NEW_PA_PASSWORD,
                _code(_NEW_PA_SECRET, now),
            ),
            outputs=outputs,
        ),
        os_user="operador-t12",
        now=now,
        totp_secret_factory=lambda: _NEW_PA_SECRET,
    )
    assert recuperado.revoked_sessions == 1
    assert sum(line.count(_NEW_PA_SECRET) for line in outputs) == 1
    assert _sql(
        entorno["control_url"],
        "SELECT count(*) FROM sessions WHERE token_hash = %s "
        "AND revoked_at IS NOT NULL",
        (hash_opaque_token("session-t12-antes"),),
    ) == [(1,)]

    nueva = _account(entorno["control_url"], _PA_LOGIN)
    assert verify_password(_NEW_PA_PASSWORD, nueva["password_hash"])
    assert not verify_password(pa["password"], nueva["password_hash"])
    assert _decrypt(nueva["totp_secret_enc"]) == _NEW_PA_SECRET
    assert nueva["totp_secret_enc"] != pa["secret"]
    assert nueva["active"] is True

    auditoria = _audit_rows(entorno["control_url"], "recover-admin")
    assert any(
        row[0] == "operador-t12"
        and row[1] == "success"
        and row[2] == _PA_LOGIN
        and '"revoked_sessions": 1' in row[3]
        for row in auditoria
    )
    _assert_sin_secretos(
        auditoria,
        pa["password"],
        pa["secret"],
        _NEW_PA_PASSWORD,
        _NEW_PA_SECRET,
    )


def test_recover_admin_acepta_totp_vigente_inmediato(
    entorno_reloj: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Caso A: un código vigente se acepta en la recuperación inmediata."""
    control_url = entorno_reloj["control_url"]
    login = entorno_reloj["login"]
    antes = _account(control_url, login)
    _insertar_sesion(control_url, antes["id"], "clock-inmediato")

    confirmacion = datetime.now(timezone.utc).replace(microsecond=0)
    _parchear_reloj(monkeypatch, {"now": confirmacion})
    password = _CLOCK_PASSWORD_1
    secret = _CLOCK_SECRET_1

    resultado = recover_admin(
        login=login,
        control_url=control_url,
        io=_io(
            prompts=(login,),
            secrets=(password, password, _code(secret, confirmacion)),
        ),
        os_user="operador-t12",
        now=None,
        totp_secret_factory=lambda: secret,
    )

    assert resultado.account_id == antes["id"]
    assert resultado.revoked_sessions >= 1
    despues = _account(control_url, login)
    assert despues["id"] == antes["id"]
    assert despues["role"] == "PA"
    assert despues["organization_id"] is None
    assert despues["active"] is True
    assert verify_password(password, despues["password_hash"])
    assert _decrypt(despues["totp_secret_enc"]) == secret
    assert despues["totp_last_step"] == int(
        confirmacion.timestamp()
    ) // 30
    assert _sesion_revocada(control_url, "clock-inmediato")

    auditoria = _audit_rows(control_url, "recover-admin")
    assert any(
        row[0] == "operador-t12"
        and row[1] == "success"
        and row[2] == login
        for row in auditoria
    )


def test_recover_admin_acepta_totp_tras_demora(
    entorno_reloj: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Caso B: acepta un código vigente para el momento real de confirmación
    aunque el operador tarde varios minutos en configurar el autenticador."""
    control_url = entorno_reloj["control_url"]
    login = entorno_reloj["login"]
    antes = _account(control_url, login)
    _insertar_sesion(control_url, antes["id"], "clock-demora")

    inicio = datetime.now(timezone.utc).replace(microsecond=0)
    confirmacion = inicio + timedelta(minutes=3)
    clock = {"now": inicio}
    _parchear_reloj(monkeypatch, clock)
    password = _CLOCK_PASSWORD_2
    secret = _CLOCK_SECRET_2
    secretos = iter((password, password))

    def prompt_secret(_prompt: str) -> str:
        try:
            return next(secretos)
        except StopIteration:
            clock["now"] = confirmacion
            return _code(secret, confirmacion)

    resultado = recover_admin(
        login=login,
        control_url=control_url,
        io=CliIO(
            prompt=lambda _prompt: login,
            prompt_secret=prompt_secret,
            write=lambda _line: None,
        ),
        os_user="operador-t12",
        now=None,
        totp_secret_factory=lambda: secret,
    )

    assert resultado.account_id == antes["id"]
    assert resultado.revoked_sessions >= 1
    despues = _account(control_url, login)
    assert verify_password(password, despues["password_hash"])
    assert _decrypt(despues["totp_secret_enc"]) == secret
    assert despues["active"] is True
    assert despues["totp_last_step"] == int(
        confirmacion.timestamp()
    ) // 30
    assert _sesion_revocada(control_url, "clock-demora")


def test_recover_admin_rechaza_totp_caducado(
    entorno_reloj: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Caso C: un código fuera de la ventana se rechaza sin cambios."""
    control_url = entorno_reloj["control_url"]
    login = entorno_reloj["login"]
    antes = _account(control_url, login)
    _insertar_sesion(control_url, antes["id"], "clock-caducado")

    confirmacion = datetime.now(timezone.utc).replace(microsecond=0)
    _parchear_reloj(monkeypatch, {"now": confirmacion})
    password = _CLOCK_PASSWORD_3
    secret = _CLOCK_SECRET_3
    codigo_caducado = _code(secret, confirmacion + timedelta(seconds=90))

    with pytest.raises(CliError):
        recover_admin(
            login=login,
            control_url=control_url,
            io=_io(
                prompts=(login,),
                secrets=(password, password, codigo_caducado),
            ),
            os_user="operador-t12",
            now=None,
            totp_secret_factory=lambda: secret,
        )

    despues = _account(control_url, login)
    for campo in (
        "id",
        "role",
        "organization_id",
        "active",
        "password_hash",
        "totp_secret_enc",
        "totp_last_step",
    ):
        assert despues[campo] == antes[campo]
    assert not _sesion_revocada(control_url, "clock-caducado")

    auditoria = _audit_rows(control_url, "recover-admin")
    assert any(
        row[0] == "operador-t12"
        and row[1] == "denied"
        and row[2] == login
        and '"reason": "invalid_input"' in row[3]
        for row in auditoria
    )


def test_recover_admin_rechaza_password_corta(
    entorno_reloj: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Caso D: la política de contraseña sigue vigente y no hay cambios."""
    control_url = entorno_reloj["control_url"]
    login = entorno_reloj["login"]
    antes = _account(control_url, login)
    _insertar_sesion(control_url, antes["id"], "clock-password")

    confirmacion = datetime.now(timezone.utc).replace(microsecond=0)
    _parchear_reloj(monkeypatch, {"now": confirmacion})

    with pytest.raises(CliError):
        recover_admin(
            login=login,
            control_url=control_url,
            io=_io(prompts=(login,), secrets=("corta", "corta")),
            os_user="operador-t12",
            now=None,
            totp_secret_factory=lambda: _CLOCK_SECRET_1,
        )

    despues = _account(control_url, login)
    for campo in (
        "id",
        "role",
        "organization_id",
        "active",
        "password_hash",
        "totp_secret_enc",
        "totp_last_step",
    ):
        assert despues[campo] == antes[campo]
    assert not _sesion_revocada(control_url, "clock-password")

    auditoria = _audit_rows(control_url, "recover-admin")
    assert any(
        row[0] == "operador-t12"
        and row[1] == "denied"
        and row[2] == login
        and '"reason": "invalid_input"' in row[3]
        for row in auditoria
    )


def test_enroll_totp_preserva_now_inyectado_y_rechaza_codigo_incorrecto() -> None:
    """Caso E: el reloj inyectado sigue siendo determinista y los códigos
    incorrectos se rechazan sin alterar el contrato."""
    fixed = datetime.now(timezone.utc).replace(microsecond=0)
    secret = _CLOCK_SECRET_4
    salida: list[str] = []

    secret_enc, paso = _enroll_totp(
        _io(secrets=(_code(secret, fixed),), outputs=salida),
        "oa.reloj",
        now=fixed,
        secret_factory=lambda: secret,
    )

    assert paso == int(fixed.timestamp()) // 30
    assert _decrypt(secret_enc) == secret
    assert sum(line.count(secret) for line in salida) == 1

    validos = {
        pyotp.TOTP(secret).at(fixed + timedelta(seconds=offset * 30))
        for offset in (-1, 0, 1)
    }
    incorrecto = "000000" if "000000" not in validos else "111111"
    with pytest.raises(CliError):
        _enroll_totp(
            _io(secrets=(incorrecto,)),
            "oa.reloj",
            now=fixed,
            secret_factory=lambda: secret,
        )


def test_REQ_PROV_011_3_y_4_activacion_y_no_sobrescritura(
    entorno: dict[str, Any], tenant_pendiente: dict[str, Any]
) -> None:
    """AC-PROV-011.1/.3/.4: OA pendiente sin credenciales, activación CLI
    con TOTP confirmado y rechazo de una segunda activación."""
    control_url = entorno["control_url"]
    org = _org(control_url, _TENANT_SLUG)
    pendiente = _oa(control_url, org["id"])
    assert org["state"] == "PENDING_ADMIN_ACTIVATION"
    assert pendiente["active"] is False
    assert pendiente["password_hash"] is None
    assert pendiente["totp_secret_enc"] is None
    assert pendiente["totp_last_step"] is None

    now = datetime.now(timezone.utc)
    codigo_ajeno = _code("MFRGGZDFMZTWQ2LK", now)
    with pytest.raises(CliError):
        activate_org_admin(
            tenant=_TENANT_SLUG,
            control_url=control_url,
            io=_io(
                secrets=(
                    _OA_PASSWORD,
                    _OA_PASSWORD,
                    codigo_ajeno,
                )
            ),
            os_user="operador-t12",
            now=now,
            totp_secret_factory=lambda: _OA_SECRET,
        )
    assert _org(control_url, _TENANT_SLUG)["state"] == (
        "PENDING_ADMIN_ACTIVATION"
    )
    sin_cambios = _oa(control_url, org["id"])
    assert sin_cambios["active"] is False
    assert sin_cambios["password_hash"] is None
    assert sin_cambios["totp_secret_enc"] is None
    denegados = [
        row
        for row in _audit_rows(control_url, "activate-org-admin")
        if row[1] == "denied"
    ]
    assert any(
        row[0] == "operador-t12"
        and row[2] == pendiente["login"]
        and '"reason": "invalid_input"' in row[3]
        for row in denegados
    )

    outputs: list[str] = []
    activado = activate_org_admin(
        tenant=_TENANT_SLUG,
        control_url=control_url,
        io=_io(
            secrets=(
                _OA_PASSWORD,
                _OA_PASSWORD,
                _code(_OA_SECRET, now),
            ),
            outputs=outputs,
        ),
        os_user="operador-t12",
        now=now,
        totp_secret_factory=lambda: _OA_SECRET,
    )
    assert activado.tenant_state == "ACTIVE"
    assert activado.login == _TENANT_OA_LOGIN
    assert _org(control_url, _TENANT_SLUG)["state"] == "ACTIVE"
    activa = _oa(control_url, org["id"])
    assert activa["active"] is True
    assert verify_password(_OA_PASSWORD, activa["password_hash"])
    assert _decrypt(activa["totp_secret_enc"]) == _OA_SECRET
    assert activa["totp_last_step"] is not None
    assert sum(line.count(_OA_SECRET) for line in outputs) == 1

    auditoria = _audit_rows(control_url, "activate-org-admin")
    assert any(
        row[0] == "operador-t12"
        and row[1] == "success"
        and row[2] == _TENANT_OA_LOGIN
        and '"tenant_state": "ACTIVE"' in row[3]
        for row in auditoria
    )
    _assert_sin_secretos(
        auditoria, _OA_PASSWORD, _OA_SECRET
    )

    with pytest.raises(CliError):
        activate_org_admin(
            tenant=_TENANT_SLUG,
            control_url=control_url,
            io=_io(
                secrets=(
                    "OtraPassword-T12!",
                    "OtraPassword-T12!",
                    _code(_NEW_PA_SECRET, now),
                )
            ),
            os_user="operador-t12",
            now=now,
            totp_secret_factory=lambda: _NEW_PA_SECRET,
        )
    final = _oa(control_url, org["id"])
    assert verify_password(_OA_PASSWORD, final["password_hash"])
    assert _decrypt(final["totp_secret_enc"]) == _OA_SECRET
    assert _org(control_url, _TENANT_SLUG)["state"] == "ACTIVE"
    denegados = [
        row
        for row in _audit_rows(control_url, "activate-org-admin")
        if row[1] == "denied"
    ]
    assert any(
        row[0] == "operador-t12"
        and row[2] == _TENANT_OA_LOGIN
        and '"reason": "tenant_not_pending"' in row[3]
        for row in denegados
    )


def test_REQ_AUTHN_014_3_sin_ruta_web_ni_credenciales_demo(
    entorno: dict[str, Any],
) -> None:
    """AC-AUTHN-014.3 / AC-PROV-011.2: el CLI no se importa desde la app
    web, no existe ruta de activación/recuperación y el TOTP es offline."""
    import app.main as main_module

    rutas = {
        str(getattr(route, "path", "")).lower()
        for route in main_module.app.routes
    }
    for prohibido in (
        "provision",
        "activate",
        "recover",
        "bootstrap",
    ):
        assert not any(
            prohibido in ruta for ruta in rutas
        ), (prohibido, rutas)

    assert main_module.__file__ is not None
    fuente_main = Path(main_module.__file__).read_text(encoding="utf-8")
    assert "provisioning.cli" not in fuente_main
    assert "activate_org_admin" not in fuente_main
    assert "recover_admin" not in fuente_main

    cli_module = __import__(
        "app.provisioning.cli", fromlist=["__file__"]
    )
    assert cli_module.__file__ is not None
    fuente_cli = Path(cli_module.__file__).read_text(encoding="utf-8")
    for red in ("httpx", "requests", "urllib.request", "aiohttp"):
        assert f"import {red}" not in fuente_cli
        assert f"from {red}" not in fuente_cli
    assert "Demo123!" not in fuente_cli
    assert entorno["accounts_initial"] == 0
