"""Servicio compartido de aprovisionamiento de tenants (T11, plan §3.7).

Implementa REQ-PROV-004 (ciclo de vida y verificaciones técnicas),
REQ-PROV-006 (idempotencia y fallo parcial), REQ-PROV-012 (verificación
limitada a metadatos técnicos) y REQ-TENANT-002 (una base operativa
independiente por tenant).

El servicio se ejecuta con una conexión privilegiada de aprovisionamiento
(suministrada por el CLI/operador, nunca por una ruta que atiende
peticiones) y realiza, en orden: registro en el control, creación de roles
y base `dms_<slug>`, aplicación de la cadena de tenants con el rol
propietario, aplicación de la rutina única de grants de T8, verificación
con un rol de solo metadatos, registro del primer OA inactivo sin
credenciales y transición a PENDING_ADMIN_ACTIVATION.

Reglas de seguridad y recuperación:

* cada paso se audita en `security_audit` con el id de organización;
* un fallo deja la organización en FAILED con `failed_step` y conserva
  cualquier base/rol ya creado (no se emite ningún DROP);
* un reintento sobre FAILED vuelve a PROVISIONING y converge sin duplicar
  bases, roles, registros ni cuentas;
* una organización PENDING_ADMIN_ACTIVATION o ACTIVE no se reprovisiona:
  se devuelve su estado actual sin duplicar recursos;
* el servicio nunca marca ACTIVE; eso corresponde a la activación CLI.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping
from uuid import uuid4

import psycopg
from psycopg import sql
from sqlalchemy.engine import make_url

from app.config import CONTROL_DATABASE_URL
from app.control.audit import SecurityEventKind, write_security_event_sync
from app.provisioning.grants import (
    RuntimeGrantReport,
    apply_tenant_runtime_grants,
)
from app.revision import EXPECTED_TENANT_REVISION

BACKEND_DIR = Path(__file__).resolve().parents[2]

DEFAULT_CONTROL_RUNTIME_ROLE = "dms_control_rt"
VERIFY_ROLE = "dms_verify"

_SLUG_RE = re.compile(r"^[a-z][a-z0-9_]{0,48}$")
_SAFE_ROLE_RE = re.compile(r"^dms_[a-z0-9_]+_(?:own|rt)$")
_CONNECTION_RE = re.compile(
    r"postgres(?:ql)?(?:\+psycopg)?://[^\s'\"]+"
)

STEP_ROLES = "roles"
STEP_DATABASE = "database"
STEP_MIGRATIONS = "migrations"
STEP_GRANTS = "grants"
STEP_VERIFICATION = "verification"
STEP_FIRST_OA = "first_oa"
STEP_ACTIVATION = "activation"


class ProvisioningError(RuntimeError):
    """Fallo de aprovisionamiento asociado a un paso concreto."""

    def __init__(
        self,
        step: str,
        message: str,
        organization_id: str | None = None,
    ) -> None:
        self.step = step
        self.organization_id = organization_id
        super().__init__(f"[{step}] {message}")


@dataclass(frozen=True)
class TenantProvisioningRequest:
    """Solicitud aprobada que comparten el CLI y el runner del panel."""

    slug: str
    display_name: str
    first_oa_login: str
    first_oa_name: str
    requested_by: str = "provisioning"


@dataclass(frozen=True)
class StepOutcome:
    step: str
    result: str
    details: Mapping[str, Any]


@dataclass(frozen=True)
class VerificationReport:
    """Resultado técnico de REQ-PROV-012 (sin filas operativas)."""

    database: str
    schema: str
    revision: str
    state: str
    checks: tuple[tuple[str, bool], ...]
    operational_tables_with_select: tuple[str, ...]

    @property
    def passed(self) -> bool:
        return (
            all(ok for _, ok in self.checks)
            and not self.operational_tables_with_select
        )


@dataclass(frozen=True)
class TenantProvisioningResult:
    organization_id: str
    slug: str
    display_name: str
    database: str
    owner_role: str
    runtime_role: str
    state: str
    revision: str
    first_oa_login: str
    first_oa_account_id: str
    steps: tuple[StepOutcome, ...]


@dataclass(frozen=True)
class _Identifiers:
    database: str
    owner_role: str
    runtime_role: str


@dataclass(frozen=True)
class _RegistryEntry:
    organization_id: str
    state: str
    display_name: str
    database: str
    runtime_role: str
    action: str


def _native_url(url: str) -> str:
    return (
        make_url(url)
        .set(drivername="postgresql")
        .render_as_string(hide_password=False)
    )


def _url_for_database(url: str, database: str, drivername: str) -> str:
    return (
        make_url(url)
        .set(drivername=drivername, database=database)
        .render_as_string(hide_password=False)
    )


def _host_and_port(url: str) -> tuple[str, int]:
    parsed = make_url(url)
    host = parsed.query.get("host") or parsed.host or "localhost"
    port = int(parsed.port or 5432)
    return str(host), port


def _safe_error_message(exc: BaseException) -> str:
    return _CONNECTION_RE.sub(
        "postgresql://[REDACTED]", str(exc)
    )[:500]


def _identifiers(slug: str) -> _Identifiers:
    if _SLUG_RE.fullmatch(slug) is None:
        raise ProvisioningError(
            "validation",
            "slug inválido: use minúsculas, dígitos o '_' "
            "(máximo 49 caracteres)",
        )
    ids = _Identifiers(
        database=f"dms_{slug}",
        owner_role=f"dms_{slug}_own",
        runtime_role=f"dms_{slug}_rt",
    )
    for value in (ids.owner_role, ids.runtime_role):
        if _SAFE_ROLE_RE.fullmatch(value) is None:
            raise ProvisioningError(
                "validation", f"rol derivado inválido: {value!r}"
            )
    return ids


def _validate_request(request: TenantProvisioningRequest) -> None:
    if not request.display_name.strip():
        raise ProvisioningError(
            "validation", "display_name no puede estar vacío"
        )
    if not request.first_oa_login.strip():
        raise ProvisioningError(
            "validation", "first_oa_login no puede estar vacío"
        )
    if not request.first_oa_name.strip():
        raise ProvisioningError(
            "validation", "first_oa_name no puede estar vacío"
        )
    if not request.requested_by.strip():
        raise ProvisioningError(
            "validation", "requested_by no puede estar vacío"
        )


def validate_provisioning_request(
    request: TenantProvisioningRequest,
) -> None:
    """Valida la solicitud con las mismas reglas para CLI, panel y runner."""
    _identifiers(request.slug)
    _validate_request(request)


def _audit(
    control: psycopg.Connection[Any],
    *,
    organization_id: str,
    actor: str,
    step: str,
    result: str,
    target: str,
    correlation_id: str,
    details: Mapping[str, Any],
) -> None:
    write_security_event_sync(
        control,
        event=SecurityEventKind.PROVISIONING,
        actor=actor,
        result=result,
        organization_id=organization_id,
        target=target,
        correlation_id=correlation_id,
        details={"step": step, **dict(details)},
    )


def _load_or_create_registry(
    control: psycopg.Connection[Any],
    request: TenantProvisioningRequest,
    ids: _Identifiers,
    *,
    admin_url: str,
    correlation_id: str,
) -> _RegistryEntry:
    row = control.execute(
        "SELECT id::text, state, display_name, db_name, runtime_role "
        "FROM organizations WHERE slug = %s",
        (request.slug,),
    ).fetchone()

    if row is not None:
        organization_id, state, display_name, database, runtime_role = row
        if (
            str(database) != ids.database
            or str(runtime_role) != ids.runtime_role
        ):
            raise ProvisioningError(
                "registry",
                "el slug ya está registrado con otra base o rol runtime",
            )
        if str(display_name) != request.display_name:
            raise ProvisioningError(
                "registry",
                "el slug ya está registrado con otro nombre visible",
            )
        if str(state) == "SUSPENDED":
            raise ProvisioningError(
                "registry", "el tenant está SUSPENDED; no se reprovisiona"
            )
        if str(state) in {"PENDING_ADMIN_ACTIVATION", "ACTIVE"}:
            return _RegistryEntry(
                organization_id=str(organization_id),
                state=str(state),
                display_name=str(display_name),
                database=str(database),
                runtime_role=str(runtime_role),
                action="done",
            )

        if str(state) == "FAILED":
            control.execute(
                "UPDATE organizations SET state = 'PROVISIONING', "
                "failed_step = NULL, updated_at = now() WHERE id = %s",
                (organization_id,),
            )
            action = "retry"
        else:
            action = "resume"

        _audit(
            control,
            organization_id=str(organization_id),
            actor=request.requested_by,
            step="registry",
            result="success",
            target=request.slug,
            correlation_id=correlation_id,
            details={"action": action, "state": str(state)},
        )
        return _RegistryEntry(
            organization_id=str(organization_id),
            state="PROVISIONING",
            display_name=str(display_name),
            database=str(database),
            runtime_role=str(runtime_role),
            action=action,
        )

    host, port = _host_and_port(admin_url)
    inserted = control.execute(
        "INSERT INTO organizations "
        "(slug, display_name, db_name, db_host, db_port, runtime_role, "
        "state) VALUES (%s, %s, %s, %s, %s, %s, 'PROVISIONING') "
        "RETURNING id::text",
        (
            request.slug,
            request.display_name,
            ids.database,
            host,
            port,
            ids.runtime_role,
        ),
    ).fetchone()
    if inserted is None:
        raise ProvisioningError(
            "registry", "no se pudo registrar la organización"
        )
    organization_id = str(inserted[0])
    _audit(
        control,
        organization_id=organization_id,
        actor=request.requested_by,
        step="registry",
        result="success",
        target=request.slug,
        correlation_id=correlation_id,
        details={"action": "create", "database": ids.database},
    )
    return _RegistryEntry(
        organization_id=organization_id,
        state="PROVISIONING",
        display_name=request.display_name,
        database=ids.database,
        runtime_role=ids.runtime_role,
        action="create",
    )


def _ensure_owner_role(
    admin: psycopg.Connection[Any], owner_role: str
) -> bool:
    row = admin.execute(
        "SELECT rolsuper, rolcreatedb, rolcreaterole, rolreplication, "
        "rolbypassrls FROM pg_roles WHERE rolname = %s",
        (owner_role,),
    ).fetchone()
    if row is None:
        admin.execute(
            sql.SQL(
                "CREATE ROLE {} NOLOGIN NOSUPERUSER NOCREATEDB "
                "NOCREATEROLE NOREPLICATION NOBYPASSRLS"
            ).format(sql.Identifier(owner_role))
        )
        return True
    if any(bool(value) for value in row):
        raise RuntimeError(
            f"el rol propietario {owner_role!r} ya existe con atributos "
            "privilegiados; no se degrada automáticamente"
        )
    return False


def _ensure_runtime_role(
    admin: psycopg.Connection[Any], runtime_role: str
) -> bool:
    row = admin.execute(
        "SELECT 1 FROM pg_roles WHERE rolname = %s",
        (runtime_role,),
    ).fetchone()
    if row is not None:
        return False
    admin.execute(
        sql.SQL(
            "CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE "
            "NOREPLICATION NOBYPASSRLS"
        ).format(sql.Identifier(runtime_role))
    )
    return True


def _ensure_roles(
    admin: psycopg.Connection[Any], ids: _Identifiers
) -> dict[str, Any]:
    owner_created = _ensure_owner_role(admin, ids.owner_role)
    runtime_created = _ensure_runtime_role(admin, ids.runtime_role)
    return {
        "owner_role": ids.owner_role,
        "runtime_role": ids.runtime_role,
        "owner_created": owner_created,
        "runtime_created": runtime_created,
    }


def _ensure_database(
    admin: psycopg.Connection[Any],
    ids: _Identifiers,
    *,
    may_exist: bool,
) -> dict[str, Any]:
    row = admin.execute(
        "SELECT pg_get_userbyid(datdba) FROM pg_database "
        "WHERE datname = %s",
        (ids.database,),
    ).fetchone()
    if row is not None:
        if not may_exist:
            raise RuntimeError(
                f"la base {ids.database!r} ya existe sin registro previo; "
                "no se adopta automáticamente"
            )
        if str(row[0]) != ids.owner_role:
            raise RuntimeError(
                f"la base existente {ids.database!r} pertenece a otro rol"
            )
        return {"database": ids.database, "created": False}

    admin.execute(
        sql.SQL(
            "CREATE DATABASE {} OWNER {} TEMPLATE template0"
        ).format(
            sql.Identifier(ids.database),
            sql.Identifier(ids.owner_role),
        )
    )
    return {"database": ids.database, "created": True}


def _fetch_revision(admin_url: str, database: str) -> str:
    url = _url_for_database(admin_url, database, "postgresql")
    with psycopg.connect(url, autocommit=True) as conn:
        row = conn.execute(
            "SELECT version_num FROM public.alembic_version"
        ).fetchone()
    if row is None:
        raise RuntimeError(
            f"la base {database!r} no tiene revisión registrada"
        )
    return str(row[0])


def apply_tenant_chain(
    *,
    admin_url: str,
    database: str,
    owner_role: str,
    target_revision: str = "head",
    expected_revision: str = EXPECTED_TENANT_REVISION,
    timeout_seconds: int = 600,
) -> str:
    """Aplica la cadena de tenants como el rol propietario.

    La conexión privilegiada abre la sesión con `PGOPTIONS=-c role=...`,
    de modo que las tablas creadas pertenecen a ``owner_role`` y el
    aprovisionador no necesita credenciales del propietario. No se emite
    ningún comando destructivo.
    """
    tenant_url = _url_for_database(
        admin_url, database, "postgresql+psycopg"
    )
    env = {key: value for key, value in os.environ.items()}
    env["P2_DATABASE_URL"] = tenant_url
    previous_options = env.get("PGOPTIONS", "").strip()
    role_option = f"-c role={owner_role}"
    env["PGOPTIONS"] = (
        f"{previous_options} {role_option}".strip()
    )

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "alembic",
            "-x",
            f"tenant_url={tenant_url}",
            "upgrade",
            target_revision,
        ],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout_seconds,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip().splitlines()
        last = detail[-1] if detail else "sin detalle"
        raise RuntimeError(
            "la cadena de tenants falló: "
            + _CONNECTION_RE.sub("postgresql://[REDACTED]", last)[:300]
        )

    revision = _fetch_revision(admin_url, database)
    if revision != expected_revision:
        raise RuntimeError(
            f"revisión {revision!r} distinta de la esperada "
            f"{expected_revision!r}"
        )
    return revision


def _apply_grants(
    *,
    admin_url: str,
    ids: _Identifiers,
    control_database: str | None,
    control_runtime_role: str | None,
) -> RuntimeGrantReport:
    url = _url_for_database(admin_url, ids.database, "postgresql")
    with psycopg.connect(url, autocommit=True) as conn:
        return apply_tenant_runtime_grants(
            conn,
            ids.runtime_role,
            ids.owner_role,
            control_database=control_database,
            control_runtime_role=control_runtime_role,
        )


def _ensure_verify_role(
    admin: psycopg.Connection[Any], verify_role: str
) -> None:
    row = admin.execute(
        "SELECT rolsuper, rolcreatedb, rolcreaterole, rolreplication, "
        "rolbypassrls FROM pg_roles WHERE rolname = %s",
        (verify_role,),
    ).fetchone()
    if row is None:
        admin.execute(
            sql.SQL(
                "CREATE ROLE {} NOLOGIN NOSUPERUSER NOCREATEDB "
                "NOCREATEROLE NOREPLICATION NOBYPASSRLS"
            ).format(sql.Identifier(verify_role))
        )
        return
    if any(bool(value) for value in row):
        raise RuntimeError(
            f"el rol de verificación {verify_role!r} tiene atributos "
            "privilegiados; no se usa para verificar"
        )


def _grant_verify_privileges(
    conn: psycopg.Connection[Any],
    database: str,
    verify_role: str,
) -> None:
    role = sql.Identifier(verify_role)
    dbase = sql.Identifier(database)
    schema = sql.Identifier("public")
    conn.execute(
        sql.SQL("REVOKE ALL PRIVILEGES ON DATABASE {} FROM {}").format(
            dbase, role
        )
    )
    conn.execute(
        sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
            dbase, role
        )
    )
    conn.execute(
        sql.SQL("REVOKE ALL PRIVILEGES ON SCHEMA {} FROM {}").format(
            schema, role
        )
    )
    conn.execute(
        sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(schema, role)
    )
    for object_type in ("TABLES", "SEQUENCES", "FUNCTIONS"):
        conn.execute(
            sql.SQL(
                "REVOKE ALL PRIVILEGES ON ALL {} IN SCHEMA {} FROM {}"
            ).format(sql.SQL(object_type), schema, role)
        )
    conn.execute(
        sql.SQL(
            "GRANT SELECT ON TABLE {}.{} TO {}"
        ).format(schema, sql.Identifier("alembic_version"), role)
    )


def verify_tenant_metadata(
    *,
    admin_url: str,
    database: str,
    verify_role: str = VERIFY_ROLE,
    expected_revision: str = EXPECTED_TENANT_REVISION,
    state: str = "PROVISIONING",
    owner_role: str | None = None,
) -> VerificationReport:
    """Verifica solo metadatos técnicos con un rol sin acceso operativo.

    El rol se activa con `SET ROLE`; no puede leer ninguna tabla operativa
    (se comprueba vía `has_table_privilege`, sin leer filas). El resultado
    contiene únicamente base, esquema, revisión, estado y checks. Cuando se
    indica ``owner_role``, los grants/revokes se aplican como propietario.
    """
    with psycopg.connect(_native_url(admin_url), autocommit=True) as admin:
        _ensure_verify_role(admin, verify_role)

    url = _url_for_database(admin_url, database, "postgresql")
    with psycopg.connect(url, autocommit=True) as conn:
        if owner_role is not None:
            conn.execute(
                sql.SQL("SET ROLE {}").format(
                    sql.Identifier(owner_role)
                )
            )
        _grant_verify_privileges(conn, database, verify_role)
        conn.execute(
            sql.SQL("SET ROLE {}").format(sql.Identifier(verify_role))
        )

        database_row = conn.execute(
            "SELECT current_database()"
        ).fetchone()
        schema_row = conn.execute(
            "SELECT count(*) FROM pg_namespace WHERE nspname = 'public'"
        ).fetchone()
        revision_row = conn.execute(
            "SELECT version_num FROM public.alembic_version"
        ).fetchone()
        tables = conn.execute(
            "SELECT c.relname, "
            "has_table_privilege(current_user, c.oid, 'SELECT') "
            "FROM pg_class c "
            "JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'public' "
            "AND c.relkind IN ('r', 'p') "
            "AND c.relname <> 'alembic_version' "
            "ORDER BY c.relname"
        ).fetchall()

    actual_database = str(database_row[0]) if database_row else ""
    schema_present = bool(schema_row and int(schema_row[0]) > 0)
    revision = str(revision_row[0]) if revision_row else ""
    operational_readable = tuple(
        str(name) for name, can_select in tables if bool(can_select)
    )

    checks = (
        ("database", actual_database == database),
        ("schema", schema_present),
        ("revision", revision == expected_revision),
        (
            "state",
            state in {"PROVISIONING", "PENDING_ADMIN_ACTIVATION"},
        ),
        ("metadata_only", not operational_readable),
    )
    report = VerificationReport(
        database=actual_database,
        schema="public" if schema_present else "",
        revision=revision,
        state=state,
        checks=checks,
        operational_tables_with_select=operational_readable,
    )
    if not report.passed:
        failed = [name for name, ok in checks if not ok]
        if operational_readable:
            failed.append(
                "tablas legibles: " + ", ".join(operational_readable)
            )
        raise RuntimeError(
            "verificación técnica falló: " + "; ".join(failed)
        )
    return report


def _register_first_oa(
    control: psycopg.Connection[Any],
    request: TenantProvisioningRequest,
    organization_id: str,
) -> dict[str, Any]:
    rows = control.execute(
        "SELECT id::text, login, active, password_hash, "
        "totp_secret_enc, totp_last_step "
        "FROM accounts WHERE organization_id = %s AND role = 'OA' "
        "ORDER BY created_at, id",
        (organization_id,),
    ).fetchall()
    if len(rows) > 1:
        raise RuntimeError(
            "la organización ya tiene más de un primer OA registrado"
        )
    if rows:
        account_id, login, active, password_hash, secret, last_step = rows[0]
        if str(login).lower() != request.first_oa_login.strip().lower():
            raise RuntimeError(
                "el primer OA ya está registrado con otro login"
            )
        return {
            "account_id": str(account_id),
            "login": str(login),
            "created": False,
            "active": bool(active),
            "has_password": password_hash is not None,
            "has_totp": secret is not None or last_step is not None,
        }

    login = request.first_oa_login.strip()
    conflict = control.execute(
        "SELECT organization_id::text FROM accounts "
        "WHERE lower(login) = lower(%s)",
        (login,),
    ).fetchone()
    if conflict is not None:
        raise RuntimeError(
            "el login del primer OA ya pertenece a otra cuenta"
        )

    inserted = control.execute(
        "INSERT INTO accounts "
        "(login, display_name, role, organization_id, active, "
        "password_hash, totp_secret_enc, totp_last_step) "
        "VALUES (%s, %s, 'OA', %s, false, NULL, NULL, NULL) "
        "RETURNING id::text",
        (login, request.first_oa_name.strip(), organization_id),
    ).fetchone()
    if inserted is None:
        raise RuntimeError("no se pudo registrar el primer OA")
    return {
        "account_id": str(inserted[0]),
        "login": login,
        "created": True,
        "active": False,
        "has_password": False,
        "has_totp": False,
    }


def _mark_pending_activation(
    control: psycopg.Connection[Any], organization_id: str
) -> dict[str, Any]:
    row = control.execute(
        "UPDATE organizations SET state = 'PENDING_ADMIN_ACTIVATION', "
        "failed_step = NULL, updated_at = now() "
        "WHERE id = %s AND state = 'PROVISIONING' "
        "RETURNING state",
        (organization_id,),
    ).fetchone()
    if row is None:
        raise RuntimeError(
            "transición de estado inválida: se esperaba PROVISIONING"
        )
    return {"state": str(row[0])}


def _first_oa_result(
    control: psycopg.Connection[Any], organization_id: str
) -> tuple[str, str]:
    row = control.execute(
        "SELECT id::text, login FROM accounts "
        "WHERE organization_id = %s AND role = 'OA' "
        "ORDER BY created_at, id LIMIT 1",
        (organization_id,),
    ).fetchone()
    if row is None:
        raise ProvisioningError(
            "registry",
            "la organización no tiene un primer OA registrado",
            organization_id,
        )
    return str(row[0]), str(row[1])


def _existing_result(
    control: psycopg.Connection[Any],
    entry: _RegistryEntry,
    request: TenantProvisioningRequest,
    ids: _Identifiers,
    *,
    admin_url: str,
    correlation_id: str,
) -> TenantProvisioningResult:
    account_id, login = _first_oa_result(
        control, entry.organization_id
    )
    revision = _fetch_revision(admin_url, ids.database)
    _audit(
        control,
        organization_id=entry.organization_id,
        actor=request.requested_by,
        step="idempotent",
        result="success",
        target=request.slug,
        correlation_id=correlation_id,
        details={"state": entry.state, "revision": revision},
    )
    return TenantProvisioningResult(
        organization_id=entry.organization_id,
        slug=request.slug,
        display_name=entry.display_name,
        database=ids.database,
        owner_role=ids.owner_role,
        runtime_role=ids.runtime_role,
        state=entry.state,
        revision=revision,
        first_oa_login=login,
        first_oa_account_id=account_id,
        steps=(),
    )


def _control_database_name(control_url: str) -> str:
    database = make_url(control_url).database
    if not database:
        raise ProvisioningError(
            "validation", "la URL de control no indica base de datos"
        )
    return database


def provision_tenant(
    request: TenantProvisioningRequest,
    *,
    admin_url: str,
    control_url: str | None = None,
    control_runtime_role: str | None = DEFAULT_CONTROL_RUNTIME_ROLE,
    correlation_id: str | None = None,
) -> TenantProvisioningResult:
    """Aprovisiona un tenant de forma idempotente y auditada.

    ``admin_url`` debe ser una conexión privilegiada con permiso para
    crear bases/roles (procedimiento controlado por el operador). El
    llamador no debe exponerla a rutas que atienden peticiones.
    """
    validate_provisioning_request(request)
    ids = _identifiers(request.slug)
    correlation = correlation_id or uuid4().hex
    control_target = control_url or CONTROL_DATABASE_URL
    control_native = _native_url(control_target)
    control_database = _control_database_name(control_target)

    if (
        control_runtime_role is not None
        and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,62}", control_runtime_role)
        is None
    ):
        raise ProvisioningError(
            "validation", "control_runtime_role inválido"
        )

    with psycopg.connect(control_native, autocommit=True) as control:
        entry = _load_or_create_registry(
            control,
            request,
            ids,
            admin_url=admin_url,
            correlation_id=correlation,
        )
        if entry.action == "done":
            return _existing_result(
                control,
                entry,
                request,
                ids,
                admin_url=admin_url,
                correlation_id=correlation,
            )

        may_exist = entry.action in {"retry", "resume"}
        outcomes: list[StepOutcome] = []

        def run_step(
            name: str,
            func: Callable[[], Mapping[str, Any]],
        ) -> Mapping[str, Any]:
            try:
                details = func()
                _audit(
                    control,
                    organization_id=entry.organization_id,
                    actor=request.requested_by,
                    step=name,
                    result="success",
                    target=request.slug,
                    correlation_id=correlation,
                    details=details,
                )
            except Exception as exc:
                control.execute(
                    "UPDATE organizations SET state = 'FAILED', "
                    "failed_step = %s, updated_at = now() "
                    "WHERE id = %s",
                    (name, entry.organization_id),
                )
                _audit(
                    control,
                    organization_id=entry.organization_id,
                    actor=request.requested_by,
                    step=name,
                    result="failed",
                    target=request.slug,
                    correlation_id=correlation,
                    details={"error_type": type(exc).__name__},
                )
                raise ProvisioningError(
                    name,
                    _safe_error_message(exc),
                    entry.organization_id,
                ) from exc
            outcomes.append(
                StepOutcome(step=name, result="success", details=details)
            )
            return details

        with psycopg.connect(
            _native_url(admin_url), autocommit=True
        ) as admin:
            run_step(
                STEP_ROLES,
                lambda: _ensure_roles(admin, ids),
            )
            run_step(
                STEP_DATABASE,
                lambda: _ensure_database(
                    admin, ids, may_exist=may_exist
                ),
            )

        migration_details = run_step(
            STEP_MIGRATIONS,
            lambda: {
                "revision": apply_tenant_chain(
                    admin_url=admin_url,
                    database=ids.database,
                    owner_role=ids.owner_role,
                )
            },
        )
        run_step(
            STEP_GRANTS,
            lambda: _grant_details(
                _apply_grants(
                    admin_url=admin_url,
                    ids=ids,
                    control_database=control_database,
                    control_runtime_role=control_runtime_role,
                )
            ),
        )
        run_step(
            STEP_VERIFICATION,
            lambda: _verification_details(
                verify_tenant_metadata(
                    admin_url=admin_url,
                    database=ids.database,
                    state="PROVISIONING",
                    owner_role=ids.owner_role,
                )
            ),
        )
        oa_details = run_step(
            STEP_FIRST_OA,
            lambda: _register_first_oa(
                control, request, entry.organization_id
            ),
        )
        state_details = run_step(
            STEP_ACTIVATION,
            lambda: _mark_pending_activation(
                control, entry.organization_id
            ),
        )

    return TenantProvisioningResult(
        organization_id=entry.organization_id,
        slug=request.slug,
        display_name=entry.display_name,
        database=ids.database,
        owner_role=ids.owner_role,
        runtime_role=ids.runtime_role,
        state=str(state_details["state"]),
        revision=str(migration_details["revision"]),
        first_oa_login=str(oa_details["login"]),
        first_oa_account_id=str(oa_details["account_id"]),
        steps=tuple(outcomes),
    )


def _grant_details(report: RuntimeGrantReport) -> dict[str, Any]:
    return {
        "database": report.database,
        "runtime_role": report.runtime_role,
        "owner_role": report.owner_role,
        "role_created": report.role_created,
        "hardened_databases": list(report.hardened_databases),
    }


def _verification_details(
    report: VerificationReport,
) -> dict[str, Any]:
    return {
        "database": report.database,
        "schema": report.schema,
        "revision": report.revision,
        "state": report.state,
        "checks": dict(report.checks),
        "operational_tables_with_select": list(
            report.operational_tables_with_select
        ),
    }
