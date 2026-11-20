"""T26 (preparación) — preflight de solo lectura y adopción de producción.

Parte unitaria: comprobaciones con dobles de conexión y análisis estático.
Parte de integración: clúster PostgreSQL EFÍMERO bajo /tmp/opencode con una base
`p2` propiedad de `p2admin`, migrada a 0030 y sembrada con datos legados
sintéticos (forma realista). Nunca se usa el clúster real, el `p2` real ni
`p2_test`: el perfil de producción se sustituye SOLO en estas pruebas por la
identidad del clúster efímero y un guard bloquea conexiones al socket real,
`p2_test` y loopback. Los volcados son archivos sintéticos con cabecera PGDMP
(el preflight no ejecuta pg_dump/pg_restore).
"""

from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Iterator
from unittest.mock import patch

import psycopg
import pytest

from app.provisioning import adopt as ad
from app.provisioning import production_target as pt
from app.provisioning.cli import init_control
from tests.helpers.cluster_temporal import cluster_temporal, pg_tool

BACKEND = Path(__file__).resolve().parents[1]
SCRIPT = BACKEND / "scripts" / "preflight_p2_cutover.py"
_spec = importlib.util.spec_from_file_location("preflight_p2_cutover", SCRIPT)
assert _spec and _spec.loader
pf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pf)
_bspec = importlib.util.spec_from_file_location("baseline_p2_t26", BACKEND / "scripts" / "baseline_p2.py")
assert _bspec and _bspec.loader
baseline_p2 = importlib.util.module_from_spec(_bspec)
_bspec.loader.exec_module(baseline_p2)

REAL_PROFILE = pt.PRODUCTION_PROFILE
TECH = "TÉCNICO ÑANDÚ"
TECH_VARIANT = "técnico ñandú"


@pytest.fixture(autouse=True)
def _never_real_database(monkeypatch: pytest.MonkeyPatch) -> None:
    real = psycopg.connect

    def guarded(*args: Any, **kwargs: Any) -> Any:
        blob = " ".join(map(str, args)) + " " + " ".join(f"{k}={v}" for k, v in kwargs.items())
        if any(token in blob for token in ("/var/run/postgresql", "p2_test", "127.0.0.1", "localhost")):
            raise AssertionError("an attempt to reach a real database was blocked")
        return real(*args, **kwargs)

    monkeypatch.setattr(psycopg, "connect", guarded)
    for name in list(os.environ):
        if name.upper().startswith("PG"):
            monkeypatch.delenv(name)


# ---------------------------------------------------------------------------
# Unitarias: comprobaciones con dobles
# ---------------------------------------------------------------------------


class Rows:
    def __init__(self, rows: list[tuple[Any, ...]]) -> None:
        self.rows = rows

    def fetchall(self) -> list[tuple[Any, ...]]:
        return self.rows

    def fetchone(self) -> tuple[Any, ...] | None:
        return self.rows[0] if self.rows else None


class ScriptedConn:
    """Responde por fragmento de SQL; registra todo y rechaza escrituras."""

    def __init__(self, script: dict[str, list[tuple[Any, ...]]]) -> None:
        self.script = script
        self.statements: list[str] = []

    def execute(self, statement: str, params: Any = None) -> Rows:
        self.statements.append(statement)
        assert not re.search(r"\b(INSERT|UPDATE|DELETE|ALTER|CREATE|DROP|TRUNCATE|GRANT|REVOKE)\b", statement)
        for fragment, rows in self.script.items():
            if fragment in statement:
                return Rows(rows)
        raise AssertionError(f"unexpected SQL: {statement}")


@pytest.mark.parametrize("rows,passed", [
    ([("0030",)], True), ([("0031",)], False), ([("0030_x",)], False), ([("00300",)], False),
    ([(" 0030",)], False), ([("0030 ",)], False), ([("",)], False), ([], False),
    ([("0030",), ("0031",)], False), ([("0030",), ("0030",)], False),
])
def test_revision_comparison_is_exact(rows: list[tuple[Any, ...]], passed: bool) -> None:
    assert pf.check_revision(ScriptedConn({"alembic_version": rows}), "0030")["passed"] is passed


@pytest.mark.parametrize("column,index,passed", [(0, 0, True), (1, 0, False), (0, 1, False), (1, 1, False)])
def test_schema_must_not_contain_the_0031_additions(column: int, index: int, passed: bool) -> None:
    conn = ScriptedConn({"pg_attribute": [(column,)], "pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE": [(index,)]})
    assert pf.check_schema_unmigrated(conn)["passed"] is passed


def test_sessions_report_only_counts_and_role_names() -> None:
    clear = pf.check_sessions(ScriptedConn({"pg_stat_activity": []}), "p2")
    busy = pf.check_sessions(ScriptedConn({"pg_stat_activity": [("dms_p2_rt", 2), ("p2admin", 1)]}), "p2")
    assert clear["quiescent"] is True and busy == {
        "quiescent": False, "other_sessions": 3, "roles": {"dms_p2_rt": 2, "p2admin": 1}}


@pytest.mark.parametrize("owner,passed", [("p2admin", True), ("postgres", False), ("P2ADMIN", False), (None, False)])
def test_owner_check(owner: str | None, passed: bool) -> None:
    rows: list[tuple[Any, ...]] = [] if owner is None else [(owner,)]
    assert pf.check_owner(ScriptedConn({"pg_get_userbyid": rows}), "p2admin")["passed"] is passed


def make_dump(path: Path, content: bytes = b"PGDMP" + b"\0" * 64, mode: int = 0o600,
              age: float = 60) -> str:
    path.write_bytes(content)
    os.chmod(path, mode)
    stamp = time.time() - age
    os.utime(path, (stamp, stamp))
    return str(path)


def test_dump_validation(tmp_path: Path) -> None:
    good = pf.check_dump(make_dump(tmp_path / "ok.dump"))
    assert good["passed"] and good["restore_verified"] is False and len(good["sha256"]) == 64
    link = tmp_path / "link.dump"
    link.symlink_to(tmp_path / "ok.dump")
    cases = {
        "missing": str(tmp_path / "absent.dump"), "symlink": str(link), "directory": str(tmp_path),
        "relative": "ok.dump",
        "group_readable": make_dump(tmp_path / "g.dump", mode=0o640),
        "world_readable": make_dump(tmp_path / "w.dump", mode=0o644),
        "empty": make_dump(tmp_path / "e.dump", content=b""),
        "bad_header": make_dump(tmp_path / "h.dump", content=b"-- plain sql dump\n"),
        "stale": make_dump(tmp_path / "s.dump", age=3 * 24 * 3600),
        "future": make_dump(tmp_path / "f.dump", age=-3600),
    }
    for name, path in cases.items():
        assert pf.check_dump(path)["passed"] is False, name
    assert "sha256" not in pf.check_dump(cases["missing"])


def test_script_is_a_python_executable_without_overridable_identity_or_write_sql() -> None:
    source = SCRIPT.read_text(encoding="utf-8")
    assert source.splitlines()[0] == "#!/usr/bin/env python3"  # F9
    assert os.access(SCRIPT, os.X_OK)
    options = set(re.findall(r'add_argument\(\s*"(--[a-z-]+)"', source))
    assert options == {"--production-targets", "--out-dir", "--dump-file", "--allow-sessions"}
    tree = ast.parse(source)
    docstring = ast.get_docstring(tree)
    assert docstring
    code = source.replace(docstring, "")
    assert "--expect" not in code and "--url" not in code and "getenv" not in code
    imported = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    imported |= {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
    assert not {"subprocess", "shlex", "pty"} & imported  # no ejecuta pg_dump/pg_restore ni procesos
    assert not re.search(r"\bos\.(system|popen|exec\w*|spawn\w*)\b", code)
    strings = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
               and n.value != docstring]
    writers = re.compile(r"\b(INSERT|UPDATE|DELETE|ALTER|CREATE|DROP|TRUNCATE|GRANT|REVOKE|COPY|VACUUM)\b")
    assert not [s for s in strings if writers.search(s)]
    proc = subprocess.run([sys.executable, str(SCRIPT), "--help"], capture_output=True, text=True,
                          env={"PATH": os.environ.get("PATH", "")})
    assert proc.returncode == 0 and "--expect" not in proc.stdout


def test_cli_rejects_missing_arguments_and_unknown_overrides() -> None:
    for argv in ([], ["--production-targets", "t"], ["--production-targets", "t", "--out-dir", "o",
                                                       "--dump-file", "d", "--expect-database", "x"]):
        with pytest.raises(SystemExit) as exc:
            pf.main(argv)
        assert exc.value.code == 2


def test_run_preflight_validates_before_any_connection(tmp_path: Path) -> None:
    def never(**kwargs: Any) -> Any:
        raise AssertionError("no connection allowed")

    out = tmp_path / "out"
    out.mkdir(mode=0o700)
    os.chmod(out, 0o700)
    bad = pt.ProductionTargets(
        pt.ProductionTarget("p2_test", 1, REAL_PROFILE.system_identifier, REAL_PROFILE.data_directory,
                            REAL_PROFILE.socket, REAL_PROFILE.port, "op", "*", "0777"),
        pt.ProductionTarget(REAL_PROFILE.control_database, None, REAL_PROFILE.system_identifier,
                            REAL_PROFILE.data_directory, REAL_PROFILE.socket, REAL_PROFILE.port,
                            "op", "*", "0777"),
        pt.RuntimeEndpoint("127.0.0.1", 5432, "p2", "dms_p2_rt"))
    with pytest.raises(pt.ProductionTargetError):
        pf.run_preflight(bad, out_dir=str(out), dump_file="d", connect=never)
    good = replace(bad, tenant=replace(bad.tenant, database="p2"))
    with pytest.raises(pt.ProductionTargetError):
        pf.run_preflight(good, out_dir=str(out) + "/", dump_file="d", connect=never)
    with patch.dict(os.environ, {"PGSERVICE": "prod"}), pytest.raises(pt.ProductionTargetError):
        pf.run_preflight(good, out_dir=str(out), dump_file="d", connect=never)
    assert list(out.iterdir()) == []


def test_connection_arguments_carry_no_secret_and_force_read_only() -> None:
    target = pt.ProductionTarget("p2", 1, "1", "/d", "/s", 5432, "op", "", "0700")
    kwargs = pf.connect_kwargs(target)
    assert set(kwargs) == {"host", "port", "user", "dbname", "connect_timeout", "autocommit",
                           "options", "application_name"}
    assert "default_transaction_read_only=on" in kwargs["options"]
    assert kwargs["host"] == "/s"


# ---------------------------------------------------------------------------
# Integración: clúster efímero con `p2` realista
# ---------------------------------------------------------------------------


@dataclass
class Lab:
    sock: str
    admin_url: str
    system_id: str
    data_dir: str
    counter: int = 0

    def url(self, database: str) -> str:
        return f"postgresql://p2admin@/{database}?host={self.sock}"

    def sql(self, database: str, query: str, params: tuple[Any, ...] = ()) -> list[tuple[Any, ...]]:
        with psycopg.connect(self.url(database), autocommit=True) as conn:
            cur = conn.execute(query, params)  # type: ignore[arg-type]
            return cur.fetchall() if cur.description else []

    def reset(self, *, control: bool) -> None:
        with psycopg.connect(self.admin_url, autocommit=True) as conn:
            for name in ("p2", "dms_control"):
                conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
            conn.execute("CREATE DATABASE p2 TEMPLATE p2_t26_tpl OWNER p2admin")
        if control:
            init_control(admin_url=self.admin_url,
                         control_url=f"postgresql+psycopg://p2admin@/dms_control?host={self.sock}")

    def oid(self, database: str) -> int | None:
        rows = self.sql("postgres", "SELECT oid::bigint FROM pg_database WHERE datname=%s", (database,))
        return int(rows[0][0]) if rows else None

    def targets(self, *, control_oid: int | None | str = "auto") -> pt.ProductionTargets:
        base = dict(system_identifier=self.system_id, data_directory=self.data_dir, socket=self.sock,
                    port=5432, user="p2admin", listener="", socket_permissions="0700")
        oid = self.oid("dms_control") if control_oid == "auto" else control_oid
        return pt.ProductionTargets(
            pt.ProductionTarget(database="p2", database_oid=self.oid("p2"), **base),  # type: ignore[arg-type]
            pt.ProductionTarget(database="dms_control", database_oid=oid, **base),  # type: ignore[arg-type]
            pt.RuntimeEndpoint(REAL_PROFILE.runtime_host, REAL_PROFILE.runtime_port, "p2", "dms_p2_rt"))


def _seed(lab: Lab) -> None:
    q = lambda s, p=(): lab.sql("p2_t26_tpl", s, p)  # noqa: E731
    q("INSERT INTO administradores (actor_id) VALUES ('demo-operador')")
    q("INSERT INTO secciones (nombre, tipo) VALUES ('General T26', 'GENERAL') ON CONFLICT DO NOTHING")
    q("INSERT INTO actor_almacen_scopes (actor_id, almacen_id) "
      "SELECT 'demo-operador', almacen_id FROM secciones LIMIT 1")
    q("INSERT INTO equipos (nombre) VALUES ('Unidad A'), ('Unidad B')")
    q("INSERT INTO equipos_integrantes (equipo_id, usuario) SELECT equipo_id, %s FROM equipos", (TECH,))
    q("INSERT INTO equipos_integrantes (equipo_id, usuario) "
      "SELECT min(equipo_id), unnest(ARRAY[%s, 'demo-operador', 'Test 1']) FROM equipos", (TECH_VARIANT,))
    q("INSERT INTO auditoria_eventos (usuario, tipo_accion, resultado) VALUES "
      "('demo-operador', 'X', 'EXITO'), ('p2admin', 'X', 'EXITO'), ('migracion-0028', 'X', 'EXITO')")


@pytest.fixture(scope="module")
def lab() -> Iterator[Lab]:
    if pg_tool("initdb") is None or pg_tool("pg_ctl") is None:
        pytest.skip("binarios de PostgreSQL no disponibles")
    with cluster_temporal() as info:
        assert info["sock"].startswith("/tmp/opencode/")
        world = Lab(info["sock"], info["admin_url"], "", "")
        with psycopg.connect(world.admin_url, autocommit=True) as conn:
            conn.execute("CREATE DATABASE p2_t26_tpl TEMPLATE template0")
        url = f"postgresql+psycopg://p2admin@/p2_t26_tpl?host={world.sock}"
        done = subprocess.run(
            [sys.executable, "-m", "alembic", "-x", f"tenant_url={url}", "upgrade", "0030"],
            cwd=BACKEND, env={**os.environ, "P2_DATABASE_URL": url}, capture_output=True, text=True)
        assert done.returncode == 0, done.stderr[-1500:]
        _seed(world)
        system_id, data_dir = world.sql("postgres",
            "SELECT (SELECT system_identifier::text FROM pg_control_system()), "
            "current_setting('data_directory')")[0]
        assert system_id != REAL_PROFILE.system_identifier
        world.system_id, world.data_dir = str(system_id), str(data_dir)
        yield world


@pytest.fixture
def prod(lab: Lab, monkeypatch: pytest.MonkeyPatch) -> Lab:
    """Perfil de producción sustituido SOLO aquí por la identidad del clúster efímero."""
    monkeypatch.setattr(pt, "PRODUCTION_PROFILE", replace(
        REAL_PROFILE, system_identifier=lab.system_id, data_directory=lab.data_dir,
        socket=lab.sock, port=5432))
    lab.reset(control=False)
    return lab


@pytest.fixture
def out_dir(tmp_path: Path) -> Path:
    out = tmp_path / "out"
    out.mkdir()
    os.chmod(out, 0o700)
    return out


@pytest.fixture
def dump(tmp_path: Path) -> str:
    return make_dump(tmp_path / "p2.dump")


def run(lab: Lab, out_dir: Path, dump: str, *, targets: pt.ProductionTargets | None = None,
        **kw: Any) -> dict[str, Any]:
    return pf.run_preflight(targets or lab.targets(), out_dir=str(out_dir), dump_file=dump, **kw)


def baselines(out_dir: Path) -> list[Path]:
    return sorted(out_dir.glob("p2_cutover_baseline_*.json"))


def assert_not_ready(report: dict[str, Any], out_dir: Path) -> None:
    assert report["passed"] is False and report["cutover_ready"] is False
    assert report["baseline"] == {"written": False} and baselines(out_dir) == []
    assert (out_dir / report["report_file"]).is_file()


def test_preflight_passes_without_control_and_writes_private_artifacts(
        prod: Lab, out_dir: Path, dump: str) -> None:
    report = run(prod, out_dir, dump)
    assert report["passed"] and report["cutover_ready"] and report["mode"] == "cutover"
    assert report["checks"]["control"] == {"passed": True, "expected_state": "absent", "state": "absent"}
    (baseline_path,) = baselines(out_dir)
    report_path = out_dir / report["report_file"]
    for path in (baseline_path, report_path):
        assert oct(path.stat().st_mode & 0o777) == "0o600"
    document = json.loads(baseline_path.read_text())
    assert document["format"] == 1 and document["database"] == "p2" and document["revision"] == "0030"
    assert report["baseline"]["sha256"] == hashlib.sha256(baseline_path.read_bytes()).hexdigest()
    saved = report_path.read_text()
    assert "password" not in saved.lower() and "postgresql://" not in saved
    assert report["writes_performed"] is False and report["credentials_in_report"] is False
    assert report["checks"]["dump"]["restore_verified"] is False


def test_preflight_passes_with_an_initialized_control_database(
        prod: Lab, out_dir: Path, dump: str) -> None:
    prod.reset(control=True)
    report = run(prod, out_dir, dump)
    control = report["checks"]["control"]
    assert report["cutover_ready"] and control["revision"]["passed"] and control["registry"] == {
        "rows": 0, "coherent": True, "state": None}


def test_preflight_makes_no_change_to_database_roles_or_control(
        prod: Lab, out_dir: Path, dump: str) -> None:
    prod.reset(control=True)
    def state() -> Any:
        return (prod.sql("postgres", "SELECT datname FROM pg_database ORDER BY 1"),
                prod.sql("postgres", "SELECT rolname FROM pg_roles ORDER BY 1"),
                prod.sql("dms_control", "SELECT count(*) FROM organizations"),
                prod.sql("dms_control", "SELECT count(*) FROM security_audit"))
    with psycopg.connect(prod.url("p2"), autocommit=True) as conn:
        before = baseline_p2.capture(conn, expect_database="p2")
    control_before = state()
    assert run(prod, out_dir, dump)["cutover_ready"]
    with psycopg.connect(prod.url("p2"), autocommit=True) as conn:
        after = baseline_p2.capture(conn, expect_database="p2")
    assert baseline_p2.compare(before, after, strict=True)["passed"]
    assert state() == control_before
    written = json.loads(baselines(out_dir)[0].read_text())
    assert baseline_p2.compare(before, written, strict=True)["passed"]  # F3: la captura no se anida


ENSURE_ROLE = ("DO $$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 't26_other_owner') "
               "THEN CREATE ROLE t26_other_owner; END IF; END $$")


@pytest.mark.parametrize("statements", [
    [("p2", "UPDATE alembic_version SET version_num = '0031'")],
    [("p2", "UPDATE alembic_version SET version_num = '0030_x'")],
    [("p2", "INSERT INTO alembic_version (version_num) VALUES ('0031')")],
    [("p2", "ALTER TABLE equipos_integrantes ADD COLUMN account_id uuid NULL")],
    [("p2", "ALTER TABLE equipos_integrantes ADD COLUMN account_id uuid NULL"),
     ("p2", "CREATE INDEX ix_equipos_integrantes_account_id ON equipos_integrantes (account_id)")],
    [("postgres", ENSURE_ROLE), ("postgres", "ALTER DATABASE p2 OWNER TO t26_other_owner")],
])
def test_preflight_rejects_unexpected_tenant_state(
        prod: Lab, out_dir: Path, dump: str, statements: list[tuple[str, str]]) -> None:
    for database, statement in statements:
        prod.sql(database, statement)
    assert_not_ready(run(prod, out_dir, dump), out_dir)


def test_preflight_requires_quiescence_and_inspection_mode_never_writes_a_baseline(
        prod: Lab, out_dir: Path, dump: str) -> None:
    with psycopg.connect(prod.url("p2")) as other:
        other.execute("SELECT 1")
        busy = run(prod, out_dir, dump)
        assert busy["checks"]["sessions"]["other_sessions"] >= 1
        assert_not_ready(busy, out_dir)
        inspection = run(prod, out_dir, dump, allow_sessions=True, now=time.time() + 5)
    assert inspection["mode"] == "inspection" and inspection["passed"] is True
    assert inspection["cutover_ready"] is False and baselines(out_dir) == []


def test_control_session_blocks_the_cutover(prod: Lab, out_dir: Path, dump: str) -> None:
    prod.reset(control=True)
    with psycopg.connect(prod.url("dms_control")) as other:
        other.execute("SELECT 1")
        report = run(prod, out_dir, dump)
    assert report["checks"]["control"]["sessions"]["quiescent"] is False
    assert_not_ready(report, out_dir)


def organization(slug: str, state: str, database: str = "p2") -> str:
    return ("INSERT INTO organizations (slug, display_name, db_name, db_host, db_port, runtime_role, state) "
            f"VALUES ('{slug}', 'X', '{database}', '127.0.0.1', 5432, 'dms_p2_rt', '{state}')")


@pytest.mark.parametrize("statement,expected", [
    (None, True),
    (organization("dms_telecom", "PROVISIONING"), True),
    (organization("dms_telecom", "FAILED"), True),
    (organization("dms-telecom", "PROVISIONING"), False),   # F2: slug incorrecto
    (organization("other", "PROVISIONING"), False),
    (organization("dms_telecom", "PROVISIONING", "other_db"), False),
    (organization("dms_telecom", "ACTIVE"), False),
    (organization("dms_telecom", "PENDING_ADMIN_ACTIVATION"), False),
    ("UPDATE alembic_version SET version_num = '0002'", False),   # F1/F7: tabla y revisión exactas
    ("UPDATE alembic_version SET version_num = '0001_x'", False),
])
def test_control_registry_and_revision_checks(
        prod: Lab, out_dir: Path, dump: str, statement: str | None, expected: bool) -> None:
    prod.reset(control=True)
    if statement:
        prod.sql("dms_control", statement)
    report = run(prod, out_dir, dump)
    assert report["passed"] is expected and report["cutover_ready"] is expected
    assert (len(baselines(out_dir)) == 1) is expected


def test_control_identity_must_match_the_declared_target(prod: Lab, out_dir: Path, dump: str) -> None:
    prod.reset(control=True)
    t = prod.targets()
    wrong_oid = replace(t, control=replace(t.control, database_oid=(t.control.database_oid or 0) + 1))
    assert_not_ready(run(prod, out_dir, dump, targets=wrong_oid), out_dir)
    declared_absent = replace(t, control=replace(t.control, database_oid=None))
    assert_not_ready(run(prod, out_dir, dump, targets=declared_absent, now=time.time() + 3), out_dir)
    prod.sql("postgres", ENSURE_ROLE)
    prod.sql("postgres", "ALTER DATABASE dms_control OWNER TO t26_other_owner")
    assert_not_ready(run(prod, out_dir, dump, targets=t, now=time.time() + 6), out_dir)


def test_control_declared_present_but_missing_is_rejected(prod: Lab, out_dir: Path, dump: str) -> None:
    t = prod.targets(control_oid=424242)
    report = run(prod, out_dir, dump, targets=t)
    assert report["checks"]["control"]["state"] == "absent"
    assert_not_ready(report, out_dir)


def test_identity_pin_failure_stops_all_further_queries(prod: Lab, out_dir: Path, dump: str) -> None:
    t = prod.targets()
    wrong = replace(t, tenant=replace(t.tenant, database_oid=(t.tenant.database_oid or 0) + 1))
    report = run(prod, out_dir, dump, targets=wrong)
    assert report["checks"]["identity"] == {"passed": False}
    assert not {"owner", "revision", "schema_unmigrated", "sessions", "control"} & set(report["checks"])
    assert_not_ready(report, out_dir)


@pytest.mark.parametrize("change", [
    {"listener": "localhost"}, {"socket_permissions": "0777"}, {"user": "postgres"}])
def test_each_attested_server_field_is_pinned(prod: Lab, out_dir: Path, dump: str,
                                              change: dict[str, Any]) -> None:
    t = prod.targets()
    both = replace(t, tenant=replace(t.tenant, **change), control=replace(t.control, **change))
    report = run(prod, out_dir, dump, targets=both)
    assert report["passed"] is False  # identidad (o acceso) rechazado; sin baseline
    assert_not_ready(report, out_dir)


def test_server_identity_differing_from_the_profile_is_rejected(
        prod: Lab, out_dir: Path, dump: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pt, "PRODUCTION_PROFILE", replace(pt.PRODUCTION_PROFILE, major_version=17))
    report = run(prod, out_dir, dump)
    assert report["checks"]["identity"] == {"passed": False}
    assert_not_ready(report, out_dir)


@pytest.mark.parametrize("kwargs", [
    {"mode": 0o644}, {"mode": 0o640}, {"content": b"-- sql dump"}, {"content": b""},
    {"age": 3 * 24 * 3600}, {"age": -7200},
])
def test_unsafe_or_stale_dump_blocks_the_cutover(
        prod: Lab, out_dir: Path, tmp_path: Path, kwargs: dict[str, Any]) -> None:
    report = run(prod, out_dir, make_dump(tmp_path / "bad.dump", **kwargs))
    assert report["checks"]["dump"]["passed"] is False
    assert_not_ready(report, out_dir)


def test_output_collisions_and_bad_directories_are_refused(
        prod: Lab, out_dir: Path, dump: str, tmp_path: Path) -> None:
    fixed = time.time()
    assert run(prod, out_dir, dump, now=fixed)["cutover_ready"]
    with pytest.raises(FileExistsError):
        run(prod, out_dir, dump, now=fixed)
    loose = tmp_path / "loose"
    loose.mkdir()
    os.chmod(loose, 0o755)
    for bad in (loose, BACKEND / "scripts", tmp_path / "absent"):
        with pytest.raises(pt.ProductionTargetError):
            run(prod, bad, dump)  # type: ignore[arg-type]


def test_preflight_refuses_libpq_environment(prod: Lab, out_dir: Path, dump: str,
                                             monkeypatch: pytest.MonkeyPatch) -> None:
    targets = prod.targets()  # antes de contaminar el entorno
    monkeypatch.setenv("PGHOSTADDR", "127.0.0.1")
    with pytest.raises(pt.ProductionTargetError):
        run(prod, out_dir, dump, targets=targets)
    assert list(out_dir.iterdir()) == []


# ---------------------------------------------------------------------------
# Integración: adopción de producción contra el clúster efímero
# ---------------------------------------------------------------------------


def policy_document() -> dict[str, Any]:
    def entry(actor: str, status: str, role: str | None) -> dict[str, Any]:
        return {"legacy_actor": actor, "status": status, "intended_role": role, "account_login": None}
    return {"version": 1, "entries": [
        entry("demo-operador", "LINK", "OA"), entry(TECH, "LINK", "TC"),
        entry(TECH_VARIANT, "HISTORICAL_ONLY", None), entry("p2admin", "HISTORICAL_ONLY", None),
        entry("migracion-0028", "HISTORICAL_ONLY", None), entry("Test 1", "HISTORICAL_ONLY", None)]}


def adopt(lab: Lab, baseline: str, targets: pt.ProductionTargets | None = None, **over: Any) -> ad.AdoptionResult:
    t = targets or lab.targets()
    request = ad.AdoptionRequest(
        slug="dms_telecom", display_name="DMS-Telecom", database="p2", first_oa_login="oa.cutover.example",
        first_oa_name="Cutover Admin")
    kwargs: dict[str, Any] = {
        "admin_url": f"postgresql://p2admin@:5432/p2?host={lab.sock}",
        "control_url": f"postgresql://p2admin@:5432/dms_control?host={lab.sock}",
        "policy": ad.parse_policy(policy_document()), "production_targets": t,
        "production_confirmation": pt.confirmation_token(t), "baseline_file": baseline}
    kwargs.update(over)
    return ad.adopt_tenant(request, **kwargs)


@pytest.fixture
def staged(prod: Lab, out_dir: Path, dump: str) -> tuple[Lab, str]:
    prod.reset(control=True)
    assert run(prod, out_dir, dump)["cutover_ready"]
    return prod, str(baselines(out_dir)[0])


def organizations(lab: Lab) -> list[tuple[Any, ...]]:
    return lab.sql("dms_control", "SELECT slug, db_name, db_host, db_port, runtime_role, state FROM organizations")


def test_production_adoption_end_to_end_and_baseline_equality(staged: tuple[Lab, str]) -> None:
    lab, baseline = staged
    result = adopt(lab, baseline)
    assert (result.state, result.revision, result.database) == ("PENDING_ADMIN_ACTIVATION", "0031", "p2")
    assert result.verification and result.verification["passed"] is True
    changes = " ".join(result.verification["documented_additive_changes"])
    assert "equipos_integrantes.account_id" in changes and "ix_equipos_integrantes_account_id" in changes
    # AC-TENANT-006.1 (en el clúster efímero): la base conserva el nombre p2 y se registra en su sitio.
    assert lab.oid("p2") == lab.targets().tenant.database_oid
    assert organizations(lab) == [("dms_telecom", "p2", "127.0.0.1", 5432, "dms_p2_rt",
                                   "PENDING_ADMIN_ACTIVATION")]  # endpoint operativo, no el socket
    pre = json.loads(Path(baseline).read_text())
    with psycopg.connect(lab.url("p2"), autocommit=True) as conn:
        post = baseline_p2.capture(conn, expect_database="p2")
    assert baseline_p2.compare(pre, post)["passed"] is True
    strict = baseline_p2.compare(pre, post, strict=True)
    assert strict["passed"] is False and all(
        "account_id" in d or "revision" in d for d in strict["differences"])
    assert lab.sql("p2", "SELECT count(*) FROM auditoria_eventos") == [
        (pre["ledger"]["auditoria_eventos"]["count"],)]
    assert lab.sql("dms_control", "SELECT count(*) FROM accounts WHERE starts_with(login, 't24.')") == [(0,)]


def test_resumed_production_adoption_converges_with_documented_changes_only(staged: tuple[Lab, str]) -> None:
    lab, baseline = staged
    adopt(lab, baseline)
    again = adopt(lab, baseline)
    assert again.verification and again.verification["passed"] and again.state == "PENDING_ADMIN_ACTIVATION"
    assert len(organizations(lab)) == 1


def test_runtime_role_can_connect_to_p2_only_with_limited_ledger_rights(staged: tuple[Lab, str]) -> None:
    lab, baseline = staged
    adopt(lab, baseline)
    runtime_url = f"postgresql://dms_p2_rt@/p2?host={lab.sock}"
    with psycopg.connect(runtime_url, autocommit=True) as conn:
        assert conn.execute("SELECT count(*) FROM secciones").fetchone() is not None
        conn.execute("INSERT INTO auditoria_eventos (usuario, tipo_accion, resultado) VALUES ('rt', 'X', 'EXITO')")
        for statement in ("UPDATE auditoria_eventos SET usuario = 'x'", "DELETE FROM auditoria_eventos",
                          "TRUNCATE auditoria_eventos"):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute(statement)  # type: ignore[arg-type]
    with pytest.raises(psycopg.OperationalError):
        psycopg.connect(f"postgresql://dms_p2_rt@/dms_control?host={lab.sock}")


def test_drift_after_the_preflight_halts_before_any_registry_write(staged: tuple[Lab, str]) -> None:
    lab, baseline = staged
    lab.sql("p2", "INSERT INTO secciones (nombre, tipo) VALUES ('Drift T26', 'GENERAL')")
    with pytest.raises(ad.CutoverVerificationFailed) as exc:
        adopt(lab, baseline)
    assert any("row counts or row-multiset hashes differ" in d for d in exc.value.differences)
    assert organizations(lab) == []
    assert lab.sql("p2", "SELECT version_num FROM alembic_version") == [("0030",)]
    assert lab.sql("dms_control", "SELECT count(*) FROM security_audit WHERE target = 'dms_telecom'") == [(0,)]


@pytest.mark.parametrize("bad", ["wrong", "", "p2@1@2", "p2@{sid}@{oid}x"])
def test_wrong_confirmation_writes_nothing(staged: tuple[Lab, str], bad: str) -> None:
    lab, baseline = staged
    t = lab.targets()
    token = bad.format(sid=t.tenant.system_identifier, oid=t.tenant.database_oid)
    with pytest.raises(ad.AdoptionError):
        adopt(lab, baseline, production_confirmation=token)
    assert organizations(lab) == []
    assert lab.sql("p2", "SELECT version_num FROM alembic_version") == [("0030",)]


def test_missing_inputs_write_nothing(staged: tuple[Lab, str], tmp_path: Path) -> None:
    lab, baseline = staged
    synthetic = ad.parse_policy({"version": 1, "entries": [
        {"legacy_actor": "demo-operador", "status": "LINK", "intended_role": "OA",
         "account_login": "t24.followup.oa"}]})
    for over in ({"baseline_file": None}, {"baseline_file": str(tmp_path / "absent.json")},
                 {"policy": ()}, {"production_targets": None}, {"policy": synthetic}):
        with pytest.raises(ad.AdoptionError):
            adopt(lab, baseline, **over)
    assert organizations(lab) == []
    assert lab.sql("p2", "SELECT version_num FROM alembic_version") == [("0030",)]


def test_post_migration_difference_beyond_documented_changes_fails(staged: tuple[Lab, str]) -> None:
    lab, baseline = staged
    real_capture = ad._capture_production_baseline
    calls: list[int] = []

    def tampered(admin_url: str, target: pt.ProductionTarget) -> dict[str, Any]:
        captured = real_capture(admin_url, target)
        calls.append(1)
        if len(calls) == 2:
            captured["ledger"]["auditoria_eventos"]["count"] += 1
        return captured

    with patch.object(ad, "_capture_production_baseline", side_effect=tampered):
        with pytest.raises(ad.CutoverVerificationFailed) as exc:
            adopt(lab, baseline)
    assert exc.value.differences == ["ledger count or ordered hash differs"]
