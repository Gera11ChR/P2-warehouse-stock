"""Focused unittest tests. Avoid backend/conftest.py: it starts PostgreSQL.

Run with backend/.venv/bin/python -B -m unittest from the repository root.
All psycopg and subprocess entry points are replaced with mocks.
"""

import contextlib
from dataclasses import replace
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent / "backend"))
# Do not read local credentials/config for this offline suite.
from pydantic_settings import BaseSettings
_settings_init = BaseSettings.__init__


def offline_settings(self, **kwargs):
    _settings_init(self, **{**kwargs, "_env_file": None})


with patch.dict(os.environ, {"P2_ENV": "development", "P2_DATABASE_URL": "postgresql://invalid/unused",
                            "P2_CONTROL_DATABASE_URL": "postgresql://invalid/unused",
                            "ALLOWED_ORIGINS": "http://localhost:5173"}, clear=True), \
        patch.object(BaseSettings, "__init__", offline_settings):
    from app.provisioning import adopt as a
    from app.provisioning import cli


def targets():
    tenant = a.RehearsalTarget("p2_actor_discovery", 20001, "7700000000000000001",
        "/var/lib/postgresql/t24-actor-discovery-v2/data",
        "/var/lib/postgresql/t24-actor-discovery-v2/socket", 65424, "t24_restore")
    return a.RehearsalTargets(tenant, replace(tenant, database="dms_control_rehearsal", database_oid=20002))


def url(pin):
    return f"postgresql://{pin.user}@:{pin.port}/{pin.database}?host={pin.socket}"


class FakeConnection:
    def __init__(self, pin, events, override=None):
        self.identity = {**vars(pin), "current_user": pin.user, "listener": "",
                         "socket_permissions": "0700", "in_recovery": False, "version": 180006}
        self.identity.update(override or {})
        self.events = events

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    @contextlib.contextmanager
    def transaction(self, **kw):
        self.events.append(("transaction", kw))
        yield
        self.events.append(("rollback", kw))

    def execute(self, statement, *params):
        self.events.append(("sql", statement))
        if statement not in (a._TARGET_IDENTITY_SQL,
                              "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY",
                              "SET LOCAL search_path=pg_catalog", "SET LOCAL statement_timeout='15s'"):
            raise AssertionError("unexpected SQL in offline target-guard test")
        return types.SimpleNamespace(fetchone=lambda: (self.identity,))


class Guards(unittest.TestCase):
    def setUp(self):
        self.pins = targets()
        self.request = a.AdoptionRequest("dms_telecom", "DMS-Telecom", database=self.pins.tenant.database,
                                        owner_role="t24_restore")
        self.events = []
        self.overrides = {}
        for p in (patch.dict(os.environ, {}, clear=True),
                  patch.object(a.psycopg, "connect", side_effect=self.connect),
                  patch.object(a.subprocess if hasattr(a, "subprocess") else cli.subprocess,
                               "run", side_effect=AssertionError("real process forbidden"))):
            p.start()
            self.addCleanup(p.stop)
        self.mocks = {}
        for name in ("_register", "_audit", "apply_tenant_chain", "_apply_grants",
                     "verify_tenant_metadata", "_register_first_oa", "_mark_pending_activation",
                     "reconcile_legacy_actors", "_preflight"):
            mock = Mock()
            p = patch.object(a, name, mock)
            p.start()
            self.addCleanup(p.stop)
            self.mocks[name] = mock

    def connect(self, dsn, **kw):
        parsed = a.make_url(dsn)
        self.events.append(("connect", parsed.database))
        pin = self.pins.tenant if parsed.database == self.pins.tenant.database else self.pins.control
        return FakeConnection(pin, self.events, self.overrides.get(pin.database))

    def call(self, **kw):
        return a.adopt_tenant(self.request, **{
            "admin_url": url(self.pins.tenant), "control_url": url(self.pins.control),
            "policy": (), "rehearsal_targets": self.pins, **kw})

    def assert_no_writes(self):
        for name, mock in self.mocks.items():
            if name != "_preflight":
                mock.assert_not_called()

    def test_missing_explicit_targets_or_control_url_has_no_fallback(self):
        for kw in ({"rehearsal_targets": None}, {"control_url": None}, {"admin_url": ""}):
            with self.assertRaises(a.AdoptionError):
                self.call(**kw)
        a.psycopg.connect.assert_not_called()
        self.assert_no_writes()

    def test_production_and_maintenance_targets_rejected_before_connect(self):
        for changed in (replace(self.pins.tenant, system_identifier=a.SOURCE_SYSTEM_IDENTIFIER),
                        replace(self.pins.tenant, socket="/var/run/postgresql"),
                        replace(self.pins.tenant, data_directory="/var/lib/postgresql/18/main"),
                        replace(self.pins.tenant, port=5432),
                        replace(self.pins.tenant, database="p2"),
                        replace(self.pins.tenant, database="postgres")):
            with self.subTest(changed=changed):
                with self.assertRaises(a.AdoptionError):
                    self.call(rehearsal_targets=replace(self.pins, tenant=changed))
        a.psycopg.connect.assert_not_called()
        self.assert_no_writes()

    def test_dsn_overrides_and_tcp_and_wrong_db_rejected_before_connect(self):
        good = url(self.pins.tenant)
        bad = [good + "&hostaddr=127.0.0.1", good + "&port=5432", good + "&service=prod",
               good + "&options=-c+role%3Dpostgres", good + "&dbname=p2",
               good + "&host=/other", good.replace("?host=", "?service="),
               good.replace("@:", "@localhost:"), good.replace("65424", "65425"),
               good.replace("p2_actor_discovery", "p2"), good.replace("t24_restore", "postgres"),
               "not a DSN SECRET_MARKER"]
        for dsn in bad:
            with self.subTest(dsn=dsn):
                with self.assertRaises(a.AdoptionError) as exc:
                    self.call(admin_url=dsn)
                self.assertNotIn("SECRET_MARKER", str(exc.exception))
        a.psycopg.connect.assert_not_called()
        self.assert_no_writes()

    def test_environment_overrides_rejected(self):
        for key in ("PGHOSTADDR", "PGSERVICE", "PGOPTIONS", "PGDATABASE", "PGUSER", "PGPORT"):
            with patch.dict(os.environ, {key: "untrusted"}):
                with self.assertRaises(a.AdoptionError):
                    self.call()
        a.psycopg.connect.assert_not_called()
        self.assert_no_writes()

    def test_tenant_control_confusion_rejected(self):
        for control in (self.pins.tenant,
                        replace(self.pins.control, socket="/tmp/other"),
                        replace(self.pins.control, system_identifier="88888")):
            with self.assertRaises(a.AdoptionError):
                self.call(rehearsal_targets=replace(self.pins, control=control))
        a.psycopg.connect.assert_not_called()
        self.assert_no_writes()

    def test_every_actual_identity_field_is_pinned_before_first_write(self):
        changes = {"database": "p2", "database_oid": 991, "user": "postgres",
                   "current_user": "postgres", "system_identifier": a.SOURCE_SYSTEM_IDENTIFIER,
                   "data_directory": "/wrong", "socket": "/wrong", "port": 5432,
                   "listener": "*", "socket_permissions": "0777", "in_recovery": True,
                   "version": 170000}
        for endpoint in (self.pins.tenant, self.pins.control):
            for key, value in changes.items():
                self.overrides = {endpoint.database: {key: value}}
                with self.subTest(endpoint=endpoint.database, key=key):
                    with self.assertRaises(a.AdoptionError):
                        self.call()
                    self.assert_no_writes()

    def test_initial_preflight_failure_occurs_before_registry(self):
        self.mocks["_preflight"].side_effect = a.AdoptionError("bad revision/owner")
        with self.assertRaises(a.AdoptionError):
            self.call()
        self.assert_no_writes()

    def test_verified_targets_are_forwarded_to_every_mutating_helper(self):
        self.mocks["_preflight"].return_value = {"revision": "0030"}
        self.mocks["_register"].return_value = ("org", "PROVISIONING")
        self.mocks["apply_tenant_chain"].return_value = "0031"
        self.mocks["_apply_grants"].return_value = types.SimpleNamespace(runtime_role="dms_p2_rt")
        self.mocks["verify_tenant_metadata"].return_value = types.SimpleNamespace(passed=True)
        self.mocks["reconcile_legacy_actors"].return_value = {"totals": {}, "membership_rows_linked": 0}
        result = self.call()
        self.assertEqual(result.first_oa, "deferred")
        for name in ("apply_tenant_chain", "_apply_grants", "verify_tenant_metadata"):
            self.assertEqual(a.make_url(self.mocks[name].call_args.kwargs["admin_url"]),
                             a.make_url(url(self.pins.tenant)))
        self.mocks["_register_first_oa"].assert_not_called()
        # At least both initial reads finish their forced rollbacks before registry.
        tx = [event for event in self.events if event[0] == "transaction"]
        self.assertTrue(len(tx) >= 8)
        self.assertTrue(all(kw == {"force_rollback": True} for _, kw in tx))


class CLI(unittest.TestCase):
    def test_environment_cannot_supply_missing_required_adopt_targets(self):
        args = ["adopt-tenant", "--slug", "dms_telecom", "--display-name", "DMS-Telecom",
                "--policy", "unused"]
        with patch.dict(os.environ, {"P2_ADMIN_DATABASE_URL": "production", "P2_CONTROL_DATABASE_URL": "production"}):
            with contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    cli._build_parser().parse_args(args)

    def test_cli_forwards_only_the_explicit_rehearsal_targets(self):
        pins = targets()
        args = ["adopt-tenant", "--slug", "dms_telecom", "--display-name", "DMS-Telecom",
                "--database", pins.tenant.database, "--admin-url", url(pins.tenant),
                "--control-url", url(pins.control), "--rehearsal-targets", "pins.json",
                "--policy", "policy.json"]
        result = types.SimpleNamespace(slug="dms_telecom", state="PROVISIONING",
            database=pins.tenant.database, revision="0031", first_oa="deferred",
            actors={"totals": {}, "actors": []})
        with patch.object(cli, "load_rehearsal_targets", return_value=pins), \
                patch.object(cli, "load_policy", return_value=()), \
                patch.object(cli, "adopt_tenant", return_value=result) as adopt, \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(args), 0)
        self.assertEqual(adopt.call_args.kwargs["rehearsal_targets"], pins)
        self.assertEqual(adopt.call_args.kwargs["admin_url"], url(pins.tenant))
        self.assertEqual(adopt.call_args.kwargs["control_url"], url(pins.control))
        request = adopt.call_args.args[0]
        self.assertEqual((request.slug, request.display_name), ("dms_telecom", "DMS-Telecom"))

    def test_target_file_is_explicit_and_parsed_without_credentials(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "pins.json"
            pins = targets()
            path.write_text(json.dumps({"tenant": vars(pins.tenant), "control": vars(pins.control)}))
            self.assertEqual(a.load_rehearsal_targets(str(path)), pins)
            path.write_text('{"tenant": {"unknown": 1}}')
            with self.assertRaises(a.AdoptionError):
                a.load_rehearsal_targets(str(path))

    def test_registry_endpoint_mismatch_prevents_registry_and_audit_writes(self):
        pins = targets()
        request = a.AdoptionRequest("dms_telecom", "DMS-Telecom", database=pins.tenant.database)
        connection = Mock()
        connection.execute.side_effect = [types.SimpleNamespace(fetchone=lambda: (
            "org", "PROVISIONING", request.display_name, request.database, request.runtime_role,
            "/unauthorized", 5432)), types.SimpleNamespace(fetchone=lambda: None)]
        with patch.object(a, "_audit") as audit:
            with self.assertRaises(a.AdoptionError):
                a._register(connection, request, admin_url=url(pins.tenant), correlation_id="test")
            audit.assert_not_called()
        self.assertTrue(all(call.args[0].startswith("SELECT") for call in connection.execute.call_args_list))


if __name__ == "__main__":
    unittest.main()
