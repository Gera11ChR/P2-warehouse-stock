"""T24 — adopción de `p2` y reconciliación de actores históricos.

Parte pura (sin base de datos): validación de política y planificación.
Parte de integración: clúster PostgreSQL EFÍMERO en /tmp/opencode (nunca el
clúster real, `p2` ni la copia v2) con una base legada a 0030 sembrada con
identificadores sintéticos.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Iterator

import psycopg
import pytest
from sqlalchemy.engine import make_url

from app.provisioning import adopt as ad
from app.provisioning.adopt import (
    ActorReconciliationHalt,
    AdoptionError,
    AdoptionRequest,
    PolicyEntry,
    adopt_tenant,
    parse_policy,
    plan_reconciliation,
)
from app.provisioning.cli import _build_parser, init_control
from tests.helpers.cluster_temporal import cluster_temporal, pg_tool

BACKEND = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "baseline_p2", BACKEND / "scripts" / "baseline_p2.py"
)
assert _spec and _spec.loader
baseline_p2 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(baseline_p2)

ORG = "00000000-0000-0000-0000-000000000001"
TECH = "TÉCNICO ÑANDÚ"  # acento y Ñ exactos
TECH_VARIANT = "técnico ñandú"  # misma persona escrita distinto: NO se normaliza


def policy_document(**logins: str | None) -> dict[str, Any]:
    def entry(actor: str, status: str, role: str | None, login: str | None = None) -> dict[str, Any]:
        return {"legacy_actor": actor, "status": status, "intended_role": role,
                "account_login": login}

    return {"version": 1, "entries": [
        entry("demo-operador", "LINK", "OA", logins.get("oa")),
        entry(TECH, "LINK", "TC", logins.get("tc")),
        entry(TECH_VARIANT, "HISTORICAL_ONLY", None),
        entry("p2admin", "HISTORICAL_ONLY", None),
        entry("migracion-0028", "HISTORICAL_ONLY", None),
        entry("Test 1", "HISTORICAL_ONLY", None),
    ]}


def inventory(*rows: tuple[str, str, bytes | None, int]) -> dict[tuple[str, str], list[tuple[bytes | None, int]]]:
    result: dict[tuple[str, str], list[tuple[bytes | None, int]]] = {}
    for table, column, raw, count in rows:
        result.setdefault((table, column), []).append((raw, count))
    return result


# ---------------------------------------------------------------------------
# Política y planificación (sin base de datos)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("mutate", [
    lambda d: d.update(version=2),
    lambda d: d.update(extra=1),
    lambda d: d["entries"].append(dict(d["entries"][0])),  # duplicado
    lambda d: d["entries"][0].update(intended_role="PA"),
    lambda d: d["entries"][0].update(status="OTHER"),
    lambda d: d["entries"][2].update(intended_role="TC"),  # histórico con rol
    lambda d: d["entries"][2].update(account_login="x"),
    lambda d: d["entries"][0].update(legacy_actor=""),
    lambda d: d["entries"][0].update(account_login="   "),
    lambda d: d["entries"].clear(),
])
def test_invalid_policies_are_rejected(mutate: Any) -> None:
    document = policy_document()
    mutate(document)
    with pytest.raises(AdoptionError):
        parse_policy(document)


def test_policy_preserves_identifiers_exactly() -> None:
    entries = {e.legacy_actor for e in parse_policy(json.loads(json.dumps(policy_document())))}
    assert TECH in entries and TECH_VARIANT in entries and len(entries) == 6


def test_unlisted_null_empty_and_non_utf8_actors_halt_with_reasons() -> None:
    policy = parse_policy(policy_document())
    for raw in (b"intruso", None, b"", b"\xff\xfe"):
        with pytest.raises(ActorReconciliationHalt) as info:
            plan_reconciliation(
                inventory(("auditoria_eventos", "usuario", raw, 3),
                          ("administradores", "actor_id", b"demo-operador", 1)),
                policy, {}, ORG)
        assert info.value.reasons


def test_matching_is_byte_exact_without_case_or_accent_normalization() -> None:
    policy = parse_policy(policy_document())
    plan = plan_reconciliation(inventory(
        ("equipos_integrantes", "usuario", TECH.encode(), 2),
        ("equipos_integrantes", "usuario", TECH_VARIANT.encode(), 1),
    ), policy, {}, ORG)
    status = {d.legacy_actor: d.status for d in plan.decisions}
    assert status[TECH] == "deferred_no_login"
    assert status[TECH_VARIANT] == "historical_only"
    with pytest.raises(ActorReconciliationHalt):  # variante de mayúsculas no listada
        plan_reconciliation(inventory(
            ("equipos_integrantes", "usuario", b"DEMO-OPERADOR", 1)), policy, {}, ORG)


def test_statuses_without_accounts_are_deferred_never_linked() -> None:
    policy = parse_policy(policy_document(oa="oa.login", tc="tc.login"))
    plan = plan_reconciliation(inventory(
        ("administradores", "actor_id", b"demo-operador", 1),
        ("equipos_integrantes", "usuario", TECH.encode(), 2),
        ("auditoria_eventos", "usuario", b"p2admin", 243),
    ), policy, {}, ORG)
    status = {d.legacy_actor: d.status for d in plan.decisions}
    assert status["demo-operador"] == "deferred_account_not_found"
    assert status[TECH] == "deferred_account_not_found"
    assert status["p2admin"] == "historical_only"
    assert status["Test 1"] == "not_observed"
    assert not plan.by_status("linked")
    report = ad.report_dict(plan)
    assert report["totals"]["linked"] == 0 and report["mappings_created_accounts"] is False
    assert report["totals"]["occurrences"] == 246


def test_existing_account_links_only_with_matching_organization_and_role() -> None:
    policy = parse_policy(policy_document(tc="tc.login"))
    inv = inventory(("equipos_integrantes", "usuario", TECH.encode(), 2),
                    ("administradores", "actor_id", b"demo-operador", 1))
    plan = plan_reconciliation(inv, policy, {"tc.login": ("acc-1", ORG, "TC")}, ORG)
    linked = plan.by_status("linked")
    assert [d.account_id for d in linked] == ["acc-1"]
    for account in (("acc-1", "otra-org", "TC"), ("acc-1", ORG, "OA"), ("acc-1", None, "PA")):
        with pytest.raises(ActorReconciliationHalt):
            plan_reconciliation(inv, policy, {"tc.login": account}, ORG)


def test_policy_entries_not_observed_never_halt() -> None:
    plan = plan_reconciliation({}, parse_policy(policy_document()), {}, ORG)
    assert {d.status for d in plan.decisions} == {"not_observed"}


def test_adoption_request_validation() -> None:
    base = dict(slug="dms_telecom", display_name="DMS-Telecom", database="copy")
    ad.validate_adoption_request(AdoptionRequest(**base))
    for bad in (dict(slug="dms-telecom"), dict(slug="Dms"), dict(display_name=" "),
                dict(runtime_role="p2_runtime"), dict(runtime_role="p2admin"),
                dict(database="p2;drop"), dict(first_oa_login="x")):
        with pytest.raises(AdoptionError):
            ad.validate_adoption_request(AdoptionRequest(**{**base, **bad}))


def test_adopt_module_never_writes_actor_columns_other_than_membership_link() -> None:
    source = Path(ad.__file__).read_text()
    for forbidden in ("UPDATE public.auditoria_eventos", "DELETE FROM", "TRUNCATE",
                      "DROP ", "INSERT INTO accounts", "password_hash"):
        assert forbidden not in source
    assert source.count("UPDATE public.equipos_integrantes SET account_id") == 1


def test_cli_exposes_adopt_tenant() -> None:
    args = _build_parser().parse_args(
        ["adopt-tenant", "--slug", "dms_telecom", "--display-name", "X", "--policy", "p.json",
         "--database", "copy", "--admin-url", "postgresql://unused/copy",
         "--control-url", "postgresql://unused/control", "--rehearsal-targets", "pins.json"])
    assert (args.database, args.owner_role, args.runtime_role) == ("copy", "p2admin", "dms_p2_rt")


# ---------------------------------------------------------------------------
# Integración en clúster efímero
# ---------------------------------------------------------------------------


def native(url: str) -> str:
    return make_url(url).set(drivername="postgresql").render_as_string(hide_password=False)


class World:
    def __init__(self, info: dict[str, str]) -> None:
        self.sock = info["sock"]
        self.admin_url = info["admin_url"]
        self.control_url = f"postgresql+psycopg://p2admin@/dms_control_t24?host={self.sock}"
        self.counter = 0

    def url(self, database: str) -> str:
        return f"postgresql://p2admin@/{database}?host={self.sock}"

    def sql(self, database: str, query: str, params: tuple[Any, ...] = ()) -> list[tuple[Any, ...]]:
        with psycopg.connect(self.url(database), autocommit=True) as conn:
            cur = conn.execute(query, params)
            return cur.fetchall() if cur.description else []

    def clone(self) -> str:
        self.counter += 1
        name = f"p2_t24_{self.counter}"
        with psycopg.connect(self.admin_url, autocommit=True) as conn:
            conn.execute(f'CREATE DATABASE "{name}" TEMPLATE p2_t24_tpl')
        # `legacy_actor_map` es global en control: un tenant por prueba.
        self.sql("dms_control_t24", "DELETE FROM legacy_actor_map")
        return name

    def request(self, database: str, **kw: Any) -> AdoptionRequest:
        return AdoptionRequest(slug=f"t24_{database}", display_name=f"Tenant {database}",
                               database=database, runtime_role=f"dms_{database}_rt", **kw)

    def adopt(self, database: str, policy: dict[str, Any], **kw: Any) -> Any:
        # Explicit identities are required even for the disposable test cluster.
        def pin(name: str) -> ad.RehearsalTarget:
            oid, system, directory, port, user = self.sql(name,
                "SELECT (SELECT oid::bigint FROM pg_database WHERE datname=current_database()), "
                "(SELECT system_identifier::text FROM pg_control_system()), "
                "current_setting('data_directory'), current_setting('port')::int, session_user")[0]
            return ad.RehearsalTarget(name, oid, system, directory, self.sock, port, user)
        targets = ad.RehearsalTargets(pin(database), pin("dms_control_t24"))
        tenant_url = make_url(self.url(database)).set(port=targets.tenant.port).render_as_string(hide_password=False)
        control_url = make_url(self.control_url).set(port=targets.control.port).render_as_string(hide_password=False)
        return adopt_tenant(self.request(database, **kw), admin_url=tenant_url,
                            policy=parse_policy(policy), control_url=control_url,
                            rehearsal_targets=targets)

    def capture(self, database: str) -> dict[str, Any]:
        with psycopg.connect(self.url(database), autocommit=True) as conn:
            return baseline_p2.capture(conn, expect_database=database)

    def org(self, database: str) -> tuple[Any, ...]:
        return self.sql("dms_control_t24",
                        "SELECT id::text, state, failed_step FROM organizations WHERE db_name = %s",
                        (database,))[0]


def seed(world: World, database: str) -> None:
    q = lambda s, p=(): world.sql(database, s, p)  # noqa: E731
    q("INSERT INTO administradores (actor_id) VALUES ('demo-operador')")
    q("INSERT INTO secciones (nombre, tipo) VALUES ('General T24', 'GENERAL') ON CONFLICT DO NOTHING")
    q("INSERT INTO actor_almacen_scopes (actor_id, almacen_id) "
      "SELECT 'demo-operador', almacen_id FROM secciones LIMIT 1")
    q("INSERT INTO equipos (nombre) VALUES ('Unidad A'), ('Unidad B')")
    q("INSERT INTO equipos_integrantes (equipo_id, usuario) "
      "SELECT equipo_id, %s FROM equipos", (TECH,))
    q("INSERT INTO equipos_integrantes (equipo_id, usuario) "
      "SELECT min(equipo_id), unnest(ARRAY[%s, 'demo-operador', 'Test 1']) FROM equipos",
      (TECH_VARIANT,))
    q("INSERT INTO auditoria_eventos (usuario, tipo_accion, resultado) VALUES "
      "('demo-operador', 'X', 'EXITO'), ('p2admin', 'X', 'EXITO'), ('migracion-0028', 'X', 'EXITO')")


@pytest.fixture(scope="module")
def world() -> Iterator[World]:
    if pg_tool("initdb") is None or pg_tool("pg_ctl") is None:
        pytest.skip("binarios de PostgreSQL no disponibles")
    with cluster_temporal() as info:
        w = World(info)
        init_control(admin_url=w.admin_url, control_url=w.control_url)
        with psycopg.connect(w.admin_url, autocommit=True) as conn:
            conn.execute('CREATE DATABASE p2_t24_tpl TEMPLATE template0')
        env = {k: v for k, v in os.environ.items()}
        url = f"postgresql+psycopg://p2admin@/p2_t24_tpl?host={w.sock}"
        env["P2_DATABASE_URL"] = url
        done = subprocess.run(
            [sys.executable, "-m", "alembic", "-x", f"tenant_url={url}", "upgrade", "0030"],
            cwd=BACKEND, env=env, capture_output=True, text=True)
        assert done.returncode == 0, done.stderr[-1500:]
        seed(w, "p2_t24_tpl")
        yield w


def test_capture_describes_the_legacy_schema_without_row_values(world: World) -> None:
    base = world.capture("p2_t24_tpl")
    assert base["revision"] == "0030" and len(base["tables"]) >= 30
    assert set(baseline_p2.SEMANTIC_CHECKS) <= {c["name"] for c in base["constraints"]}
    assert base["ledger"]["auditoria_eventos"]["count"] == 4  # 3 sembrados + el evento propio de 0028
    assert TECH not in json.dumps(base) and "demo-operador" not in json.dumps(base)


def test_deferred_adoption_preserves_data_creates_no_accounts_and_passes_baseline(world: World) -> None:
    db = world.clone()
    before = world.capture(db)
    result = world.adopt(db, policy_document())
    assert (result.state, result.revision, result.first_oa) == ("PROVISIONING", "0031", "deferred")
    after = world.capture(db)
    outcome = baseline_p2.compare(before, after)
    assert outcome["passed"], outcome["differences"]
    assert len(outcome["documented_additive_changes"]) == 2
    assert after["ledger"] == before["ledger"] and after["rows"] == before["rows"]
    control = lambda q: world.sql("dms_control_t24", q)  # noqa: E731
    assert control("SELECT count(*) FROM accounts WHERE organization_id::text = '%s'" % result.organization_id)[0][0] == 0
    assert control("SELECT count(*) FROM legacy_actor_map")[0][0] == 0
    assert world.sql(db, "SELECT count(*) FROM equipos_integrantes WHERE account_id IS NOT NULL")[0][0] == 0
    totals = result.actors["totals"]
    assert totals["linked"] == 0 and totals["deferred_account_not_found"] == 0
    assert totals["deferred_no_login"] == 2  # demo-operador y el técnico, sin login
    assert totals["historical_only"] == 4  # variante, p2admin, migracion-0028, Test 1
    assert not baseline_p2.compare(before, after, strict=True)["passed"]
    # El rol runtime existe con ledger solo INSERT/SELECT (rutina de grants reutilizada).
    privileges = world.sql(db, "SELECT has_table_privilege('dms_%s_rt', 'auditoria_eventos', 'UPDATE')" % db)
    assert privileges[0][0] is False


def test_unlisted_actor_halts_before_any_write(world: World) -> None:
    db = world.clone()
    world.sql(db, "INSERT INTO auditoria_eventos (usuario, tipo_accion, resultado) VALUES ('intruso', 'X', 'EXITO')")
    with pytest.raises(ActorReconciliationHalt) as info:
        world.adopt(db, policy_document())
    assert any("intruso" in reason for reason in info.value.reasons)
    assert world.org(db)[1:] == ("FAILED", "actors")
    assert world.sql(db, "SELECT count(*) FROM equipos_integrantes WHERE account_id IS NOT NULL")[0][0] == 0
    assert world.sql("dms_control_t24", "SELECT count(*) FROM legacy_actor_map")[0][0] == 0


def test_existing_accounts_link_exactly_and_idempotently(world: World) -> None:
    db = world.clone()
    world.adopt(db, policy_document())  # registra el tenant, sin cuentas
    org_id = world.org(db)[0]
    for login, role in (("oa.t24", "OA"), ("tc.t24", "TC")):
        world.sql("dms_control_t24",
                  "INSERT INTO accounts (login, display_name, role, organization_id, active) "
                  "VALUES (%s, %s, %s, %s::uuid, false)", (f"{login}.{db}", login, role, org_id))
    policy = policy_document(oa=f"oa.t24.{db}", tc=f"tc.t24.{db}")
    before = world.capture(db)
    first = world.adopt(db, policy)
    assert first.actors["totals"]["linked"] == 2
    assert first.actors["membership_rows_linked"] == 2  # solo las 2 filas exactas de TC
    linked = dict(world.sql(db, "SELECT usuario, count(account_id) FROM equipos_integrantes GROUP BY usuario"))
    assert linked == {TECH: 2, TECH_VARIANT: 0, "demo-operador": 0, "Test 1": 0}
    assert world.sql("dms_control_t24", "SELECT count(*) FROM legacy_actor_map")[0][0] == 2
    again = world.adopt(db, policy)
    assert again.actors["membership_rows_linked"] == 0
    assert world.sql("dms_control_t24", "SELECT count(*) FROM legacy_actor_map")[0][0] == 2
    after = world.capture(db)
    assert after["additive_data"]["equipos_integrantes.account_id_non_null"] == 2
    assert baseline_p2.compare(before, after)["passed"]
    assert after["ledger"] == before["ledger"]


def test_mismatched_account_and_conflicting_membership_halt_without_writes(world: World) -> None:
    db = world.clone()
    world.adopt(db, policy_document())
    org_id = world.org(db)[0]
    world.sql("dms_control_t24",
              "INSERT INTO accounts (login, display_name, role, organization_id, active) "
              "VALUES (%s, 'x', 'OA', %s::uuid, false)", (f"wrong.role.{db}", org_id))
    with pytest.raises(ActorReconciliationHalt):
        world.adopt(db, policy_document(tc=f"wrong.role.{db}"))
    assert world.sql("dms_control_t24", "SELECT count(*) FROM legacy_actor_map")[0][0] == 0
    # Membresía ya asignada a otra cuenta
    world.sql("dms_control_t24",
              "INSERT INTO accounts (login, display_name, role, organization_id, active) "
              "VALUES (%s, 'x', 'TC', %s::uuid, false)", (f"tc.ok.{db}", org_id))
    world.sql(db, "UPDATE equipos_integrantes SET account_id = gen_random_uuid() WHERE usuario = %s", (TECH,))
    with pytest.raises(ActorReconciliationHalt):
        world.adopt(db, policy_document(tc=f"tc.ok.{db}"))
    assert world.sql("dms_control_t24", "SELECT count(*) FROM legacy_actor_map")[0][0] == 0


def test_already_adopted_tenant_is_not_marked_failed_by_a_later_halt(world: World) -> None:
    db = world.clone()
    world.adopt(db, policy_document(), first_oa_login=f"first.{db}", first_oa_name="Primer OA")
    assert world.org(db)[1] == "PENDING_ADMIN_ACTIVATION"
    world.sql(db, "INSERT INTO auditoria_eventos (usuario, tipo_accion, resultado) VALUES ('intruso', 'X', 'EXITO')")
    with pytest.raises(ActorReconciliationHalt):
        world.adopt(db, policy_document(), first_oa_login=f"first.{db}", first_oa_name="Primer OA")
    assert world.org(db)[1] == "PENDING_ADMIN_ACTIVATION"


def test_preflight_rejects_unknown_revision_and_wrong_owner(world: World) -> None:
    db = world.clone()
    world.sql(db, "UPDATE alembic_version SET version_num = '0029'")
    with pytest.raises(Exception):
        world.adopt(db, policy_document())
    assert world.sql("dms_control_t24", "SELECT id FROM organizations WHERE db_name=%s", (db,)) == []


def test_restore_style_strict_comparison_distinguishes_original_from_adopted(world: World) -> None:
    original = world.capture("p2_t24_tpl")
    clone = world.clone()
    assert baseline_p2.compare(original, world.capture(clone), strict=True)["passed"]
    world.adopt(clone, policy_document())
    assert not baseline_p2.compare(original, world.capture(clone), strict=True)["passed"]
