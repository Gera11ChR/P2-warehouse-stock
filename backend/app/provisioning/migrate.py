"""Runner de migraciones multi-base con manifiesto y dry-run (T13).

Implementa REQ-MIGR-003 (revisiones independientes, manifiesto, dry-run y
contención de fallos), REQ-MIGR-004 (cadena de control independiente y
bloqueo de tenants con revisión inesperada), REQ-MIGR-008 (soporte a los
drills de backup/restore) y REQ-MIGR-009 (sin pasos destructivos).

El runner se ejecuta con una conexión privilegiada de aprovisionamiento:
aplica primero la cadena de control, después cada tenant registrado en
`organizations` (o solo el indicado), registra una fila independiente en
`migration_manifest` por base y continúa con las demás si una falla. Un
tenant con una revisión desconocida se bloquea sin tocarlo. El dry-run no
ejecuta migraciones ni modifica esquemas/datos; solo registra el plan.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping
from uuid import uuid4

import psycopg
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy.engine import make_url

from app.config import CONTROL_DATABASE_URL
from app.provisioning.service import (
    DEFAULT_CONTROL_RUNTIME_ROLE,
    apply_tenant_chain,
)
from app.revision import EXPECTED_TENANT_REVISION

BACKEND_DIR = Path(__file__).resolve().parents[2]

CONTROL_KIND = "control"
TENANT_KIND = "tenant"

OUTCOME_SUCCESS = "success"
OUTCOME_FAILED = "failed"
OUTCOME_PENDING = "pending"
OUTCOME_PLANNED = "planned"
OUTCOME_BLOCKED = "blocked"

_UNKNOWN_REVISION = "none"
_ROLLOUT_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,100}$")
_SLUG_RE = re.compile(r"^[a-z][a-z0-9_-]{0,48}$")
_OWNER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,62}$")
_CONNECTION_RE = re.compile(
    r"postgres(?:ql)?(?:\+psycopg)?://[^\s'\"]+"
)


class MigrationError(RuntimeError):
    """Error de configuración o de lectura del runner de migraciones."""


@dataclass(frozen=True)
class DatabaseMigrationResult:
    database: str
    kind: str
    slug: str | None
    from_revision: str | None
    to_revision: str
    outcome: str
    error: str | None
    dry_run: bool


@dataclass(frozen=True)
class MigrationRunResult:
    rollout: str
    dry_run: bool
    results: tuple[DatabaseMigrationResult, ...]

    @property
    def has_failures(self) -> bool:
        return any(
            item.outcome in {OUTCOME_FAILED, OUTCOME_BLOCKED}
            for item in self.results
        )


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
    if not database:
        raise MigrationError("la URL no indica una base de datos")
    return database


def _url_for_database(
    url: str, database: str, drivername: str
) -> str:
    return (
        make_url(url)
        .set(drivername=drivername, database=database)
        .render_as_string(hide_password=False)
    )


def _safe_error(exc: BaseException) -> str:
    return _CONNECTION_RE.sub(
        "postgresql://[REDACTED]", str(exc)
    )[:500]


def _script_info(
    ini_name: str, script_location: str
) -> tuple[str, set[str]]:
    config = Config(str(BACKEND_DIR / ini_name))
    config.set_main_option(
        "script_location", str(BACKEND_DIR / script_location)
    )
    script = ScriptDirectory.from_config(config)
    head = script.get_current_head()
    if head is None:
        raise MigrationError(
            f"la cadena {script_location!r} no tiene cabeza"
        )
    known = {revision.revision for revision in script.walk_revisions()}
    return head, known


def _current_revision(native_url: str) -> str | None:
    with psycopg.connect(native_url, autocommit=True) as conn:
        row = conn.execute(
            "SELECT to_regclass('public.alembic_version')"
        ).fetchone()
        if row is None or row[0] is None:
            return None
        row = conn.execute(
            "SELECT version_num FROM public.alembic_version"
        ).fetchone()
    return str(row[0]) if row is not None else None


def _load_tenants(
    control_native: str, tenant: str | None
) -> list[tuple[str, str]]:
    with psycopg.connect(control_native, autocommit=True) as conn:
        if tenant is not None:
            rows = conn.execute(
                "SELECT slug, db_name FROM organizations "
                "WHERE slug = %s",
                (tenant,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT slug, db_name FROM organizations ORDER BY slug"
            ).fetchall()
    tenants = [(str(row[0]), str(row[1])) for row in rows]
    if tenant is not None and not tenants:
        raise MigrationError(
            f"la organización {tenant!r} no está registrada"
        )
    return tenants


def _record(
    control_native: str,
    *,
    rollout: str,
    database: str,
    from_revision: str | None,
    to_revision: str,
    dry_run: bool,
    outcome: str,
    error: str | None,
) -> None:
    with psycopg.connect(control_native, autocommit=True) as conn:
        conn.execute(
            "INSERT INTO migration_manifest "
            "(rollout, database, from_revision, to_revision, dry_run, "
            "outcome, error) VALUES (%s, %s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (rollout, database) DO UPDATE SET "
            "from_revision = EXCLUDED.from_revision, "
            "to_revision = EXCLUDED.to_revision, "
            "dry_run = EXCLUDED.dry_run, "
            "outcome = EXCLUDED.outcome, error = EXCLUDED.error",
            (
                rollout,
                database,
                from_revision,
                to_revision,
                dry_run,
                outcome,
                error,
            ),
        )


def _apply_control_chain(
    control_url: str,
    runtime_role: str,
    *,
    timeout_seconds: int,
) -> None:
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


def _migrate_control(
    *,
    control_url: str,
    control_native: str,
    rollout: str,
    head: str,
    known: set[str],
    dry_run: bool,
    control_runtime_role: str,
    timeout_seconds: int,
) -> DatabaseMigrationResult:
    database = _database_name(control_url)
    try:
        current = _current_revision(control_native)
    except Exception as exc:
        raise MigrationError(
            "no se pudo leer la revisión de control: "
            + _safe_error(exc)
        ) from exc

    if current is not None and current not in known:
        result = DatabaseMigrationResult(
            database=database,
            kind=CONTROL_KIND,
            slug=None,
            from_revision=current,
            to_revision=current,
            outcome=OUTCOME_BLOCKED,
            error="revisión de control inesperada",
            dry_run=dry_run,
        )
        _record(
            control_native,
            rollout=rollout,
            database=database,
            from_revision=current,
            to_revision=current,
            dry_run=dry_run,
            outcome=OUTCOME_BLOCKED,
            error=result.error,
        )
        return result

    if dry_run:
        result = DatabaseMigrationResult(
            database=database,
            kind=CONTROL_KIND,
            slug=None,
            from_revision=current,
            to_revision=head,
            outcome=OUTCOME_PLANNED,
            error=None,
            dry_run=True,
        )
        _record(
            control_native,
            rollout=rollout,
            database=database,
            from_revision=current,
            to_revision=head,
            dry_run=True,
            outcome=OUTCOME_PLANNED,
            error=None,
        )
        return result

    if current == head:
        result = DatabaseMigrationResult(
            database=database,
            kind=CONTROL_KIND,
            slug=None,
            from_revision=current,
            to_revision=head,
            outcome=OUTCOME_SUCCESS,
            error=None,
            dry_run=False,
        )
        _record(
            control_native,
            rollout=rollout,
            database=database,
            from_revision=current,
            to_revision=head,
            dry_run=False,
            outcome=OUTCOME_SUCCESS,
            error=None,
        )
        return result

    try:
        _apply_control_chain(
            control_url,
            control_runtime_role,
            timeout_seconds=timeout_seconds,
        )
        applied = _current_revision(control_native)
        if applied != head:
            raise RuntimeError(
                f"revisión aplicada {applied!r} distinta de {head!r}"
            )
        outcome = OUTCOME_SUCCESS
        error = None
        to_revision = head
    except Exception as exc:
        outcome = OUTCOME_FAILED
        error = _safe_error(exc)
        try:
            to_revision = _current_revision(control_native) or _UNKNOWN_REVISION
        except Exception:
            to_revision = current or _UNKNOWN_REVISION
    _record(
        control_native,
        rollout=rollout,
        database=database,
        from_revision=current,
        to_revision=to_revision,
        dry_run=False,
        outcome=outcome,
        error=error,
    )
    return DatabaseMigrationResult(
        database=database,
        kind=CONTROL_KIND,
        slug=None,
        from_revision=current,
        to_revision=to_revision,
        outcome=outcome,
        error=error,
        dry_run=False,
    )


def _default_owner_role(slug: str) -> str:
    if _SLUG_RE.fullmatch(slug) is None:
        raise MigrationError(
            f"no se puede derivar el rol propietario del slug {slug!r}"
        )
    role = f"dms_{slug}_own"
    if _OWNER_RE.fullmatch(role) is None:
        raise MigrationError(f"rol propietario derivado inválido: {role!r}")
    return role


def _migrate_tenant(
    *,
    admin_url: str,
    control_native: str,
    rollout: str,
    slug: str,
    database: str,
    head: str,
    known: set[str],
    dry_run: bool,
    owner_role: str,
) -> DatabaseMigrationResult:
    tenant_native = _url_for_database(
        admin_url, database, "postgresql"
    )
    try:
        current = _current_revision(tenant_native)
    except Exception as exc:
        error = _safe_error(exc)
        _record(
            control_native,
            rollout=rollout,
            database=database,
            from_revision=None,
            to_revision=_UNKNOWN_REVISION,
            dry_run=dry_run,
            outcome=OUTCOME_FAILED,
            error=error,
        )
        return DatabaseMigrationResult(
            database=database,
            kind=TENANT_KIND,
            slug=slug,
            from_revision=None,
            to_revision=_UNKNOWN_REVISION,
            outcome=OUTCOME_FAILED,
            error=error,
            dry_run=dry_run,
        )

    if current is None:
        error = "sin revisión registrada"
        _record(
            control_native,
            rollout=rollout,
            database=database,
            from_revision=None,
            to_revision=_UNKNOWN_REVISION,
            dry_run=dry_run,
            outcome=OUTCOME_BLOCKED,
            error=error,
        )
        return DatabaseMigrationResult(
            database=database,
            kind=TENANT_KIND,
            slug=slug,
            from_revision=None,
            to_revision=_UNKNOWN_REVISION,
            outcome=OUTCOME_BLOCKED,
            error=error,
            dry_run=dry_run,
        )

    if current not in known:
        error = "revisión inesperada; tenant bloqueado"
        _record(
            control_native,
            rollout=rollout,
            database=database,
            from_revision=current,
            to_revision=current,
            dry_run=dry_run,
            outcome=OUTCOME_BLOCKED,
            error=error,
        )
        return DatabaseMigrationResult(
            database=database,
            kind=TENANT_KIND,
            slug=slug,
            from_revision=current,
            to_revision=current,
            outcome=OUTCOME_BLOCKED,
            error=error,
            dry_run=dry_run,
        )

    if dry_run:
        _record(
            control_native,
            rollout=rollout,
            database=database,
            from_revision=current,
            to_revision=head,
            dry_run=True,
            outcome=OUTCOME_PLANNED,
            error=None,
        )
        return DatabaseMigrationResult(
            database=database,
            kind=TENANT_KIND,
            slug=slug,
            from_revision=current,
            to_revision=head,
            outcome=OUTCOME_PLANNED,
            error=None,
            dry_run=True,
        )

    if current == head:
        _record(
            control_native,
            rollout=rollout,
            database=database,
            from_revision=current,
            to_revision=head,
            dry_run=False,
            outcome=OUTCOME_SUCCESS,
            error=None,
        )
        return DatabaseMigrationResult(
            database=database,
            kind=TENANT_KIND,
            slug=slug,
            from_revision=current,
            to_revision=head,
            outcome=OUTCOME_SUCCESS,
            error=None,
            dry_run=False,
        )

    final_to: str
    final_error: str | None
    try:
        final_to = apply_tenant_chain(
            admin_url=admin_url,
            database=database,
            owner_role=owner_role,
        )
        final_outcome = OUTCOME_SUCCESS
        final_error = None
    except Exception as exc:
        final_outcome = OUTCOME_FAILED
        final_error = _safe_error(exc)
        try:
            final_to = (
                _current_revision(tenant_native) or _UNKNOWN_REVISION
            )
        except Exception:
            final_to = current or _UNKNOWN_REVISION
    _record(
        control_native,
        rollout=rollout,
        database=database,
        from_revision=current,
        to_revision=final_to,
        dry_run=False,
        outcome=final_outcome,
        error=final_error,
    )
    return DatabaseMigrationResult(
        database=database,
        kind=TENANT_KIND,
        slug=slug,
        from_revision=current,
        to_revision=final_to,
        outcome=final_outcome,
        error=final_error,
        dry_run=False,
    )


def _record_pending_tenant(
    control_native: str,
    *,
    admin_url: str,
    rollout: str,
    slug: str,
    database: str,
    dry_run: bool,
    error: str,
    outcome: str = OUTCOME_PENDING,
) -> DatabaseMigrationResult:
    try:
        current = _current_revision(
            _url_for_database(admin_url, database, "postgresql")
        )
    except Exception:
        current = None
    to_revision = current or _UNKNOWN_REVISION
    _record(
        control_native,
        rollout=rollout,
        database=database,
        from_revision=current,
        to_revision=to_revision,
        dry_run=dry_run,
        outcome=outcome,
        error=error,
    )
    return DatabaseMigrationResult(
        database=database,
        kind=TENANT_KIND,
        slug=slug,
        from_revision=current,
        to_revision=to_revision,
        outcome=outcome,
        error=error,
        dry_run=dry_run,
    )


def _new_rollout() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    return f"{stamp}-{uuid4().hex[:8]}"


def run_migrations(
    *,
    admin_url: str,
    control_url: str | None = None,
    tenant: str | None = None,
    all_tenants: bool = False,
    dry_run: bool = False,
    rollout: str | None = None,
    control_runtime_role: str = DEFAULT_CONTROL_RUNTIME_ROLE,
    owner_roles: Mapping[str, str] | None = None,
    timeout_seconds: int = 600,
) -> MigrationRunResult:
    """Aplica control primero y luego los tenants seleccionados.

    ``tenant`` selecciona un slug; ``all_tenants`` selecciona todos los
    registrados. Sin ambos se comporta como ``--all``. El dry-run solo
    escribe filas ``planned`` en el manifiesto.
    """
    if tenant is not None and all_tenants:
        raise MigrationError(
            "seleccione un tenant o todos, no ambos"
        )
    if tenant is not None:
        if _SLUG_RE.fullmatch(tenant) is None:
            raise MigrationError(f"tenant inválido: {tenant!r}")
    else:
        all_tenants = True

    rollout_id = rollout or _new_rollout()
    if _ROLLOUT_RE.fullmatch(rollout_id) is None:
        raise MigrationError(f"rollout inválido: {rollout_id!r}")

    target_control = control_url or CONTROL_DATABASE_URL
    control_native = _native_url(target_control)
    control_head, control_known = _script_info(
        "alembic_control.ini", "alembic_control"
    )
    tenant_head, tenant_known = _script_info("alembic.ini", "alembic")
    if tenant_head != EXPECTED_TENANT_REVISION:
        raise MigrationError(
            f"la cabeza de tenants {tenant_head!r} no coincide con "
            f"EXPECTED_TENANT_REVISION {EXPECTED_TENANT_REVISION!r}"
        )

    control_result = _migrate_control(
        control_url=target_control,
        control_native=control_native,
        rollout=rollout_id,
        head=control_head,
        known=control_known,
        dry_run=dry_run,
        control_runtime_role=control_runtime_role,
        timeout_seconds=timeout_seconds,
    )

    results: list[DatabaseMigrationResult] = [control_result]
    control_failed = control_result.outcome == OUTCOME_FAILED
    control_blocked = control_result.outcome == OUTCOME_BLOCKED

    try:
        tenants = _load_tenants(control_native, tenant)
    except Exception:
        if control_failed or control_blocked:
            return MigrationRunResult(
                rollout=rollout_id,
                dry_run=dry_run,
                results=tuple(results),
            )
        raise

    for slug, database in tenants:
        if control_failed or control_blocked:
            results.append(
                _record_pending_tenant(
                    control_native,
                    admin_url=admin_url,
                    rollout=rollout_id,
                    slug=slug,
                    database=database,
                    dry_run=dry_run,
                    error="control no migrado",
                )
            )
            continue
        if owner_roles is not None and slug in owner_roles:
            owner_role = owner_roles[slug]
            if _OWNER_RE.fullmatch(owner_role) is None:
                results.append(
                    _record_pending_tenant(
                        control_native,
                        admin_url=admin_url,
                        rollout=rollout_id,
                        slug=slug,
                        database=database,
                        dry_run=dry_run,
                        error="rol propietario inválido",
                        outcome=OUTCOME_FAILED,
                    )
                )
                continue
        else:
            try:
                owner_role = _default_owner_role(slug)
            except MigrationError as exc:
                results.append(
                    _record_pending_tenant(
                        control_native,
                        admin_url=admin_url,
                        rollout=rollout_id,
                        slug=slug,
                        database=database,
                        dry_run=dry_run,
                        error=_safe_error(exc),
                        outcome=OUTCOME_FAILED,
                    )
                )
                continue
        results.append(
            _migrate_tenant(
                admin_url=admin_url,
                control_native=control_native,
                rollout=rollout_id,
                slug=slug,
                database=database,
                head=tenant_head,
                known=tenant_known,
                dry_run=dry_run,
                owner_role=owner_role,
            )
        )

    return MigrationRunResult(
        rollout=rollout_id,
        dry_run=dry_run,
        results=tuple(results),
    )
