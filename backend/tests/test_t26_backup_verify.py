"""T26 (preparación) — procedimiento de respaldo y restauración aislada.

La ORIGEN es siempre un clúster efímero bajo /tmp/opencode con datos legados
sintéticos; nunca el clúster real, `p2` real ni `p2_test`. El restore usa otro
clúster efímero creado por el propio script (privado, sin TCP).
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any, Iterator

import psycopg
import pytest

from tests.helpers.cluster_temporal import cluster_temporal, pg_tool

BACKEND = Path(__file__).resolve().parents[1]
SCRIPT = BACKEND / "scripts" / "t26_backup_verify.py"
_spec = importlib.util.spec_from_file_location("t26_backup_verify", SCRIPT)
assert _spec and _spec.loader
bv = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bv)


@pytest.fixture(autouse=True)
def _never_real_database(monkeypatch: pytest.MonkeyPatch) -> None:
    real = psycopg.connect

    def guarded(*args: Any, **kwargs: Any) -> Any:
        blob = " ".join(map(str, args)) + " " + " ".join(f"{k}={v}" for k, v in kwargs.items())
        if any(t in blob for t in ("/var/run/postgresql", "p2_test", "127.0.0.1", "localhost")):
            raise AssertionError("an attempt to reach a real database was blocked")
        return real(*args, **kwargs)

    monkeypatch.setattr(psycopg, "connect", guarded)
    for name in list(os.environ):
        if name.upper().startswith("PG"):
            monkeypatch.delenv(name)


@pytest.fixture(scope="module")
def source() -> Iterator[dict[str, str]]:
    if pg_tool("initdb") is None:
        pytest.skip("binarios de PostgreSQL no disponibles")
    with cluster_temporal() as info:
        url = f"postgresql+psycopg://p2admin@/srcdb?host={info['sock']}"
        with psycopg.connect(info["admin_url"], autocommit=True) as conn:
            conn.execute("CREATE DATABASE srcdb")
        done = subprocess.run([sys.executable, "-m", "alembic", "-x", f"tenant_url={url}", "upgrade", "0030"],
                              cwd=BACKEND, env={**os.environ, "P2_DATABASE_URL": url},
                              capture_output=True, text=True)
        assert done.returncode == 0, done.stderr[-800:]
        with psycopg.connect(f"postgresql://p2admin@/srcdb?host={info['sock']}", autocommit=True) as c:
            c.execute("INSERT INTO administradores (actor_id) VALUES ('demo-operador')")
            c.execute("INSERT INTO equipos (nombre) VALUES ('Unidad A')")
            c.execute("INSERT INTO equipos_integrantes (equipo_id, usuario) SELECT equipo_id, 'TÉCNICO ÑANDÚ' FROM equipos")
            c.execute("INSERT INTO auditoria_eventos (usuario, tipo_accion, resultado) VALUES ('demo-operador','X','EXITO')")
        yield info


def argv(source: dict[str, str], out: Path, **over: str) -> list[str]:
    values = {"--source-host": source["sock"], "--source-user": "p2admin", "--source-db": "srcdb",
              "--out-dir": str(out)}
    values.update(over)
    return [x for pair in values.items() for x in pair]


@pytest.fixture
def out(tmp_path: Path) -> Path:
    path = tmp_path / "backups"
    path.mkdir()
    os.chmod(path, 0o700)
    return path


def test_backup_and_isolated_restore_pass_with_private_artifacts(
        source: dict[str, str], out: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert bv.main(argv(source, out)) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["passed"] and report["source_unchanged_during_backup"] and report["writes_to_source"] is False
    assert report["restore_comparison"]["passed"] and report["restore_comparison"]["differences"] == []
    (dump,) = out.glob("srcdb_*.dump")
    assert stat.S_IMODE(dump.stat().st_mode) == 0o600
    assert report["dump"]["sha256"] == hashlib.sha256(dump.read_bytes()).hexdigest()
    assert (out / f"{dump.name}.sha256").read_text().split()[0] == report["dump"]["sha256"]
    with psycopg.connect(f"postgresql://p2admin@/srcdb?host={source['sock']}") as c:
        expected = c.execute("SELECT count(*) FROM auditoria_eventos").fetchone()
    assert expected is not None and report["evidence"]["ledger"]["auditoria_eventos"]["count"] == expected[0] >= 1
    assert list(out.glob("restore_*")) == []  # clúster efímero eliminado
    text = (out / report["report_file"]).read_text()
    assert "password" not in text.lower() and "TÉCNICO" not in text and "demo-operador" not in text


def test_source_is_not_modified(source: dict[str, str], out: Path) -> None:
    def state() -> Any:
        with psycopg.connect(f"postgresql://p2admin@/srcdb?host={source['sock']}") as c:
            return c.execute("SELECT (SELECT count(*) FROM auditoria_eventos), "
                             "(SELECT version_num FROM alembic_version), "
                             "(SELECT count(*) FROM equipos_integrantes)").fetchone()
    before = state()
    assert bv.main(argv(source, out)) == 0
    assert state() == before


def test_restore_detects_a_tampered_dump(source: dict[str, str], out: Path,
                                         monkeypatch: pytest.MonkeyPatch) -> None:
    real = bv.restore_isolated

    def tampered(dump: Path, work: Path) -> dict[str, Any]:
        result: dict[str, Any] = real(dump, work)
        result["ledger"]["auditoria_eventos"]["count"] += 1
        return result

    monkeypatch.setattr(bv, "restore_isolated", tampered)
    assert bv.main(argv(source, out)) == 1


@pytest.mark.parametrize("bad", [
    {"--source-db": "other"}, {"--source-db": "p2_test"}, {"--source-host": "db.example.com"},
    {"--source-host": "localhost"}, {"--source-user": "nobody"},
])
def test_wrong_source_is_refused_without_artifacts(
        source: dict[str, str], out: Path, bad: dict[str, str]) -> None:
    assert bv.main(argv(source, out, **bad)) == 2
    assert list(out.iterdir()) == []


def test_unsafe_output_directories_and_environment_are_refused(
        source: dict[str, str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    loose = tmp_path / "loose"
    loose.mkdir()
    os.chmod(loose, 0o755)
    for bad in (loose, BACKEND / "scripts", tmp_path / "missing"):
        assert bv.main(argv(source, bad)) == 2  # type: ignore[arg-type]
    good = tmp_path / "ok"
    good.mkdir(mode=0o700)
    os.chmod(good, 0o700)
    monkeypatch.setenv("PGSERVICE", "prod")
    assert bv.main(argv(source, good)) == 2
    assert list(good.iterdir()) == []


def test_script_properties() -> None:
    source_text = SCRIPT.read_text()
    assert source_text.splitlines()[0] == "#!/usr/bin/env python3" and os.access(SCRIPT, os.X_OK)
    assert "--password" not in source_text and "DROP DATABASE" not in source_text
