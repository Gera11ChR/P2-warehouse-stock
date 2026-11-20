"""T26 (preparación) — identidad de producción, gates de `adopt-tenant` y CLI.

Estrictamente offline: ninguna prueba abre una conexión real. Un guard de
fixture rechaza cualquier `psycopg.connect` que mencione el socket del
clúster real, `p2_test` o loopback; las pruebas sustituyen además la conexión.
Los valores de identidad de producción son los constantes del perfil; nunca se
alcanzan bases reales.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import types
from dataclasses import replace
from pathlib import Path
from typing import Any
from unittest.mock import Mock, patch

import psycopg
import pytest

from app.provisioning import adopt as ad
from app.provisioning import cli
from app.provisioning import production_target as pt

PROFILE = pt.PRODUCTION_PROFILE
OPERATOR = "p2_operator"
SECRET = "SECRET_MARKER_9f3a"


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


def tenant_target(**over: Any) -> pt.ProductionTarget:
    base = pt.ProductionTarget(
        database=PROFILE.database, database_oid=16384, system_identifier=PROFILE.system_identifier,
        data_directory=PROFILE.data_directory, socket=PROFILE.socket, port=PROFILE.port,
        user=OPERATOR, listener="*", socket_permissions="0777")
    return replace(base, **over)


def control_target(**over: Any) -> pt.ProductionTarget:
    return replace(tenant_target(database=PROFILE.control_database, database_oid=16385), **over)


def runtime_endpoint(**over: Any) -> pt.RuntimeEndpoint:
    base = pt.RuntimeEndpoint(PROFILE.runtime_host, PROFILE.runtime_port, PROFILE.database,
                              PROFILE.runtime_role)
    return replace(base, **over)


def targets(**over: Any) -> pt.ProductionTargets:
    base = pt.ProductionTargets(tenant_target(), control_target(), runtime_endpoint())
    return replace(base, **over)


def targets_document(t: pt.ProductionTargets | None = None) -> dict[str, Any]:
    t = t or targets()
    return {"tenant": vars(t.tenant).copy(), "control": vars(t.control).copy(),
            "runtime_endpoint": vars(t.runtime_endpoint).copy()}


def write_json(path: Path, document: Any, mode: int = 0o600) -> str:
    path.write_text(json.dumps(document), encoding="utf-8")
    os.chmod(path, mode)
    return str(path)


# ---------------------------------------------------------------------------
# Perfil y validación de destinos
# ---------------------------------------------------------------------------


def test_profile_pins_the_approved_identity() -> None:
    assert (PROFILE.database, PROFILE.owner_role, PROFILE.runtime_role) == ("p2", "p2admin", "dms_p2_rt")
    assert PROFILE.system_identifier == "7675862123398147199"
    assert (PROFILE.socket, PROFILE.port, PROFILE.data_directory) == (
        "/var/run/postgresql", 5432, "/var/lib/postgresql/18/main")
    assert (PROFILE.control_database, PROFILE.control_runtime_role) == ("dms_control", "dms_control_rt")
    assert (PROFILE.runtime_host, PROFILE.runtime_port) == ("127.0.0.1", 5432)
    assert (PROFILE.slug, PROFILE.legacy_revision, PROFILE.control_revision) == ("dms_telecom", "0030", "0001")
    assert ad.SOURCE_SYSTEM_IDENTIFIER == PROFILE.system_identifier


def test_valid_targets_pass_and_control_oid_is_required_unless_declared_absent() -> None:
    assert pt.validate_production_targets(targets()) == targets()
    absent = targets(control=control_target(database_oid=None))
    with pytest.raises(pt.ProductionTargetError):
        pt.validate_production_targets(absent)
    assert pt.validate_production_targets(absent, control_oid_optional=True) == absent


@pytest.mark.parametrize("field,value", [
    ("database", "p2_test"), ("database", "postgres"), ("database", "p2 "), ("database", "copy"),
    ("system_identifier", "7700000000000000001"), ("system_identifier", ""),
    ("system_identifier", "7675862123398147199 "), ("system_identifier", 7675862123398147199),
    ("data_directory", "/tmp/opencode/data"), ("data_directory", "/var/lib/postgresql/18/main/"),
    ("socket", "/tmp/opencode/sock"), ("socket", "/run/postgresql"),
    ("port", 5433), ("port", "5432"), ("port", True),
    ("user", "dms_p2_rt"), ("user", "dms_other_rt"), ("user", "dms_control_rt"), ("user", "bad name"),
    ("user", ""), ("database_oid", 0), ("database_oid", -5), ("database_oid", "16384"),
    ("database_oid", True), ("database_oid", None), ("listener", 5), ("listener", "bad;value"),
    ("socket_permissions", "0777x"), ("socket_permissions", "777"), ("socket_permissions", 700),
])
def test_tenant_target_rejects_every_deviation(field: str, value: Any) -> None:
    with pytest.raises(pt.ProductionTargetError) as exc:
        pt.validate_production_targets(targets(tenant=tenant_target(**{field: value})),
                                       control_oid_optional=True)
    assert str(value) not in str(exc.value) or str(value) == ""


@pytest.mark.parametrize("change", [
    {"database": "p2"}, {"database": "dms_control2"}, {"database_oid": 16384},
    {"socket": "/tmp/other"}, {"port": 5433}, {"user": "another_operator"},
    {"system_identifier": "1"}, {"data_directory": "/other"},
])
def test_control_target_rejects_every_deviation(change: dict[str, Any]) -> None:
    with pytest.raises(pt.ProductionTargetError):
        pt.validate_production_targets(targets(control=control_target(**change)))


@pytest.mark.parametrize("change", [
    {"host": "localhost"}, {"host": "::1"}, {"host": "0.0.0.0"}, {"host": "10.1.2.3"},
    {"host": "127.0.0.1 "}, {"host": "db.example.com"}, {"host": 5}, {"port": 5433},
    {"port": "5432"}, {"database": "p2_test"}, {"role": "p2admin"}, {"role": "dms_other_rt"},
])
def test_runtime_endpoint_is_loopback_and_exact(change: dict[str, Any]) -> None:
    with pytest.raises(pt.ProductionTargetError):
        pt.validate_production_targets(targets(runtime_endpoint=runtime_endpoint(**change)))


def test_missing_parts_fail_closed() -> None:
    for bad in (None, object(), targets(runtime_endpoint=None)):  # type: ignore[arg-type]
        with pytest.raises(pt.ProductionTargetError):
            pt.validate_production_targets(bad)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Archivo de destinos, entorno y archivos privados
# ---------------------------------------------------------------------------


def test_targets_file_round_trips_without_secret_fields(tmp_path: Path) -> None:
    path = write_json(tmp_path / "targets.json", targets_document())
    assert pt.load_production_targets(path) == targets()
    assert not any("pass" in key or "secret" in key for key in
                   {k for part in targets_document().values() for k in part})


@pytest.mark.parametrize("mutate", [
    lambda d: d["tenant"].update(password=SECRET),
    lambda d: d["tenant"].pop("user"),
    lambda d: d["control"].update(dsn=SECRET),
    lambda d: d["runtime_endpoint"].update(password=SECRET),
    lambda d: d.update(extra=SECRET),
    lambda d: d.pop("runtime_endpoint"),
    lambda d: d.update(tenant=SECRET),
])
def test_targets_file_rejects_unknown_missing_or_secret_keys_without_echo(
        tmp_path: Path, mutate: Any) -> None:
    document = targets_document()
    mutate(document)
    with pytest.raises(pt.ProductionTargetError) as exc:
        pt.load_production_targets(write_json(tmp_path / "t.json", document))
    assert SECRET not in str(exc.value) and "invalid production target file" == str(exc.value)


def test_targets_file_rejects_garbage_missing_and_symlink(tmp_path: Path) -> None:
    garbage = tmp_path / "g.json"
    garbage.write_text(f"{SECRET} not json")
    link = tmp_path / "link.json"
    link.symlink_to(write_json(tmp_path / "ok.json", targets_document()))
    for path in (garbage, tmp_path / "missing.json", link, tmp_path):
        with pytest.raises(pt.ProductionTargetError) as exc:
            pt.load_production_targets(path)
        assert SECRET not in str(exc.value)


@pytest.mark.parametrize("name", ["PGHOST", "PGHOSTADDR", "PGSERVICE", "PGOPTIONS", "PGDATABASE",
                                  "PGUSER", "PGPORT", "PGPASSWORD", "PGPASSFILE", "PGSSLMODE"])
def test_libpq_environment_overrides_are_rejected(name: str) -> None:
    with pytest.raises(pt.ProductionTargetError):
        pt.reject_environment_overrides({name: "x"})
    pt.reject_environment_overrides({name: ""})  # vacío no redirige nada
    pt.reject_environment_overrides({"P2_UNRELATED": "x"})


def test_private_file_reader_rules(tmp_path: Path) -> None:
    ok = write_json(tmp_path / "ok", {"a": 1})
    assert json.loads(pt.read_regular_file(ok, private=True)) == {"a": 1}
    shared = write_json(tmp_path / "shared", {"a": 1}, mode=0o644)
    assert pt.read_regular_file(shared, private=False)
    empty = tmp_path / "empty"
    empty.write_bytes(b"")
    os.chmod(empty, 0o600)
    link = tmp_path / "link"
    link.symlink_to(ok)
    for path in (shared, empty, link, tmp_path, tmp_path / "missing"):
        with pytest.raises(pt.ProductionTargetError):
            pt.read_regular_file(path, private=True)


def test_output_dir_must_be_private_normalized_and_outside_the_repository(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    out = tmp_path / "out"
    out.mkdir(mode=0o700)
    os.chmod(out, 0o700)
    assert pt.private_output_dir(out, repo_root=repo) == out.resolve()
    loose = tmp_path / "loose"
    loose.mkdir()
    os.chmod(loose, 0o755)
    link = tmp_path / "link"
    link.symlink_to(out)
    inside = repo / "inside"
    inside.mkdir(mode=0o700)
    os.chmod(inside, 0o700)
    for bad in (loose, link, inside, str(out) + "/", "relative/dir", tmp_path / "absent",
                str(out) + "/../out"):
        with pytest.raises(pt.ProductionTargetError):
            pt.private_output_dir(bad, repo_root=repo)
    with pytest.raises(pt.ProductionTargetError):  # bajo un worktree git ajeno al repo_root
        sub = tmp_path / "wt"
        (sub / ".git").mkdir(parents=True)
        nested = sub / "o"
        nested.mkdir(mode=0o700)
        os.chmod(nested, 0o700)
        pt.private_output_dir(nested, repo_root=repo)


# ---------------------------------------------------------------------------
# Pin de identidad contra el servidor real (con doble de conexión)
# ---------------------------------------------------------------------------


class FakeConn:
    def __init__(self, target: pt.ProductionTarget, **override: Any) -> None:
        self.identity: dict[str, Any] = {
            **pt.expected_identity(target), "version": 180006, **override}
        self.statements: list[str] = []
        self.rolled_back: list[bool] = []

    @contextlib.contextmanager
    def transaction(self, **kw: Any) -> Any:
        self.rolled_back.append(bool(kw.get("force_rollback")))
        yield

    def execute(self, statement: str, *params: Any) -> Any:
        self.statements.append(statement)
        allowed = (pt.IDENTITY_SQL, "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY",
                   "SET LOCAL search_path=pg_catalog", "SET LOCAL statement_timeout='15s'")
        assert statement in allowed, "only read-only identity statements are allowed"
        return types.SimpleNamespace(fetchone=lambda: (self.identity,))


def test_identity_pin_accepts_exact_match_and_is_read_only() -> None:
    conn = FakeConn(tenant_target())
    pt.verify_identity(conn, tenant_target())
    assert conn.rolled_back == [True]
    assert all(s.startswith("SET") or s == pt.IDENTITY_SQL for s in conn.statements)


@pytest.mark.parametrize("key,value", [
    ("database", "p2_test"), ("database_oid", 1), ("system_identifier", "1"),
    ("data_directory", "/x"), ("socket", "/x"), ("port", 5433), ("user", "postgres"),
    ("current_user", "postgres"), ("listener", "localhost"), ("socket_permissions", "0700"),
    ("in_recovery", True), ("version", 170000), ("version", 190000), ("version", "180006"),
    ("database_oid", "16384"), ("port", True),
])
def test_identity_pin_rejects_each_field_with_generic_message(key: str, value: Any) -> None:
    with pytest.raises(pt.ProductionTargetError) as exc:
        pt.verify_identity(FakeConn(tenant_target(), **{key: value}), tenant_target())
    assert str(exc.value) == "production database identity pin failed; no writes authorized"
    with pytest.raises(pt.ProductionTargetError):
        pt.verify_identity(types.SimpleNamespace(
            transaction=FakeConn(tenant_target()).transaction,
            execute=lambda *a: types.SimpleNamespace(fetchone=lambda: None)), tenant_target())


def test_identity_pin_requires_a_declared_oid() -> None:
    with pytest.raises(pt.ProductionTargetError):
        pt.verify_identity(FakeConn(tenant_target()), tenant_target(database_oid=None))


def test_adopt_pin_connection_delegates_production_targets_and_keeps_rehearsal_pin() -> None:
    with pytest.raises(ad.AdoptionError):
        ad._pin_connection(FakeConn(tenant_target(), database="p2_test"), tenant_target())
    rehearsal = ad.RehearsalTarget("p2_actor_discovery", 20001, "7700000000000000001",
                                   "/var/lib/postgresql/t24/data", "/var/lib/postgresql/t24/socket",
                                   65424, "t24_restore")
    conn = types.SimpleNamespace(
        transaction=FakeConn(tenant_target()).transaction,
        execute=lambda s, *a: types.SimpleNamespace(fetchone=lambda: ({
            **vars(rehearsal), "current_user": "t24_restore", "listener": "",
            "socket_permissions": "0700", "in_recovery": False, "version": 180006},)))
    ad._pin_connection(conn, rehearsal)  # el ensayo T24 sigue aceptando su propia identidad


def test_rehearsal_path_rejects_the_production_identity() -> None:
    real = ad.RehearsalTarget(PROFILE.database, 16384, PROFILE.system_identifier,
                              PROFILE.data_directory, PROFILE.socket, PROFILE.port, OPERATOR)
    for bad in (real, replace(real, database="p2_copy"), replace(real, system_identifier="1")):
        with pytest.raises(ad.AdoptionError):
            ad._validate_target(bad)
    request = ad.AdoptionRequest("dms_telecom", "DMS-Telecom", database="p2")
    with pytest.raises(ad.AdoptionError):
        ad.validate_rehearsal_targets(request, "postgresql://x@:5432/p2?host=/var/run/postgresql",
                                      None, ad.RehearsalTargets(real, replace(real, database="c", database_oid=2)))


# ---------------------------------------------------------------------------
# adopt_tenant: gates previos a cualquier conexión o escritura
# ---------------------------------------------------------------------------


def policy(*logins: str | None) -> tuple[ad.PolicyEntry, ...]:
    entries = [ad.PolicyEntry("demo-operador", "LINK", "OA", None)]
    entries += [ad.PolicyEntry(f"actor-{i}", "LINK", "TC", login) for i, login in enumerate(logins)]
    return tuple(entries)


def request(**over: Any) -> ad.AdoptionRequest:
    base = ad.AdoptionRequest(slug=PROFILE.slug, display_name=PROFILE.display_name,
                              database=PROFILE.database, owner_role=PROFILE.owner_role,
                              runtime_role=PROFILE.runtime_role, first_oa_login="oa.real.example",
                              first_oa_name="Org Admin")
    return replace(base, **over)


def url(target: pt.ProductionTarget) -> str:
    return f"postgresql://{target.user}@:{target.port}/{target.database}?host={target.socket}"


@pytest.fixture
def baseline_file(tmp_path: Path) -> str:
    return write_json(tmp_path / "baseline.json",
                      {"format": 1, "database": "p2", "revision": "0030"})


@pytest.fixture
def no_connection(monkeypatch: pytest.MonkeyPatch) -> Mock:
    guard = Mock(side_effect=AssertionError("no connection may be opened"))
    monkeypatch.setattr(ad.psycopg, "connect", guard)
    return guard


def call(baseline: str | None, **over: Any) -> Any:
    t = targets()
    kwargs: dict[str, Any] = {
        "admin_url": url(t.tenant), "control_url": url(t.control), "policy": policy("oa.real.example"),
        "production_targets": t, "production_confirmation": pt.confirmation_token(t),
        "baseline_file": baseline, "control_runtime_role": PROFILE.control_runtime_role}
    req = over.pop("req", request())
    kwargs.update(over)
    return ad.adopt_tenant(req, **kwargs)


def test_exactly_one_target_kind_is_required(baseline_file: str, no_connection: Mock) -> None:
    with pytest.raises(ad.AdoptionError):
        call(baseline_file, production_targets=None)
    with pytest.raises(ad.AdoptionError):
        call(baseline_file, rehearsal_targets=ad.RehearsalTargets(
            ad.RehearsalTarget("a", 1, "1", "/a", "/b", 1, "u"), ad.RehearsalTarget("b", 2, "1", "/a", "/b", 1, "u")))
    no_connection.assert_not_called()


@pytest.mark.parametrize("over", [
    {"req": request(slug="other_slug")}, {"req": request(slug="dms-telecom")},
    {"req": request(display_name="Other")}, {"req": request(database="p2_test")},
    {"req": request(owner_role="postgres")}, {"req": request(runtime_role="dms_other_rt")},
    {"control_runtime_role": "dms_other_rt"}, {"control_runtime_role": None},
    {"req": request(first_oa_login=None, first_oa_name=None)},
    {"req": request(first_oa_login="  ", first_oa_name="Name")},
    {"req": request(first_oa_login="oa.real.example", first_oa_name="  ")},
    {"policy": ()},
    {"policy": policy("t24.followup.oa")}, {"policy": policy("T24.Followup.TC01")},
    {"req": request(first_oa_login="t24.followup.oa")},
    {"production_confirmation": None}, {"production_confirmation": ""},
    {"production_confirmation": "p2@7675862123398147199@1"},
    {"production_confirmation": "p2@7675862123398147199@16384 "},
    {"production_confirmation": "p2@1@16384"},
    {"admin_url": f"postgresql://{OPERATOR}:{SECRET}@:5432/p2?host=/var/run/postgresql"},
    {"control_url": f"postgresql://{OPERATOR}:{SECRET}@:5432/dms_control?host=/var/run/postgresql"},
    {"admin_url": "postgresql://p2_operator@:5432/p2_test?host=/var/run/postgresql"},
    {"admin_url": "postgresql://p2_operator@127.0.0.1:5432/p2"},
    {"admin_url": "postgresql://p2_operator@:5432/p2?host=/var/run/postgresql&hostaddr=127.0.0.1"},
    {"admin_url": "postgresql://p2_operator@:5432/p2?host=/var/run/postgresql&service=prod"},
    {"admin_url": "postgresql://other@:5432/p2?host=/var/run/postgresql"},
    {"admin_url": "postgresql://p2_operator@:5433/p2?host=/var/run/postgresql"},
    {"control_url": None}, {"admin_url": ""}, {"admin_url": f"not a url {SECRET}"},
])
def test_production_inputs_are_rejected_before_any_connection(
        baseline_file: str, no_connection: Mock, over: dict[str, Any]) -> None:
    with pytest.raises(ad.AdoptionError) as exc:
        call(baseline_file, **over)
    assert SECRET not in str(exc.value)
    no_connection.assert_not_called()


def test_environment_overrides_and_bad_targets_stop_production(
        baseline_file: str, no_connection: Mock, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("PGHOSTADDR", "PGSERVICE", "PGOPTIONS", "PGPASSWORD"):
        monkeypatch.setenv(name, "x")
        with pytest.raises(ad.AdoptionError):
            call(baseline_file)
        monkeypatch.delenv(name)
    with pytest.raises(ad.AdoptionError):
        call(baseline_file, production_targets=targets(tenant=tenant_target(database="p2_test")),
             production_confirmation="x")
    no_connection.assert_not_called()


@pytest.mark.parametrize("document,mode", [
    (None, 0o600), ({"format": 2, "database": "p2", "revision": "0030"}, 0o600),
    ({"format": 1, "database": "p2_test", "revision": "0030"}, 0o600),
    ({"format": 1, "database": "p2", "revision": "0031"}, 0o600),
    ({"format": 1, "database": "p2", "revision": "0030_x"}, 0o600),
    ({"format": 1, "database": "p2", "revision": "0030"}, 0o644),
    ([1, 2], 0o600),
])
def test_baseline_file_is_required_private_and_describes_legacy_p2(
        tmp_path: Path, no_connection: Mock, document: Any, mode: int) -> None:
    path = None if document is None else write_json(tmp_path / "b.json", document, mode)
    with patch.object(ad, "_pin_targets"), patch.object(ad, "_preflight"):
        with pytest.raises(ad.AdoptionError):
            call(path)
    no_connection.assert_not_called()


def test_missing_baseline_path_and_symlink_are_rejected(tmp_path: Path, baseline_file: str,
                                                         no_connection: Mock) -> None:
    link = tmp_path / "link.json"
    link.symlink_to(baseline_file)
    for path in (str(link), str(tmp_path / "absent.json"), ""):
        with pytest.raises(ad.AdoptionError):
            call(path)
    no_connection.assert_not_called()


def test_baseline_drift_halts_before_registry_or_audit_writes(
        baseline_file: str, no_connection: Mock) -> None:
    module = Mock()
    module.compare.return_value = {"passed": False, "differences": ["row counts differ: secciones"]}
    with patch.object(ad, "_pin_targets"), patch.object(ad, "_preflight"), \
            patch.object(ad, "_capture_production_baseline", return_value={"revision": "0030"}), \
            patch.object(ad, "_load_baseline_module", return_value=module), \
            patch.object(ad, "_register") as register, patch.object(ad, "_audit") as audit:
        with pytest.raises(ad.CutoverVerificationFailed) as exc:
            call(baseline_file)
    assert exc.value.differences == ["row counts differ: secciones"]
    assert module.compare.call_args.kwargs == {"strict": True}  # igualdad estricta antes de escribir
    register.assert_not_called()
    audit.assert_not_called()
    no_connection.assert_not_called()


def test_resumed_run_may_differ_only_by_documented_changes(baseline_file: str) -> None:
    module = Mock()
    module.compare.return_value = {"passed": True, "differences": []}
    with patch.object(ad, "_pin_targets"), patch.object(ad, "_preflight"), \
            patch.object(ad, "_capture_production_baseline", return_value={"revision": "0031"}), \
            patch.object(ad, "_load_baseline_module", return_value=module), \
            patch.object(ad.psycopg, "connect", side_effect=RuntimeError("past-the-gate")):
        with pytest.raises(RuntimeError, match="past-the-gate"):
            call(baseline_file)
    assert module.compare.call_args.kwargs == {"strict": False}


def test_post_cutover_difference_fails_with_only_metadata(baseline_file: str) -> None:
    module = Mock()
    module.compare.side_effect = [
        {"passed": True, "differences": []},
        {"passed": False, "differences": ["ledger count or ordered hash differs"]}]
    control = Mock()
    control.__enter__ = Mock(return_value=control)
    control.__exit__ = Mock(return_value=False)
    tenant = Mock()
    tenant.__enter__ = Mock(return_value=tenant)
    tenant.__exit__ = Mock(return_value=False)
    tenant.execute.return_value.fetchone.return_value = ("0031",)
    with patch.object(ad, "_pin_targets"), patch.object(ad, "_preflight"), \
            patch.object(ad, "_pin_connection"), patch.object(ad, "_audit"), \
            patch.object(ad, "_load_baseline_module", return_value=module), \
            patch.object(ad, "_capture_production_baseline",
                         side_effect=[{"revision": "0030"}, {"revision": "0031"}]), \
            patch.object(ad, "_register", return_value=("org", "PENDING_ADMIN_ACTIVATION")), \
            patch.object(ad, "reconcile_legacy_actors",
                         return_value={"totals": {}, "membership_rows_linked": 0}), \
            patch.object(ad.psycopg, "connect", side_effect=[control, tenant]):
        with pytest.raises(ad.CutoverVerificationFailed) as exc:
            call(baseline_file)
    assert exc.value.differences == ["ledger count or ordered hash differs"]
    assert module.compare.call_args_list[1].kwargs == {"strict": False}


def test_registry_records_the_runtime_endpoint_not_the_admin_socket() -> None:
    t = targets()
    req = request()
    connection = Mock()
    connection.execute.side_effect = [
        types.SimpleNamespace(fetchone=lambda: None), types.SimpleNamespace(fetchone=lambda: None),
        types.SimpleNamespace(fetchone=lambda: ("org-id",))]
    with patch.object(ad, "_audit"):
        ad._register(connection, req, admin_url=url(t.tenant), correlation_id="c",
                     registry_endpoint=("127.0.0.1", 5432))
    insert = connection.execute.call_args_list[-1]
    assert insert.args[1][3:5] == ("127.0.0.1", 5432)
    assert PROFILE.socket not in insert.args[1]


def test_registered_endpoint_must_equal_the_runtime_endpoint() -> None:
    t = targets()
    req = request()
    connection = Mock()
    row = ("org", "PROVISIONING", req.display_name, req.database, req.runtime_role,
           PROFILE.socket, 5432)
    connection.execute.side_effect = [types.SimpleNamespace(fetchone=lambda: row),
                                      types.SimpleNamespace(fetchone=lambda: None)]
    with patch.object(ad, "_audit") as audit:
        with pytest.raises(ad.AdoptionError):
            ad._register(connection, req, admin_url=url(t.tenant), correlation_id="c",
                         registry_endpoint=("127.0.0.1", 5432))
    audit.assert_not_called()


def test_production_errors_never_disclose_secrets(baseline_file: str, no_connection: Mock) -> None:
    attempts: list[dict[str, Any]] = [
        {"admin_url": f"postgresql://{OPERATOR}:{SECRET}@:5432/p2?host=/var/run/postgresql"},
        {"admin_url": f"postgresql://{OPERATOR}@:5432/p2?host=/var/run/postgresql&password={SECRET}"},
        {"production_confirmation": SECRET}, {"policy": policy(f"t24.{SECRET}")},
        {"req": request(first_oa_login=f"t24.{SECRET}")},
    ]
    for over in attempts:
        with pytest.raises(ad.AdoptionError) as exc:
            call(baseline_file, **over)
        assert SECRET not in str(exc.value) and SECRET not in repr(exc.value)


def test_production_code_has_no_default_identity_fallbacks() -> None:
    import inspect
    src = inspect.getsource(pt) + inspect.getsource(ad.validate_production_inputs)
    assert "os.environ.get" not in src and "getenv" not in src
    for cls in (pt.ProductionTarget, pt.RuntimeEndpoint, pt.ProductionTargets):
        assert all(f.default is f.default_factory for f in cls.__dataclass_fields__.values()), cls  # type: ignore[attr-defined]


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

BASE_ARGS = ["adopt-tenant", "--slug", "dms_telecom", "--display-name", "DMS-Telecom",
             "--database", "p2", "--admin-url", "postgresql://u@:5432/p2?host=/s",
             "--control-url", "postgresql://u@:5432/dms_control?host=/s", "--policy", "policy.json"]


def test_cli_requires_exactly_one_target_kind_and_ignores_environment(
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("P2_ADMIN_DATABASE_URL", "production")
    monkeypatch.setenv("P2_CONTROL_DATABASE_URL", "production")
    parser = cli._build_parser()
    for args in (BASE_ARGS, BASE_ARGS + ["--rehearsal-targets", "a", "--production-targets", "b"]):
        with contextlib.redirect_stderr(io.StringIO()), pytest.raises(SystemExit):
            parser.parse_args(args)
    ns = parser.parse_args(BASE_ARGS + ["--production-targets", "b"])
    assert (ns.rehearsal_targets, ns.confirm_production_cutover, ns.baseline_file) == (None, None, None)


def test_cli_rejects_production_flags_without_production_targets() -> None:
    err = io.StringIO()
    with contextlib.redirect_stderr(err), patch.object(cli, "adopt_tenant") as adopt:
        code = cli.main(BASE_ARGS + ["--rehearsal-targets", "r.json", "--confirm-production-cutover", "x"])
    assert code == 1 and "solo aplican" in err.getvalue()
    adopt.assert_not_called()


def test_cli_forwards_only_explicit_production_inputs() -> None:
    t = targets()
    result = types.SimpleNamespace(
        slug="dms_telecom", state="PENDING_ADMIN_ACTIVATION", database="p2", revision="0031",
        first_oa="x", actors={"totals": {}, "actors": []},
        verification={"passed": True, "documented_additive_changes": ["a", "b"]})
    out = io.StringIO()
    with patch.object(cli, "load_production_targets", return_value=t), \
            patch.object(cli, "load_policy", return_value=()), \
            patch.object(cli, "adopt_tenant", return_value=result) as adopt, \
            contextlib.redirect_stdout(out):
        code = cli.main(BASE_ARGS + ["--production-targets", "t.json", "--baseline-file", "b.json",
                                     "--confirm-production-cutover", "p2@1@2"])
    assert code == 0 and "PASS (2 cambios aditivos documentados)" in out.getvalue()
    kwargs = adopt.call_args.kwargs
    assert kwargs["production_targets"] == t and kwargs["rehearsal_targets"] is None
    assert (kwargs["production_confirmation"], kwargs["baseline_file"]) == ("p2@1@2", "b.json")


def test_cli_reports_baseline_differences_without_row_values_and_fails() -> None:
    err, out = io.StringIO(), io.StringIO()
    failure = ad.CutoverVerificationFailed(["row counts differ: secciones"])
    with patch.object(cli, "load_production_targets", return_value=targets()), \
            patch.object(cli, "load_policy", return_value=()), \
            patch.object(cli, "adopt_tenant", side_effect=failure), \
            contextlib.redirect_stderr(err), contextlib.redirect_stdout(out):
        code = cli.main(BASE_ARGS + ["--production-targets", "t.json"])
    assert code == 1 and "DIFFERENCE: row counts differ: secciones" in err.getvalue()
    assert out.getvalue() == ""


def test_cli_never_echoes_secrets_from_bad_inputs(tmp_path: Path) -> None:
    bad = write_json(tmp_path / "t.json", {"tenant": {"password": SECRET}})
    err = io.StringIO()
    with patch.object(cli, "load_policy", return_value=()), contextlib.redirect_stderr(err):
        code = cli.main(BASE_ARGS + ["--production-targets", bad])
    assert code == 1 and SECRET not in err.getvalue()
