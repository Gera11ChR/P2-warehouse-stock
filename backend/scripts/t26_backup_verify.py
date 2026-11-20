#!/usr/bin/env python3
"""Backup local de una base + restauración AISLADA y verificación (S01 / T26, preparación).

Procedimiento mínimo, sin Internet y con herramientas PostgreSQL locales:

1. Valida el directorio de salida (absoluto, 0700, propio, fuera del repositorio).
2. Baseline de solo lectura de la ORIGEN, `pg_dump -Fc` (consistente, solo lectura),
   y segundo baseline: deben ser idénticos (la base no cambió durante el respaldo).
3. El volcado queda 0600 con SHA-256; `pg_restore --list` valida el archivo.
4. Crea un clúster PostgreSQL EFÍMERO y privado (`initdb` por socket Unix, sin TCP) dentro
   del directorio de salida, restaura allí y compara el baseline restaurado con el de
   origen en modo ESTRICTO (esquema, filas, ledger ordenado, stock, secuencias).
5. Detiene y borra el clúster efímero; conserva volcado, SHA-256 e informe.

No escribe en la origen, no usa `p2_test`, no cambia roles ni autenticación. La
contraseña nunca se pasa por argumentos: use autenticación peer/socket o su propio
PGPASSFILE. El informe no contiene credenciales ni valores de filas.

Códigos de salida: 0 verificación PASS, 1 FAIL, 2 error de uso.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BACKEND = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND.parent
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

import psycopg  # noqa: E402

from app.provisioning import production_target as pt  # noqa: E402

PG_BIN = Path("/usr/lib/postgresql/18/bin")
DUMP_MAGIC = b"PGDMP"
RESTORE_DB = "p2_restore_check"
FORBIDDEN_SOURCES = frozenset({"p2_test", "postgres", "template0", "template1"})


class BackupError(RuntimeError):
    """Fallo controlado con mensaje sin credenciales."""


def _baseline() -> Any:
    path = Path(__file__).resolve().parent / "baseline_p2.py"
    spec = importlib.util.spec_from_file_location("baseline_p2", path)
    if spec is None or spec.loader is None:
        raise BackupError("baseline module unavailable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _tool(name: str) -> str:
    path = PG_BIN / name
    if not path.is_file() or not os.access(path, os.X_OK):
        raise BackupError(f"PostgreSQL tool unavailable: {name}")
    return str(path)


def _env() -> dict[str, str]:
    env = {"PATH": f"{PG_BIN}:/usr/bin:/bin", "LC_ALL": "C", "PGCONNECT_TIMEOUT": "5",
           "PGAPPNAME": "p2_t26_backup_verify"}
    if os.environ.get("PGPASSFILE"):  # único canal de contraseña permitido (archivo del operador)
        env["PGPASSFILE"] = os.environ["PGPASSFILE"]
    return env


def _run(cmd: list[str], *, timeout: int = 600) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, env=_env(), capture_output=True, text=True, timeout=timeout,
                          check=False, stdin=subprocess.DEVNULL)


def _source_kwargs(a: argparse.Namespace) -> dict[str, Any]:
    return {"host": a.source_host, "port": a.source_port, "user": a.source_user,
            "dbname": a.source_db, "connect_timeout": 5, "autocommit": True,
            "options": "-c default_transaction_read_only=on",
            "application_name": "p2_t26_backup_verify"}


def capture_source(a: argparse.Namespace) -> dict[str, Any]:
    with psycopg.connect(**_source_kwargs(a)) as conn:
        try:
            captured: dict[str, Any] = _baseline().capture(conn, expect_database=a.source_db)
        except SystemExit:
            raise BackupError("source database is not the expected one") from None
        return captured


def source_facts(a: argparse.Namespace) -> dict[str, Any]:
    with psycopg.connect(**_source_kwargs(a)) as conn, conn.transaction(force_rollback=True):
        row = conn.execute(
            "SELECT current_database(), session_user, "
            "(SELECT oid::bigint FROM pg_database WHERE datname = current_database()), "
            "pg_is_in_recovery(), current_setting('server_version_num')::int").fetchone()
        assert row is not None
        return {"database": row[0], "session_user": row[1], "database_oid": row[2],
                "in_recovery": row[3], "server_version_num": row[4]}


def dump_source(a: argparse.Namespace, dump_path: Path) -> dict[str, Any]:
    cmd = [_tool("pg_dump"), "-Fc", "-Z", "6", "--no-password", "-h", a.source_host,
           "-p", str(a.source_port), "-U", a.source_user, "-d", a.source_db, "-f", str(dump_path)]
    old = os.umask(0o077)
    try:
        done = _run(cmd)
    finally:
        os.umask(old)
    if done.returncode != 0:
        dump_path.unlink(missing_ok=True)
        raise BackupError("pg_dump failed (no credentials are shown)")
    os.chmod(dump_path, 0o600)
    data = dump_path.read_bytes()
    listing = _run([_tool("pg_restore"), "--list", str(dump_path)])
    if data[:5] != DUMP_MAGIC or listing.returncode != 0:
        raise BackupError("the dump is not a valid custom-format archive")
    return {"file": dump_path.name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
            "mode": oct(stat.S_IMODE(dump_path.stat().st_mode)),
            "toc_entries": sum(1 for line in listing.stdout.splitlines() if line and line[0] != ";")}


def restore_isolated(dump_path: Path, work: Path) -> dict[str, Any]:
    """Restaura en un clúster efímero privado (sin TCP) y devuelve su baseline."""
    data, sock = work / "data", work / "sock"
    data.mkdir(mode=0o700)
    sock.mkdir(mode=0o700)
    user = "p2admin"
    started = False
    try:
        done = _run([_tool("initdb"), "-D", str(data), "-U", user, "--auth=trust",
                     "--encoding=UTF8", "--locale=C"])
        if done.returncode != 0:
            raise BackupError("initdb failed")
        done = _run([_tool("pg_ctl"), "-D", str(data), "-l", str(work / "postgres.log"), "-o",
                     f"-k {sock} -c listen_addresses='' -c unix_socket_permissions=0700",
                     "-w", "start"])
        if done.returncode != 0:
            raise BackupError("isolated cluster did not start")
        started = True
        base = ["-h", str(sock), "-U", user]
        if _run([_tool("createdb"), *base, RESTORE_DB]).returncode != 0:
            raise BackupError("could not create the isolated restore database")
        restored = _run([_tool("pg_restore"), "--no-owner", "--no-acl", "--exit-on-error",
                         *base, "-d", RESTORE_DB, str(dump_path)])
        if restored.returncode != 0:
            raise BackupError("pg_restore into the isolated cluster failed")
        with psycopg.connect(host=str(sock), user=user, dbname=RESTORE_DB, autocommit=True,
                             connect_timeout=5) as conn:
            result: dict[str, Any] = _baseline().capture(conn, expect_database=RESTORE_DB)
            return result
    finally:
        if started:
            _run([_tool("pg_ctl"), "-D", str(data), "-m", "fast", "-w", "stop"], timeout=120)


def verify(a: argparse.Namespace) -> dict[str, Any]:
    pt.reject_environment_overrides({k: v for k, v in os.environ.items() if k != "PGPASSFILE"})
    if a.source_db in FORBIDDEN_SOURCES:
        raise BackupError("this source database is not allowed")
    out = pt.private_output_dir(a.out_dir, repo_root=REPO_ROOT)
    if a.source_host != str(a.source_host) or not (a.source_host.startswith("/") or a.source_host in ("127.0.0.1",)):
        raise BackupError("source host must be a local Unix socket directory or 127.0.0.1")
    stamp = datetime.fromtimestamp(time.time(), timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dump_path = out / f"{a.source_db}_{stamp}.dump"
    if dump_path.exists():
        raise BackupError("output file already exists")
    report: dict[str, Any] = {"format": 1, "source": source_facts(a), "writes_to_source": False,
                              "credentials_in_report": False, "restore_database": RESTORE_DB}
    if report["source"]["database"] != a.source_db or report["source"]["in_recovery"]:
        raise BackupError("source identity mismatch")
    before = capture_source(a)
    report["dump"] = dump_source(a, dump_path)
    after = capture_source(a)
    module = _baseline()
    unchanged = module.compare(before, after, strict=True)
    report["source_unchanged_during_backup"] = unchanged["passed"]
    work = Path(tempfile.mkdtemp(prefix="restore_", dir=out))
    try:
        restored = restore_isolated(dump_path, work)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    outcome = module.compare(before, restored, strict=True)
    report["restore_comparison"] = {"passed": outcome["passed"], "differences": outcome["differences"],
                                    "semantic_check_equivalences": outcome["semantic_check_equivalences"]}
    report["evidence"] = {"tables": len(before["tables"]), "revision": before["revision"],
                          "ledger": before["ledger"], "stock": before["stock"],
                          "rows_total": sum(r["count"] for r in before["rows"].values())}
    report["passed"] = bool(unchanged["passed"] and outcome["passed"])
    report_path = out / f"{a.source_db}_{stamp}.verification.json"
    module._write_new(str(report_path), report)
    (out / f"{dump_path.name}.sha256").write_text(
        f"{report['dump']['sha256']}  {dump_path.name}\n", encoding="utf-8")
    os.chmod(out / f"{dump_path.name}.sha256", 0o600)
    report["report_file"] = report_path.name
    return report


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    p.add_argument("--source-host", required=True, help="directorio del socket Unix o 127.0.0.1")
    p.add_argument("--source-port", type=int, default=5432)
    p.add_argument("--source-user", required=True)
    p.add_argument("--source-db", required=True)
    p.add_argument("--out-dir", required=True, help="directorio privado 0700 fuera del repositorio")
    args = p.parse_args(argv)
    try:
        report = verify(args)
    except (BackupError, pt.ProductionTargetError, psycopg.Error, OSError, subprocess.TimeoutExpired) as exc:
        message = str(exc) if isinstance(exc, (BackupError, pt.ProductionTargetError)) else type(exc).__name__
        print(f"ERROR: {message}", file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
