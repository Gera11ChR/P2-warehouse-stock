"""CLI local de bootstrap, activación y recuperación administrativa (T12).

Implementa REQ-AUTHN-011 (bootstrap del primer Administrador de
Plataforma), REQ-PROV-011 (activación del primer Administrador de
Organización), REQ-AUTHN-014 (recuperación excepcional) y REQ-AUTHN-009
(TOTP offline), siempre fuera de las rutas que atienden peticiones.

Reglas de seguridad:

* la contraseña se lee con `getpass` (entrada oculta) y nunca se registra;
* el secreto TOTP se muestra una sola vez durante el enrollment y solo se
  persiste cifrado con la lista MultiFernet configurada;
* cada comando audita el usuario del sistema operativo y el objetivo en
  `security_audit`; los intentos rechazados también se auditan;
* la recuperación exige una autorización local escribiendo el login
  objetivo, revoca todas las sesiones e invalida las credenciales previas;
* no existe contraseña por defecto, cuenta demo ni credencial embebida.

Uso: ``python -m app.provisioning <comando>``.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, NoReturn, Sequence

import psycopg
from psycopg import sql
from sqlalchemy.engine import make_url

from app.auth.passwords import hash_password, validate_password_policy
from app.auth.permissions import ADMIN_ROLES
from app.auth.totp import (
    encrypt_totp_secret,
    new_totp_secret,
    verify_totp_code,
)
from app.config import CONTROL_DATABASE_URL
from app.control.audit import SecurityEventKind, write_security_event_sync
from app.provisioning.adopt import (
    ActorReconciliationHalt,
    AdoptionRequest,
    CutoverVerificationFailed,
    adopt_tenant,
    load_policy,
    load_rehearsal_targets,
)
from app.provisioning.production_target import load_production_targets
from app.provisioning.migrate import run_migrations
from app.provisioning.runner import RunnerReport, run_pending_requests
from app.provisioning.service import (
    DEFAULT_CONTROL_RUNTIME_ROLE,
    TenantProvisioningRequest,
    TenantProvisioningResult,
    provision_tenant,
)

BACKEND_DIR = Path(__file__).resolve().parents[2]
EXPECTED_CONTROL_REVISION = "0002"
_DB_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,62}$")
_ROLE_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,62}$")
_SLUG_RE = re.compile(r"^[a-z][a-z0-9_]{0,48}$")
_CONNECTION_RE = re.compile(
    r"postgres(?:ql)?(?:\+psycopg)?://[^\s'\"]+"
)

_DENIAL_MESSAGES = {
    "platform_admin_exists": (
        "ya existe un Administrador de Plataforma; el bootstrap no puede "
        "repetirse sin autorización"
    ),
    "login_exists": "el login ya está registrado",
    "tenant_not_found": "la organización no existe",
    "tenant_not_pending": (
        "la organización no está en PENDING_ADMIN_ACTIVATION"
    ),
    "first_oa_missing": (
        "no existe exactamente un primer Administrador de Organización"
    ),
    "already_activated": (
        "el primer Administrador de Organización ya fue activado; "
        "no se sobrescriben credenciales"
    ),
    "admin_not_found": (
        "la cuenta no existe o no es un administrador PA/OA"
    ),
    "not_enrolled": (
        "la cuenta no tiene credenciales completas; use la activación CLI"
    ),
    "inactive": "la cuenta no está activa",
    "already_enrolled": "la cuenta ya tiene TOTP configurado; use recover-admin",
    "changed_during_operation": (
        "la cuenta u organización cambió durante la operación; reintente"
    ),
}


class CliError(RuntimeError):
    """Error local del CLI; su mensaje nunca contiene secretos."""


class _Denied(Exception):
    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


@dataclass
class CliIO:
    """Puntos de entrada/salida inyectables para pruebas y operación."""

    prompt: Callable[[str], str] = input
    prompt_secret: Callable[[str], str] = getpass.getpass
    write: Callable[[str], None] = print


@dataclass(frozen=True)
class InitControlResult:
    database: str
    runtime_role: str
    revision: str
    database_created: bool
    role_created: bool


@dataclass(frozen=True)
class AdminAccountResult:
    account_id: str
    login: str
    role: str
    organization_id: str | None
    tenant_state: str | None = None
    revoked_sessions: int = 0


def _native_url(url: str) -> str:
    return (
        make_url(url)
        .set(drivername="postgresql")
        .render_as_string(hide_password=False)
    )


def _sqlalchemy_url(url: str) -> str:
    return (
        make_url(url)
        .set(drivername="postgresql+psycopg")
        .render_as_string(hide_password=False)
    )


def _database_name(url: str) -> str:
    database = make_url(url).database
    if not database or _DB_RE.fullmatch(database) is None:
        raise CliError("la URL de control no indica una base válida")
    return database


def _safe_message(exc: BaseException) -> str:
    return _CONNECTION_RE.sub(
        "postgresql://[REDACTED]", str(exc)
    )[:500]


def _operator(os_user: str | None) -> str:
    return os_user or getpass.getuser()


def _validate_login(login: str) -> str:
    value = login.strip()
    if not value or len(value) > 150 or any(
        character.isspace() for character in value
    ):
        raise CliError(
            "login inválido: no vacío, sin espacios y máximo 150 caracteres"
        )
    return value


def _validate_tenant(tenant: str) -> str:
    value = tenant.strip()
    if _SLUG_RE.fullmatch(value) is None:
        raise CliError("tenant inválido")
    return value


def _audit(
    conn: psycopg.Connection[Any],
    *,
    event: SecurityEventKind,
    actor: str,
    result: str,
    target: str,
    action: str,
    organization_id: str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    payload: dict[str, Any] = {"action": action}
    if details:
        payload.update(details)
    write_security_event_sync(
        conn,
        event=event,
        actor=actor,
        result=result,
        organization_id=organization_id,
        target=target,
        details=payload,
    )


def _audit_denial(
    control_url: str,
    *,
    event: SecurityEventKind,
    actor: str,
    target: str,
    action: str,
    reason: str,
    organization_id: str | None = None,
) -> None:
    with psycopg.connect(
        _native_url(control_url), autocommit=True
    ) as conn:
        _audit(
            conn,
            event=event,
            actor=actor,
            result="denied",
            target=target,
            action=action,
            organization_id=organization_id,
            details={"reason": reason},
        )


def _deny(
    control_url: str,
    *,
    event: SecurityEventKind,
    actor: str,
    target: str,
    action: str,
    reason: str,
    organization_id: str | None = None,
) -> NoReturn:
    _audit_denial(
        control_url,
        event=event,
        actor=actor,
        target=target,
        action=action,
        reason=reason,
        organization_id=organization_id,
    )
    raise CliError(_DENIAL_MESSAGES.get(reason, "operación rechazada"))


def _read_password(io: CliIO) -> str:
    first = io.prompt_secret("Contraseña: ")
    second = io.prompt_secret("Repita la contraseña: ")
    if first != second:
        raise CliError("las contraseñas no coinciden")
    try:
        validate_password_policy(first)
    except ValueError as exc:
        raise CliError(str(exc)) from None
    return first


def _enroll_totp(
    io: CliIO,
    login: str,
    *,
    now: datetime | None,
    secret_factory: Callable[[], str],
) -> tuple[str, int]:
    secret = secret_factory()
    io.write(
        "Secreto TOTP (se muestra una sola vez): " + secret
    )
    code = io.prompt_secret(
        f"Código TOTP de confirmación para {login}: "
    )
    step = verify_totp_code(secret, code.strip(), now=now)
    if step is None:
        raise CliError(
            "código TOTP inválido; no se aplicó ningún cambio"
        )
    return encrypt_totp_secret(secret), step


def _platform_admin_exists(conn: psycopg.Connection[Any]) -> bool:
    row = conn.execute(
        "SELECT count(*) FROM accounts WHERE role = 'PA'"
    ).fetchone()
    return bool(row and int(row[0]) > 0)


def _login_exists(
    conn: psycopg.Connection[Any], login: str
) -> bool:
    row = conn.execute(
        "SELECT 1 FROM accounts WHERE lower(login) = lower(%s)",
        (login,),
    ).fetchone()
    return row is not None


def _ensure_control_role(
    admin: psycopg.Connection[Any], role: str
) -> bool:
    if _ROLE_RE.fullmatch(role) is None:
        raise CliError("rol de runtime de control inválido")
    row = admin.execute(
        "SELECT rolsuper, rolcreatedb, rolcreaterole, rolreplication, "
        "rolbypassrls FROM pg_roles WHERE rolname = %s",
        (role,),
    ).fetchone()
    if row is None:
        admin.execute(
            sql.SQL(
                "CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB "
                "NOCREATEROLE NOREPLICATION NOBYPASSRLS"
            ).format(sql.Identifier(role))
        )
        return True
    if any(bool(value) for value in row):
        raise CliError(
            f"el rol de control {role!r} ya existe con atributos "
            "privilegiados; no se degrada automáticamente"
        )
    return False


def _run_control_migrations(
    control_url: str,
    runtime_role: str,
    *,
    timeout_seconds: int,
) -> str:
    env = {key: value for key, value in os.environ.items()}
    env["P2_CONTROL_DATABASE_URL"] = _sqlalchemy_url(control_url)
    env["P2_CONTROL_RUNTIME_ROLE"] = runtime_role
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "alembic",
            "-c",
            "alembic_control.ini",
            "upgrade",
            "head",
        ],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout_seconds,
    )
    if result.returncode != 0:
        lines = (result.stderr or result.stdout).strip().splitlines()
        last = lines[-1] if lines else "sin detalle"
        raise RuntimeError(
            "la cadena de control falló: "
            + _CONNECTION_RE.sub("postgresql://[REDACTED]", last)[:300]
        )
    with psycopg.connect(
        _native_url(control_url), autocommit=True
    ) as conn:
        row = conn.execute(
            "SELECT version_num FROM alembic_version"
        ).fetchone()
    revision = str(row[0]) if row is not None else ""
    if revision != EXPECTED_CONTROL_REVISION:
        raise RuntimeError(
            f"revisión de control {revision!r} distinta de "
            f"{EXPECTED_CONTROL_REVISION!r}"
        )
    return revision


def _grant_control_runtime_access(
    conn: psycopg.Connection[Any], role: str, database: str,
) -> None:
    """ACL mínima de autenticación/routing y del prerrequisito T21A.

    Enrollment/recovery CLI y runner no reciben nuevas escrituras. Cuentas/
    permisos no reciben DML directo: usan el gate firmado instalado al final.
    No hay grants sobre secuencias: el writer
    usa el DEFAULT IDENTITY de security_audit, no nextval/setval explícito.
    El llamador confirma grants y evidencia de bootstrap juntos.
    """
    runtime = sql.Identifier(role)
    conn.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
        sql.Identifier(database), runtime,
    ))
    conn.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(runtime))
    statements = (
        "GRANT SELECT (id, slug, display_name, db_name, db_host, db_port, "
        "runtime_role, state, failed_step, created_at, updated_at) "
        "ON TABLE public.organizations TO {}",
        "GRANT UPDATE (state, updated_at) ON TABLE public.organizations TO {}",
        "GRANT SELECT (id, login, display_name, role, organization_id, active, "
        "password_hash, totp_secret_enc, totp_last_step) ON TABLE public.accounts TO {}",
        "GRANT UPDATE (password_hash, updated_at, totp_last_step) "
        "ON TABLE public.accounts TO {}",
        "GRANT SELECT (account_id, permission) ON TABLE public.account_permissions TO {}",
        "GRANT SELECT (token_hash, account_id, csrf_hash, persistent, created_at, "
        "last_seen_at, expires_at, revoked_at, elevated_until, totp_failures, mfa_pending) "
        "ON TABLE public.sessions TO {}",
        "GRANT INSERT (token_hash, account_id, csrf_hash, persistent, created_at, "
        "last_seen_at, expires_at, mfa_pending) ON TABLE public.sessions TO {}",
        "GRANT UPDATE (last_seen_at, csrf_hash, revoked_at, elevated_until, totp_failures) "
        "ON TABLE public.sessions TO {}",
        "GRANT SELECT (id, slug, display_name, first_oa_login, first_oa_name, "
        "requested_by, status, result, created_at, updated_at) "
        "ON TABLE public.provisioning_requests TO {}",
        "GRANT INSERT (slug, display_name, first_oa_login, first_oa_name, requested_by, status) "
        "ON TABLE public.provisioning_requests TO {}",
        "GRANT INSERT, SELECT ON TABLE public.security_audit TO {}",
        "REVOKE UPDATE, DELETE, TRUNCATE ON TABLE public.security_audit FROM {}",
    )
    for statement in statements:
        conn.execute(sql.SQL(statement).format(runtime))
    from app.provisioning.account_admin import install_account_admin

    install_account_admin(conn, role)


def init_control(
    *,
    admin_url: str,
    control_url: str | None = None,
    control_runtime_role: str = DEFAULT_CONTROL_RUNTIME_ROLE,
    os_user: str | None = None,
    timeout_seconds: int = 600,
) -> InitControlResult:
    """Crea/migra la base de control y el rol runtime de control.

    ``admin_url`` debe apuntar a una base de mantenimiento con permiso de
    crear bases/roles. La operación es idempotente y no elimina nada.
    """
    target = control_url or CONTROL_DATABASE_URL
    database = _database_name(target)
    operator = _operator(os_user)
    role_created = False
    database_created = False

    with psycopg.connect(
        _native_url(admin_url), autocommit=True
    ) as admin:
        row = admin.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s",
            (database,),
        ).fetchone()
        if row is None:
            admin.execute(
                sql.SQL(
                    "CREATE DATABASE {} TEMPLATE template0"
                ).format(sql.Identifier(database))
            )
            database_created = True
        role_created = _ensure_control_role(
            admin, control_runtime_role
        )

    try:
        revision = _run_control_migrations(
            target,
            control_runtime_role,
            timeout_seconds=timeout_seconds,
        )
    except Exception as exc:
        try:
            with psycopg.connect(
                _native_url(target), autocommit=True
            ) as conn:
                _audit(
                    conn,
                    event=SecurityEventKind.PROVISIONING,
                    actor=operator,
                    result="failed",
                    target=database,
                    action="init-control",
                    details={"error_type": type(exc).__name__},
                )
        except Exception:
            pass
        raise CliError(_safe_message(exc)) from exc

    with psycopg.connect(_native_url(target)) as conn:
        # Idempotente para instalaciones nuevas y bases ya migradas. Las
        # ACL y la auditoría de éxito se confirman en la misma transacción.
        conn.execute(
            "REVOKE ALL ON security_audit FROM PUBLIC"
        )
        _grant_control_runtime_access(conn, control_runtime_role, database)
        _audit(
            conn,
            event=SecurityEventKind.PROVISIONING,
            actor=operator,
            result="success",
            target=database,
            action="init-control",
            details={
                "revision": revision,
                "runtime_role": control_runtime_role,
                "database_created": database_created,
                "role_created": role_created,
            },
        )
    return InitControlResult(
        database=database,
        runtime_role=control_runtime_role,
        revision=revision,
        database_created=database_created,
        role_created=role_created,
    )


def create_platform_admin(
    *,
    login: str,
    display_name: str | None = None,
    control_url: str | None = None,
    io: CliIO | None = None,
    os_user: str | None = None,
    now: datetime | None = None,
    totp_secret_factory: Callable[[], str] | None = None,
) -> AdminAccountResult:
    """Crea el primer Administrador de Plataforma (no repetible)."""
    target = control_url or CONTROL_DATABASE_URL
    operator = _operator(os_user)
    stream = io or CliIO()
    current = now or datetime.now(timezone.utc)
    factory = totp_secret_factory or new_totp_secret
    login_clean = _validate_login(login)
    display = (display_name or "").strip()
    if not display:
        display = stream.prompt(
            "Nombre visible del Administrador de Plataforma: "
        ).strip()
    if not display:
        raise CliError("el nombre visible no puede estar vacío")

    with psycopg.connect(
        _native_url(target), autocommit=True
    ) as conn:
        if _platform_admin_exists(conn):
            _deny(
                target,
                event=SecurityEventKind.IDENTITY,
                actor=operator,
                target=login_clean,
                action="create-platform-admin",
                reason="platform_admin_exists",
            )
        if _login_exists(conn, login_clean):
            _deny(
                target,
                event=SecurityEventKind.IDENTITY,
                actor=operator,
                target=login_clean,
                action="create-platform-admin",
                reason="login_exists",
            )

    try:
        password = _read_password(stream)
        secret_enc, step = _enroll_totp(
            stream,
            login_clean,
            now=current,
            secret_factory=factory,
        )
    except CliError:
        _audit_denial(
            target,
            event=SecurityEventKind.IDENTITY,
            actor=operator,
            target=login_clean,
            action="create-platform-admin",
            reason="invalid_input",
        )
        raise

    try:
        with psycopg.connect(_native_url(target)) as conn:
            with conn.transaction():
                conn.execute(
                    "SELECT pg_advisory_xact_lock(hashtext(%s))",
                    ("p2:create-platform-admin",),
                )
                if _platform_admin_exists(conn):
                    raise _Denied("platform_admin_exists")
                if _login_exists(conn, login_clean):
                    raise _Denied("login_exists")
                inserted = conn.execute(
                    "INSERT INTO accounts "
                    "(login, display_name, role, organization_id, active, "
                    "password_hash, totp_secret_enc, totp_last_step) "
                    "VALUES (%s, %s, 'PA', NULL, true, %s, %s, %s) "
                    "RETURNING id::text",
                    (
                        login_clean,
                        display,
                        hash_password(password),
                        secret_enc,
                        step,
                    ),
                ).fetchone()
                if inserted is None:
                    raise RuntimeError(
                        "no se pudo crear el Administrador de Plataforma"
                    )
                account_id = str(inserted[0])
                _audit(
                    conn,
                    event=SecurityEventKind.IDENTITY,
                    actor=operator,
                    result="success",
                    target=login_clean,
                    action="create-platform-admin",
                    details={"role": "PA", "totp_enrolled": True},
                )
    except _Denied as exc:
        _deny(
            target,
            event=SecurityEventKind.IDENTITY,
            actor=operator,
            target=login_clean,
            action="create-platform-admin",
            reason=exc.reason,
        )
    except psycopg.errors.UniqueViolation:
        _deny(
            target,
            event=SecurityEventKind.IDENTITY,
            actor=operator,
            target=login_clean,
            action="create-platform-admin",
            reason="login_exists",
        )

    return AdminAccountResult(
        account_id=account_id,
        login=login_clean,
        role="PA",
        organization_id=None,
    )


def activate_org_admin(
    *,
    tenant: str,
    control_url: str | None = None,
    io: CliIO | None = None,
    os_user: str | None = None,
    now: datetime | None = None,
    totp_secret_factory: Callable[[], str] | None = None,
) -> AdminAccountResult:
    """Activa el primer OA pendiente y deja la organización ACTIVE."""
    target = control_url or CONTROL_DATABASE_URL
    operator = _operator(os_user)
    stream = io or CliIO()
    current = now or datetime.now(timezone.utc)
    factory = totp_secret_factory or new_totp_secret
    tenant_clean = _validate_tenant(tenant)

    with psycopg.connect(
        _native_url(target), autocommit=True
    ) as conn:
        org = conn.execute(
            "SELECT id::text, state FROM organizations WHERE slug = %s",
            (tenant_clean,),
        ).fetchone()
        if org is None:
            _deny(
                target,
                event=SecurityEventKind.IDENTITY,
                actor=operator,
                target=tenant_clean,
                action="activate-org-admin",
                reason="tenant_not_found",
            )
        org_id = str(org[0])
        accounts = conn.execute(
            "SELECT id::text, login, active, password_hash, "
            "totp_secret_enc, totp_last_step "
            "FROM accounts WHERE organization_id = %s AND role = 'OA' "
            "ORDER BY created_at, id",
            (org_id,),
        ).fetchall()
        if len(accounts) != 1:
            _deny(
                target,
                event=SecurityEventKind.IDENTITY,
                actor=operator,
                target=tenant_clean,
                action="activate-org-admin",
                reason="first_oa_missing",
                organization_id=org_id,
            )
        (
            account_id,
            login,
            active,
            password_hash,
            secret_enc,
            last_step,
        ) = accounts[0]
        login = str(login)
        if str(org[1]) != "PENDING_ADMIN_ACTIVATION":
            _deny(
                target,
                event=SecurityEventKind.IDENTITY,
                actor=operator,
                target=login,
                action="activate-org-admin",
                reason="tenant_not_pending",
                organization_id=org_id,
            )
        if (
            bool(active)
            or password_hash is not None
            or secret_enc is not None
            or last_step is not None
        ):
            _deny(
                target,
                event=SecurityEventKind.IDENTITY,
                actor=operator,
                target=login,
                action="activate-org-admin",
                reason="already_activated",
                organization_id=org_id,
            )

    try:
        password = _read_password(stream)
        nuevo_secret_enc, nuevo_step = _enroll_totp(
            stream,
            login,
            now=current,
            secret_factory=factory,
        )
    except CliError:
        _audit_denial(
            target,
            event=SecurityEventKind.IDENTITY,
            actor=operator,
            target=login,
            action="activate-org-admin",
            reason="invalid_input",
            organization_id=org_id,
        )
        raise

    try:
        with psycopg.connect(_native_url(target)) as conn:
            with conn.transaction():
                org_row = conn.execute(
                    "SELECT id::text, state FROM organizations "
                    "WHERE slug = %s FOR UPDATE",
                    (tenant_clean,),
                ).fetchone()
                if org_row is None or str(org_row[1]) != (
                    "PENDING_ADMIN_ACTIVATION"
                ):
                    raise _Denied("tenant_not_pending")
                org_id = str(org_row[0])
                account_row = conn.execute(
                    "SELECT id::text, login, active, password_hash, "
                    "totp_secret_enc, totp_last_step "
                    "FROM accounts WHERE organization_id = %s "
                    "AND role = 'OA' ORDER BY created_at, id FOR UPDATE",
                    (org_id,),
                ).fetchall()
                if len(account_row) != 1:
                    raise _Denied("first_oa_missing")
                (
                    account_id,
                    login,
                    active,
                    password_hash,
                    secret_enc,
                    last_step,
                ) = account_row[0]
                login = str(login)
                if (
                    bool(active)
                    or password_hash is not None
                    or secret_enc is not None
                    or last_step is not None
                ):
                    raise _Denied("already_activated")
                updated = conn.execute(
                    "UPDATE accounts SET active = true, "
                    "password_hash = %s, totp_secret_enc = %s, "
                    "totp_last_step = %s, updated_at = now() "
                    "WHERE id = %s AND active = false "
                    "AND password_hash IS NULL "
                    "AND totp_secret_enc IS NULL RETURNING id",
                    (
                        hash_password(password),
                        nuevo_secret_enc,
                        nuevo_step,
                        account_id,
                    ),
                ).fetchone()
                if updated is None:
                    raise _Denied("changed_during_operation")
                activated = conn.execute(
                    "UPDATE organizations SET state = 'ACTIVE', "
                    "updated_at = now() WHERE id = %s "
                    "AND state = 'PENDING_ADMIN_ACTIVATION' "
                    "RETURNING state",
                    (org_id,),
                ).fetchone()
                if activated is None:
                    raise _Denied("changed_during_operation")
                _audit(
                    conn,
                    event=SecurityEventKind.IDENTITY,
                    actor=operator,
                    result="success",
                    target=login,
                    action="activate-org-admin",
                    organization_id=org_id,
                    details={
                        "tenant": tenant_clean,
                        "role": "OA",
                        "tenant_state": str(activated[0]),
                        "totp_enrolled": True,
                    },
                )
    except _Denied as exc:
        _deny(
            target,
            event=SecurityEventKind.IDENTITY,
            actor=operator,
            target=login,
            action="activate-org-admin",
            reason=exc.reason,
            organization_id=org_id,
        )

    return AdminAccountResult(
        account_id=str(account_id),
        login=str(login),
        role="OA",
        organization_id=org_id,
        tenant_state="ACTIVE",
    )


def recover_admin(
    *,
    login: str,
    control_url: str | None = None,
    io: CliIO | None = None,
    os_user: str | None = None,
    now: datetime | None = None,
    totp_secret_factory: Callable[[], str] | None = None,
) -> AdminAccountResult:
    """Recupera una cuenta PA/OA: revoca sesiones y reemplaza credenciales."""
    target = control_url or CONTROL_DATABASE_URL
    operator = _operator(os_user)
    stream = io or CliIO()
    factory = totp_secret_factory or new_totp_secret
    login_clean = _validate_login(login)

    with psycopg.connect(
        _native_url(target), autocommit=True
    ) as conn:
        row = conn.execute(
            "SELECT id::text, role, active, password_hash, "
            "totp_secret_enc, organization_id::text "
            "FROM accounts WHERE lower(login) = lower(%s)",
            (login_clean,),
        ).fetchone()
        if row is None or str(row[1]) not in {"PA", "OA"}:
            _deny(
                target,
                event=SecurityEventKind.IDENTITY,
                actor=operator,
                target=login_clean,
                action="recover-admin",
                reason="admin_not_found",
            )
        account_id = str(row[0])
        role = str(row[1])
        organization_id = (
            str(row[5]) if row[5] is not None else None
        )
        if row[3] is None or row[4] is None:
            _deny(
                target,
                event=SecurityEventKind.IDENTITY,
                actor=operator,
                target=login_clean,
                action="recover-admin",
                reason="not_enrolled",
                organization_id=organization_id,
            )

    confirmation = stream.prompt(
        f"Escriba el login {login_clean!r} para autorizar la "
        "recuperación: "
    ).strip()
    if confirmation.lower() != login_clean.lower():
        _deny(
            target,
            event=SecurityEventKind.IDENTITY,
            actor=operator,
            target=login_clean,
            action="recover-admin",
            reason="authorization_failed",
            organization_id=organization_id,
        )

    try:
        password = _read_password(stream)
        secret_enc, step = _enroll_totp(
            stream,
            login_clean,
            now=now,
            secret_factory=factory,
        )
    except CliError:
        _audit_denial(
            target,
            event=SecurityEventKind.IDENTITY,
            actor=operator,
            target=login_clean,
            action="recover-admin",
            reason="invalid_input",
            organization_id=organization_id,
        )
        raise

    try:
        with psycopg.connect(_native_url(target)) as conn:
            with conn.transaction():
                row = conn.execute(
                    "SELECT id::text, role, password_hash, "
                    "totp_secret_enc, organization_id::text "
                    "FROM accounts WHERE lower(login) = lower(%s) "
                    "FOR UPDATE",
                    (login_clean,),
                ).fetchone()
                if row is None or str(row[1]) not in {"PA", "OA"}:
                    raise _Denied("admin_not_found")
                account_id = str(row[0])
                role = str(row[1])
                if row[2] is None or row[3] is None:
                    raise _Denied("not_enrolled")
                organization_id = (
                    str(row[4]) if row[4] is not None else None
                )
                revoked = conn.execute(
                    "UPDATE sessions SET revoked_at = now() "
                    "WHERE account_id = %s AND revoked_at IS NULL",
                    (account_id,),
                ).rowcount
                updated = conn.execute(
                    "UPDATE accounts SET password_hash = %s, "
                    "totp_secret_enc = %s, totp_last_step = %s, "
                    "active = true, updated_at = now() "
                    "WHERE id = %s RETURNING id",
                    (hash_password(password), secret_enc, step, account_id),
                ).fetchone()
                if updated is None:
                    raise _Denied("changed_during_operation")
                _audit(
                    conn,
                    event=SecurityEventKind.IDENTITY,
                    actor=operator,
                    result="success",
                    target=login_clean,
                    action="recover-admin",
                    organization_id=organization_id,
                    details={
                        "role": role,
                        "revoked_sessions": int(revoked),
                        "totp_enrolled": True,
                    },
                )
    except _Denied as exc:
        _deny(
            target,
            event=SecurityEventKind.IDENTITY,
            actor=operator,
            target=login_clean,
            action="recover-admin",
            reason=exc.reason,
            organization_id=organization_id,
        )

    return AdminAccountResult(
        account_id=account_id,
        login=login_clean,
        role=role,
        organization_id=organization_id,
        revoked_sessions=int(revoked),
    )


def enroll_admin_totp(
    *,
    login: str | None = None,
    list_only: bool = False,
    control_url: str | None = None,
    io: CliIO | None = None,
    os_user: str | None = None,
    now: datetime | None = None,
    totp_secret_factory: Callable[[], str] | None = None,
) -> int:
    """Lista o enrola administradores con el esquema de control desde 0001."""
    if list_only == (login is not None):
        raise CliError("indique exactamente una opción: --list o --login")
    target = control_url or CONTROL_DATABASE_URL
    stream = io or CliIO()
    if login is None:
        with psycopg.connect(_native_url(target), autocommit=True) as conn:
            rows = conn.execute(
                "SELECT login, role FROM accounts "
                "WHERE role IN ('PA', 'OA') AND active AND totp_secret_enc IS NULL "
                "ORDER BY role, login"
            ).fetchall()
        for account_login, role in rows:
            stream.write(f"{role} {account_login}")
        return 1 if rows else 0

    login_clean = _validate_login(login)
    operator = _operator(os_user)
    action = "enroll-admin-totp"
    organization_id = None
    try:
        with psycopg.connect(_native_url(target), autocommit=True) as conn:
            row = conn.execute(
                "SELECT id::text, role, active, password_hash IS NOT NULL, "
                "totp_secret_enc IS NOT NULL, organization_id::text "
                "FROM accounts WHERE lower(login) = lower(%s)",
                (login_clean,),
            ).fetchone()
        if row is None or row[1] not in ADMIN_ROLES:
            raise _Denied("admin_not_found")
        account_id, role, active, has_password, has_totp, organization_id = row
        if not active:
            raise _Denied("inactive")
        if has_totp:
            raise _Denied("already_enrolled")
        if not has_password:
            raise _Denied("not_enrolled")

        confirmation = stream.prompt(
            f"Escriba el login {login_clean!r} para autorizar el enrolamiento: "
        ).strip()
        if confirmation.lower() != login_clean.lower():
            raise _Denied("authorization_failed")
        try:
            secret_enc, step = _enroll_totp(
                stream,
                login_clean,
                now=now,
                secret_factory=totp_secret_factory or new_totp_secret,
            )
        except CliError:
            _audit_denial(
                target,
                event=SecurityEventKind.IDENTITY,
                actor=operator,
                target=login_clean,
                action=action,
                reason="invalid_input",
                organization_id=organization_id,
            )
            raise

        with psycopg.connect(_native_url(target)) as conn:
            locked = conn.execute(
                "SELECT id FROM accounts WHERE id = %s "
                "AND lower(login) = lower(%s) AND role = %s "
                "AND organization_id IS NOT DISTINCT FROM %s::uuid "
                "AND active AND password_hash IS NOT NULL "
                "AND totp_secret_enc IS NULL FOR UPDATE",
                (account_id, login_clean, role, organization_id),
            ).fetchone()
            if locked is None:
                raise _Denied("changed_during_operation")
            revoked = conn.execute(
                "UPDATE sessions SET revoked_at = now() "
                "WHERE account_id = %s AND revoked_at IS NULL",
                (account_id,),
            ).rowcount
            updated = conn.execute(
                "UPDATE accounts SET totp_secret_enc = %s, totp_last_step = %s, "
                "updated_at = now() WHERE id = %s AND totp_secret_enc IS NULL",
                (secret_enc, step, account_id),
            ).rowcount
            if updated != 1:
                raise _Denied("changed_during_operation")
            _audit(
                conn,
                event=SecurityEventKind.IDENTITY,
                actor=operator,
                result="success",
                target=login_clean,
                action=action,
                organization_id=organization_id,
                details={
                    "role": role,
                    "revoked_sessions": revoked,
                    "totp_enrolled": True,
                },
            )
    except _Denied as exc:
        _deny(
            target,
            event=SecurityEventKind.IDENTITY,
            actor=operator,
            target=login_clean,
            action=action,
            reason=exc.reason,
            organization_id=organization_id,
        )
    except psycopg.Error:
        raise CliError(
            "falló el acceso a la base de control durante el enrolamiento"
        ) from None

    stream.write(
        f"TOTP configurado para {login_clean}; sesiones revocadas: {revoked}"
    )
    return 0


def provision_tenant_cli(
    *,
    admin_url: str,
    slug: str,
    display_name: str,
    first_oa_login: str,
    first_oa_name: str,
    control_url: str | None = None,
    control_runtime_role: str = DEFAULT_CONTROL_RUNTIME_ROLE,
    os_user: str | None = None,
) -> TenantProvisioningResult:
    """Ejecuta el servicio compartido desde el CLI local."""
    return provision_tenant(
        TenantProvisioningRequest(
            slug=slug,
            display_name=display_name,
            first_oa_login=first_oa_login,
            first_oa_name=first_oa_name,
            requested_by=_operator(os_user),
        ),
        admin_url=admin_url,
        control_url=control_url,
        control_runtime_role=control_runtime_role,
    )


def run_requests_cli(
    *,
    admin_url: str,
    control_url: str | None = None,
    limit: int = 10,
    os_user: str | None = None,
) -> RunnerReport:
    """Ejecuta las solicitudes PENDING insertadas por el panel."""
    return run_pending_requests(
        admin_url=admin_url,
        control_url=control_url,
        operator=_operator(os_user),
        limit=limit,
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.provisioning",
        description="CLI local de bootstrap, activación y recuperación",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser(
        "init-control", help="crea/migra la base de control"
    )
    init_parser.add_argument(
        "--admin-url",
        default=os.environ.get("P2_ADMIN_DATABASE_URL"),
        help="URL privilegiada a una base de mantenimiento",
    )
    init_parser.add_argument("--control-url")
    init_parser.add_argument(
        "--control-runtime-role",
        default=DEFAULT_CONTROL_RUNTIME_ROLE,
    )

    pa_parser = subparsers.add_parser(
        "create-platform-admin",
        help="bootstrap del primer Administrador de Plataforma",
    )
    pa_parser.add_argument("--login", required=True)
    pa_parser.add_argument("--display-name")
    pa_parser.add_argument("--control-url")

    activation_parser = subparsers.add_parser(
        "activate-org-admin",
        help="activa el primer OA de una organización",
    )
    activation_parser.add_argument("--tenant", required=True)
    activation_parser.add_argument("--control-url")

    recovery_parser = subparsers.add_parser(
        "recover-admin",
        help="recupera una cuenta PA/OA y fuerza re-enrollment",
    )
    recovery_parser.add_argument("--login", required=True)
    recovery_parser.add_argument("--control-url")

    enrollment_parser = subparsers.add_parser(
        "enroll-admin-totp",
        help="lista o enrola cuentas PA/OA sin TOTP",
    )
    enrollment_mode = enrollment_parser.add_mutually_exclusive_group(required=True)
    enrollment_mode.add_argument("--list", action="store_true")
    enrollment_mode.add_argument("--login")
    enrollment_parser.add_argument("--control-url")

    provision_parser = subparsers.add_parser(
        "provision-tenant",
        help="aprovisiona un tenant con el servicio compartido",
    )
    provision_parser.add_argument(
        "--admin-url",
        default=os.environ.get("P2_ADMIN_DATABASE_URL"),
        help="URL privilegiada a una base de mantenimiento",
    )
    provision_parser.add_argument("--control-url")
    provision_parser.add_argument("--slug", required=True)
    provision_parser.add_argument("--display-name", required=True)
    provision_parser.add_argument("--first-oa-login", required=True)
    provision_parser.add_argument("--first-oa-name", required=True)
    provision_parser.add_argument(
        "--control-runtime-role",
        default=DEFAULT_CONTROL_RUNTIME_ROLE,
    )

    adopt_parser = subparsers.add_parser(
        "adopt-tenant",
        help="registra una base existente como tenant y reconcilia actores",
    )
    adopt_parser.add_argument(
        "--admin-url",
        required=True,
        help="URL explícita a la copia aislada (sin fallback de entorno)",
    )
    adopt_parser.add_argument("--control-url", required=True)
    target_group = adopt_parser.add_mutually_exclusive_group(required=True)
    target_group.add_argument(
        "--rehearsal-targets",
        help="identidades autorizadas de tenant/control aislados (JSON)")
    target_group.add_argument(
        "--production-targets",
        help="identidades atestiguadas del p2 real (JSON, sin secretos); "
             "requiere --confirm-production-cutover y --baseline-file")
    adopt_parser.add_argument(
        "--confirm-production-cutover",
        help="solo producción: exactamente p2@<system_identifier>@<oid>")
    adopt_parser.add_argument(
        "--baseline-file",
        help="solo producción: baseline previo privado generado por el preflight")
    adopt_parser.add_argument("--slug", required=True)
    adopt_parser.add_argument("--display-name", required=True)
    adopt_parser.add_argument("--database", required=True)
    adopt_parser.add_argument("--owner-role", default="p2admin")
    adopt_parser.add_argument("--runtime-role", default="dms_p2_rt")
    adopt_parser.add_argument(
        "--policy",
        required=True,
        help="archivo JSON local de la política de actores del propietario",
    )
    adopt_parser.add_argument("--first-oa-login")
    adopt_parser.add_argument("--first-oa-name")
    adopt_parser.add_argument(
        "--control-runtime-role",
        default=DEFAULT_CONTROL_RUNTIME_ROLE,
    )

    runner_parser = subparsers.add_parser(
        "run-requests",
        help="ejecuta solicitudes PENDING insertadas por el panel",
    )
    runner_parser.add_argument(
        "--admin-url",
        default=os.environ.get("P2_ADMIN_DATABASE_URL"),
        help="URL privilegiada a una base de mantenimiento",
    )
    runner_parser.add_argument("--control-url")
    runner_parser.add_argument(
        "--limit", type=int, default=10, help="máximo de solicitudes"
    )

    migrate_parser = subparsers.add_parser(
        "migrate",
        help="aplica la cadena de control y las cadenas de tenants",
    )
    migrate_parser.add_argument(
        "--admin-url",
        default=os.environ.get("P2_ADMIN_DATABASE_URL"),
        help="URL privilegiada a una base de mantenimiento",
    )
    migrate_parser.add_argument("--control-url")
    scope = migrate_parser.add_mutually_exclusive_group()
    scope.add_argument(
        "--tenant", metavar="SLUG", help="migra solo este tenant"
    )
    scope.add_argument(
        "--all", action="store_true", help="migra todos los tenants"
    )
    migrate_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="registra el plan sin modificar esquemas ni datos",
    )
    migrate_parser.add_argument(
        "--rollout",
        help="identificador de rollout (por defecto se genera)",
    )

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    io = CliIO()
    try:
        if args.command == "init-control":
            if not args.admin_url:
                raise CliError(
                    "--admin-url es obligatoria (o P2_ADMIN_DATABASE_URL)"
                )
            init_result = init_control(
                admin_url=args.admin_url,
                control_url=args.control_url,
                control_runtime_role=args.control_runtime_role,
            )
            io.write(
                f"Control inicializado: {init_result.database} "
                f"(revisión {init_result.revision})"
            )
        elif args.command == "create-platform-admin":
            pa_result = create_platform_admin(
                login=args.login,
                display_name=args.display_name,
                control_url=args.control_url,
                io=io,
            )
            io.write(
                f"Administrador de Plataforma creado: {pa_result.login}"
            )
        elif args.command == "activate-org-admin":
            activation_result = activate_org_admin(
                tenant=args.tenant,
                control_url=args.control_url,
                io=io,
            )
            io.write(
                f"Organización {activation_result.organization_id} "
                f"activada; OA {activation_result.login} activo"
            )
        elif args.command == "recover-admin":
            recovery_result = recover_admin(
                login=args.login,
                control_url=args.control_url,
                io=io,
            )
            io.write(
                f"Cuenta {recovery_result.login} recuperada; sesiones "
                f"revocadas: {recovery_result.revoked_sessions}"
            )
        elif args.command == "enroll-admin-totp":
            return enroll_admin_totp(
                login=args.login,
                list_only=args.list,
                control_url=args.control_url,
                io=io,
            )
        elif args.command == "provision-tenant":
            if not args.admin_url:
                raise CliError(
                    "--admin-url es obligatoria (o P2_ADMIN_DATABASE_URL)"
                )
            provisioned = provision_tenant_cli(
                admin_url=args.admin_url,
                slug=args.slug,
                display_name=args.display_name,
                first_oa_login=args.first_oa_login,
                first_oa_name=args.first_oa_name,
                control_url=args.control_url,
                control_runtime_role=args.control_runtime_role,
            )
            io.write(
                f"Tenant {provisioned.slug}: {provisioned.state} "
                f"({provisioned.database}, revisión {provisioned.revision})"
            )
        elif args.command == "adopt-tenant":
            if args.production_targets is None and (
                args.confirm_production_cutover or args.baseline_file
            ):
                raise CliError(
                    "--confirm-production-cutover/--baseline-file solo aplican a --production-targets"
                )
            try:
                adopted = adopt_tenant(
                    AdoptionRequest(
                        slug=args.slug,
                        display_name=args.display_name,
                        database=args.database,
                        owner_role=args.owner_role,
                        runtime_role=args.runtime_role,
                        first_oa_login=args.first_oa_login,
                        first_oa_name=args.first_oa_name,
                        requested_by=f"adopt-tenant:{_operator(None)}",
                    ),
                    admin_url=args.admin_url,
                    policy=load_policy(args.policy),
                    control_url=args.control_url,
                    control_runtime_role=args.control_runtime_role,
                    rehearsal_targets=(
                        load_rehearsal_targets(args.rehearsal_targets)
                        if args.rehearsal_targets else None
                    ),
                    production_targets=(
                        load_production_targets(args.production_targets)
                        if args.production_targets else None
                    ),
                    production_confirmation=args.confirm_production_cutover,
                    baseline_file=args.baseline_file,
                )
            except CutoverVerificationFailed as failed:
                for difference in failed.differences:
                    print(f"DIFFERENCE: {difference}", file=sys.stderr)
                raise CliError(str(failed)) from None
            except ActorReconciliationHalt as halt:
                for reason in halt.reasons:
                    print(f"HALT: {reason}", file=sys.stderr)
                raise CliError(str(halt)) from None
            io.write(
                f"Tenant {adopted.slug}: {adopted.state} "
                f"({adopted.database}, revisión {adopted.revision}); "
                f"primer OA: {adopted.first_oa}"
            )
            totals = adopted.actors["totals"]
            io.write(
                "Actores: "
                + ", ".join(f"{k}={v}" for k, v in totals.items())
            )
            verification = getattr(adopted, "verification", None)
            if verification is not None:
                io.write(
                    "Verificación posterior contra el baseline: PASS "
                    f"({len(verification['documented_additive_changes'])} "
                    "cambios aditivos documentados)"
                )
            for actor in adopted.actors["actors"]:
                io.write(
                    f"  {json.dumps(actor['legacy_actor'], ensure_ascii=True)}"
                    f" -> {actor['status']}"
                    f" (rol previsto: {actor['intended_role'] or '-'})"
                )
        elif args.command == "run-requests":
            if not args.admin_url:
                raise CliError(
                    "--admin-url es obligatoria (o P2_ADMIN_DATABASE_URL)"
                )
            runner_report = run_requests_cli(
                admin_url=args.admin_url,
                control_url=args.control_url,
                limit=args.limit,
            )
            for outcome in runner_report.outcomes:
                detail = (
                    f" ({outcome.error})" if outcome.error is not None else ""
                )
                io.write(
                    f"{outcome.request_id} {outcome.slug}: "
                    f"{outcome.status}{detail}"
                )
            if runner_report.has_failures:
                return 1
        elif args.command == "migrate":
            if not args.admin_url:
                raise CliError(
                    "--admin-url es obligatoria (o P2_ADMIN_DATABASE_URL)"
                )
            migration = run_migrations(
                admin_url=args.admin_url,
                control_url=args.control_url,
                tenant=args.tenant,
                all_tenants=bool(args.all) or args.tenant is None,
                dry_run=bool(args.dry_run),
                rollout=args.rollout,
            )
            for item in migration.results:
                detail = (
                    f" ({item.error})" if item.error is not None else ""
                )
                io.write(
                    f"{item.database}: {item.outcome} "
                    f"{item.from_revision or '-'} -> {item.to_revision}"
                    f"{detail}"
                )
            if migration.has_failures:
                return 1
    except CliError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"ERROR: {_safe_message(exc)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
