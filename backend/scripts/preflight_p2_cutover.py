#!/usr/bin/env python3
"""Preflight de SOLO LECTURA para el cutover del `p2` real (S01 / T26, preparación).

Verifica, sin modificar ninguna base de datos, que el entorno coincide EXACTAMENTE
con la identidad aprobada (`PRODUCTION_PROFILE`) y deja un baseline previo privado:

1. Identidad del servidor y de la base (nombre `p2`, OID, system identifier,
   directorio de datos, socket, puerto, operador, listener, permisos, versión 18).
2. Propietario de `p2` = `p2admin`; revisión Alembic EXACTAMENTE `0030`; sin la
   columna/índice aditivos de 0031.
3. Quiescencia: ningún otro cliente conectado a `p2` ni a la base de control.
4. Base de control: ausente (OID `null` en el archivo) o con nombre, OID, propietario,
   system identifier y revisión exactamente `0001` en `public.alembic_version`;
   registro de la organización `dms_telecom` ausente o coherente con `p2`.
5. Volcado `--dump-file`: archivo regular privado, no vacío, cabecera `PGDMP` y reciente.
   Solo se valida el archivo y se registra su SHA-256; NO se ejecuta pg_dump ni
   pg_restore, de modo que NO prueba que el volcado sea restaurable.
6. Baseline previo (solo si todo lo anterior pasa), escrito en un directorio privado.

No hay URL, contraseñas ni opciones `--expect-*`: la identidad esperada es constante
de código y el archivo de destinos no admite secretos. Cualquier variable de entorno
`PG*` aborta la ejecución. Los informes contienen solo booleanos, conteos y huellas.

Para obtener el OID que debe atestiguar el propietario (solo lectura, como operador):
  SELECT oid FROM pg_database WHERE datname = 'p2';

Códigos de salida: 0 listo, 1 no listo, 2 error de uso/configuración.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import stat
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

BACKEND = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND.parent
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

import psycopg  # noqa: E402

from app.provisioning import production_target as pt  # noqa: E402

MAX_DUMP_AGE_SECONDS = 24 * 3600
DUMP_MAGIC = b"PGDMP"
ADDITIVE_COLUMN = ("equipos_integrantes", "account_id")
ADDITIVE_INDEX = "ix_equipos_integrantes_account_id"
REGISTRABLE_STATES = ("PROVISIONING", "FAILED")

_SETTINGS = (
    "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY",
    "SET LOCAL search_path = pg_catalog",
    "SET LOCAL statement_timeout = '15s'",
)

Connect = Callable[..., Any]


def _baseline_module() -> Any:
    path = Path(__file__).resolve().parent / "baseline_p2.py"
    spec = importlib.util.spec_from_file_location("baseline_p2", path)
    if spec is None or spec.loader is None:
        raise pt.ProductionTargetError("baseline module unavailable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def connect_kwargs(target: pt.ProductionTarget) -> dict[str, Any]:
    """Conexión solo por socket Unix, sin URL ni secretos y en modo solo lectura."""
    return {
        "host": target.socket, "port": target.port, "user": target.user,
        "dbname": target.database, "connect_timeout": 5, "autocommit": True,
        "options": "-c default_transaction_read_only=on",
        "application_name": "p2_t26_preflight",
    }


def _begin(conn: Any) -> None:
    for statement in _SETTINGS:
        conn.execute(statement)


# ---------------------------------------------------------------------------
# Comprobaciones puras sobre una conexión (probables con dobles)
# ---------------------------------------------------------------------------


def check_revision(conn: Any, expected: str) -> dict[str, Any]:
    rows = conn.execute("SELECT version_num FROM public.alembic_version").fetchall()
    observed = str(rows[0][0]) if len(rows) == 1 else None
    return {"passed": len(rows) == 1 and rows[0][0] == expected,  # igualdad exacta (F10)
            "expected": expected, "observed": observed, "rows": len(rows)}


def check_schema_unmigrated(conn: Any) -> dict[str, Any]:
    column = conn.execute(
        "SELECT count(*) FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid "
        "JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = 'public' "
        "AND c.relname = %s AND a.attname = %s AND a.attnum > 0 AND NOT a.attisdropped",
        ADDITIVE_COLUMN).fetchone()[0]
    index = conn.execute(
        "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
        "WHERE n.nspname = 'public' AND c.relname = %s AND c.relkind = 'i'",
        (ADDITIVE_INDEX,)).fetchone()[0]
    return {"passed": int(column) == 0 and int(index) == 0,
            "account_id_column_present": int(column) > 0,
            "account_id_index_present": int(index) > 0}


def check_sessions(conn: Any, database: str) -> dict[str, Any]:
    rows = conn.execute(
        "SELECT coalesce(usename, ''), count(*) FROM pg_stat_activity "
        "WHERE datname = %s AND backend_type = 'client backend' "
        "AND pid <> pg_backend_pid() GROUP BY 1 ORDER BY 1", (database,)).fetchall()
    return {"quiescent": not rows, "other_sessions": sum(int(r[1]) for r in rows),
            "roles": {str(r[0]): int(r[1]) for r in rows}}


def check_owner(conn: Any, expected_owner: str) -> dict[str, Any]:
    row = conn.execute(
        "SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname = current_database()"
    ).fetchone()
    return {"passed": row is not None and row[0] == expected_owner, "expected": expected_owner}


def check_dump(path: str, *, now: float | None = None) -> dict[str, Any]:
    """Valida el archivo; no ejecuta herramientas PostgreSQL ni demuestra restaurabilidad.

    Lectura en flujo (el volcado puede ser grande): sin symlinks, regular, propio y
    sin acceso de grupo/otros, no vacío, con cabecera PGDMP y reciente.
    """
    current = time.time() if now is None else now
    result: dict[str, Any] = {"passed": False, "restore_verified": False}
    try:
        if not os.path.isabs(path):
            raise OSError("relative path")
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0))
    except (OSError, ValueError, TypeError):
        result["error"] = "dump file is missing, unsafe or not private"
        return result
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_size <= 0 or info.st_uid != os.geteuid()
                or info.st_mode & 0o077):
            result["error"] = "dump file is missing, unsafe or not private"
            return result
        digest = hashlib.sha256()
        header = b""
        with os.fdopen(fd, "rb", closefd=False) as stream:
            while chunk := stream.read(1024 * 1024):
                if not header:
                    header = chunk[:5]
                digest.update(chunk)
    finally:
        os.close(fd)
    age = current - info.st_mtime
    result.update({
        "bytes": info.st_size, "sha256": digest.hexdigest(),
        "pgdump_header": header == DUMP_MAGIC,
        "age_seconds": int(age), "fresh": -60 <= age <= MAX_DUMP_AGE_SECONDS,
    })
    result["passed"] = bool(result["pgdump_header"] and result["fresh"])
    return result


def check_control(
    tenant_conn: Any, tenant: pt.ProductionTarget, control: pt.ProductionTarget,
    connect: Connect, profile: pt.ProductionProfile, *, require_quiescence: bool = True,
) -> dict[str, Any]:
    row = tenant_conn.execute(
        "SELECT oid::bigint, pg_get_userbyid(datdba) FROM pg_database WHERE datname = %s",
        (control.database,)).fetchone()
    if control.database_oid is None:  # el propietario declara que aún no existe
        return {"passed": row is None, "expected_state": "absent",
                "state": "absent" if row is None else "present"}
    result: dict[str, Any] = {"passed": False, "expected_state": "initialized",
                              "state": "absent" if row is None else "present"}
    if row is None or int(row[0]) != control.database_oid or row[1] != control.user:
        result["identity_matches"] = False
        return result
    with connect(**connect_kwargs(control)) as conn:
        pt.verify_identity(conn, control, profile)
        with conn.transaction(force_rollback=True):
            _begin(conn)
            revision = check_revision(conn, profile.control_revision)
            sessions = check_sessions(conn, control.database)
            registry = conn.execute(
                "SELECT slug, db_name, state FROM public.organizations "
                "WHERE slug = %s OR db_name = %s", (profile.slug, tenant.database)).fetchall()
    coherent = (not registry) or (len(registry) == 1 and tuple(registry[0][:2]) == (
        profile.slug, tenant.database) and registry[0][2] in REGISTRABLE_STATES)
    result.update({
        "identity_matches": True, "revision": revision, "sessions": sessions,
        "registry": {"rows": len(registry), "coherent": coherent,
                     "state": registry[0][2] if len(registry) == 1 else None},
        "passed": bool(revision["passed"] and coherent
                       and (sessions["quiescent"] or not require_quiescence)),
    })
    return result


# ---------------------------------------------------------------------------
# Orquestación
# ---------------------------------------------------------------------------


REQUIRED_CHECKS = ("identity", "owner", "revision", "schema_unmigrated", "sessions",
                   "control", "dump")


def _all_ok(checks: dict[str, Any], require_quiescence: bool) -> bool:
    """Todas las comprobaciones obligatorias presentes y aprobadas; ninguna ajena fallida."""
    for name in REQUIRED_CHECKS:
        check = checks.get(name)
        if check is None:
            return False
        if name == "sessions":
            if require_quiescence and not check["quiescent"]:
                return False
        elif not check.get("passed", False):
            return False
    return all(c.get("passed", True) for n, c in checks.items() if n not in REQUIRED_CHECKS)


def run_preflight(
    targets: pt.ProductionTargets, *, out_dir: str, dump_file: str,
    allow_sessions: bool = False, connect: Connect | None = None,
    now: float | None = None,
) -> dict[str, Any]:
    connect = connect or psycopg.connect
    profile = pt.PRODUCTION_PROFILE
    pt.reject_environment_overrides()
    targets = pt.validate_production_targets(targets, profile, control_oid_optional=True)
    out = pt.private_output_dir(out_dir, repo_root=REPO_ROOT)
    tenant = targets.tenant
    stamp = datetime.fromtimestamp(time.time() if now is None else now, timezone.utc).strftime(
        "%Y%m%dT%H%M%SZ")
    report: dict[str, Any] = {
        "format": 1, "mode": "inspection" if allow_sessions else "cutover",
        "target": {"database": tenant.database, "database_oid": tenant.database_oid,
                   "system_identifier": tenant.system_identifier},
        "checks": {}, "writes_performed": False, "credentials_in_report": False,
    }
    checks: dict[str, Any] = report["checks"]
    checks["dump"] = check_dump(dump_file, now=now)
    baseline: dict[str, Any] | None = None
    require_quiescence = not allow_sessions
    try:
        with connect(**connect_kwargs(tenant)) as conn:
            try:
                pt.verify_identity(conn, tenant, profile)
                checks["identity"] = {"passed": True}
            except pt.ProductionTargetError:
                checks["identity"] = {"passed": False}  # sin más consultas (fail-closed)
            if checks["identity"]["passed"]:
                with conn.transaction(force_rollback=True):
                    _begin(conn)
                    checks["owner"] = check_owner(conn, profile.owner_role)
                    checks["revision"] = check_revision(conn, profile.legacy_revision)
                    checks["schema_unmigrated"] = check_schema_unmigrated(conn)
                    checks["sessions"] = check_sessions(conn, tenant.database)
                    checks["control"] = check_control(
                        conn, tenant, targets.control, connect, profile,
                        require_quiescence=require_quiescence)
                if require_quiescence and _all_ok(checks, require_quiescence):
                    # Baseline propio: transacción separada de las comprobaciones (F3).
                    baseline = _baseline_module().capture(conn, expect_database=tenant.database)
                    with conn.transaction(force_rollback=True):
                        _begin(conn)  # quiescencia también tras la captura
                        checks["sessions_after_capture"] = {"passed": check_sessions(
                            conn, tenant.database)["quiescent"]}
    except (psycopg.Error, SystemExit, pt.ProductionTargetError) as exc:
        checks["database_access"] = {"passed": False, "error_type": type(exc).__name__}
    passed_all = _all_ok(checks, require_quiescence)
    report["passed"] = passed_all
    report["cutover_ready"] = False
    if passed_all and baseline is not None and not allow_sessions:
        module = _baseline_module()
        baseline_path = out / f"p2_cutover_baseline_{stamp}.json"
        module._write_new(str(baseline_path), baseline)
        digest = hashlib.sha256(baseline_path.read_bytes()).hexdigest()
        report["baseline"] = {"written": True, "file": baseline_path.name, "sha256": digest,
                              "tables": len(baseline["tables"]),
                              "revision": baseline["revision"]}
        report["cutover_ready"] = True
    else:
        report["baseline"] = {"written": False}
    report_path = out / f"p2_cutover_preflight_{stamp}.json"
    _baseline_module()._write_new(str(report_path), report)
    report["report_file"] = report_path.name
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--production-targets", required=True,
                        help="archivo JSON de identidades atestiguadas (sin secretos)")
    parser.add_argument("--out-dir", required=True,
                        help="directorio privado 0700 fuera del repositorio")
    parser.add_argument("--dump-file", required=True,
                        help="volcado reciente a validar (no se ejecuta pg_dump/pg_restore)")
    parser.add_argument("--allow-sessions", action="store_true",
                        help="solo inspección previa: no exige quiescencia ni escribe baseline")
    args = parser.parse_args(argv)
    try:
        targets = pt.load_production_targets(args.production_targets)
        report = run_preflight(targets, out_dir=args.out_dir, dump_file=args.dump_file,
                               allow_sessions=args.allow_sessions)
    except (pt.ProductionTargetError, OSError, FileExistsError) as exc:
        message = str(exc) if isinstance(exc, pt.ProductionTargetError) else type(exc).__name__
        print(f"ERROR: {message}", file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    if report["mode"] == "inspection":
        print("INSPECTION ONLY: not cutover ready.", file=sys.stderr)
        return 0 if report["passed"] else 1
    return 0 if report["cutover_ready"] else 1


if __name__ == "__main__":
    sys.exit(main())
