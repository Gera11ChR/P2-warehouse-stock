"""T24 follow-up OFFLINE tests: synthetic files only; real processes forbidden.

No protected Phase C/v2 file, private owner policy or database is accessed.
Mocked execution results are preparation checks, never live acceptance receipts.
"""

import ast
from collections import defaultdict
from contextlib import contextmanager, redirect_stderr, redirect_stdout
import copy
from dataclasses import dataclass, field
import io
import json
import os
from pathlib import Path
import re
import signal
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import t24_acceptance_followup as f


def policy():
    # Owner strings are used to exercise byte preservation. These are fixture
    # policies, not evidence of a retained export or production identities.
    return {"version": 1, "entries": [
        {"legacy_actor": actor, "status": "LINK" if role else "HISTORICAL_ONLY",
         "intended_role": role, "account_login": None} for actor, role in f.APPROVED]}


def baseline():
    # Reuse a known synthetic baseline fixture, without running its tests.
    from test_t24_phase_c_rehearsal import after_baseline, before_baseline
    return after_baseline(before_baseline())


def pure_adoption():
    """Compile the existing pure parser/planner unchanged; no application import."""
    path = f.c.REPO / "backend/app/provisioning/adopt.py"
    tree = ast.parse(path.read_bytes(), filename=str(path))
    names = {"STATUS_LINK", "STATUS_HISTORICAL_ONLY", "LINKABLE_ROLES", "POLICY_VERSION",
             "AdoptionError", "ActorReconciliationHalt", "PolicyEntry", "ActorDecision",
             "ReconciliationPlan", "parse_policy", "plan_reconciliation", "report_dict"}
    selected = []
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module == "__future__":
            selected.append(node)
        elif isinstance(node, (ast.ClassDef, ast.FunctionDef)) and node.name in names:
            selected.append(node)
        elif isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in names for t in node.targets):
            selected.append(node)
    module = ModuleType("t24_followup_existing_pure_adoption")
    module.__dict__.update(dataclass=dataclass, field=field, defaultdict=defaultdict, json=json)
    sys.modules[module.__name__] = module
    exec(compile(ast.Module(body=selected, type_ignores=[]), str(path), "exec"), module.__dict__)
    return module


class OfflineCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir="/tmp/opencode")
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.source = self.base / "phase-c-fixture"
        self.root = self.base / "followup"
        self.owner_policy = self.base / "owner-policy.json"
        self.source.mkdir(mode=0o700)
        (self.source / "data").mkdir(mode=0o700)
        (self.source / "socket").mkdir(mode=0o700)
        for directory in ("base", "global", "pg_wal", "pg_xact", "pg_tblspc"):
            (self.source / "data" / directory).mkdir(mode=0o700)
        for name, data in {"PG_VERSION": b"18\n", "postgresql.conf": b"max_connections = 100\n",
                "postgresql.auto.conf": b"# fixture\n", "pg_hba.conf": b"local all all trust\n",
                "pg_ident.conf": b"# fixture\n", "global/pg_control": b"fixture control",
                "pg_wal/0001": b"fixture WAL", "pg_xact/0000": b"fixture xact",
                "base/fixture": b"fixture relation"}.items():
            self.private(self.source / "data" / name, data)
        self.private(self.owner_policy, json.dumps(policy()).encode())
        for p in (patch.object(f, "SOURCE", self.source), patch.object(f, "ROOT", self.root),
                  patch.object(f, "POLICY", self.owner_policy),
                  patch.object(f.subprocess, "run", side_effect=AssertionError("real subprocess forbidden")),
                  patch.object(f.c, "privileged_export", side_effect=AssertionError("retained export forbidden")),
                  patch.object(f.signal, "signal", return_value=signal.SIG_DFL)):
            p.start()
            self.addCleanup(p.stop)
        self.r = f.Followup({"policy": policy(), "code": {}, "fields": [], "baseline": baseline(),
            "report": {"actor_totals": {"policy_entries": 19, "occurrences": 1780, "linked": 0,
                "deferred_no_login": 10, "deferred_account_not_found": 0, "historical_only": 9,
                "not_observed": 0}}})
        self.r.baseline = f.c.load_module("t24_followup_test_baseline", f.c.REPO / "backend/scripts/baseline_p2.py")

    def private(self, path, data):
        path.write_bytes(data)
        path.chmod(0o600)

    @contextmanager
    def connect(self, execute):
        class Connection:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            @contextmanager
            def transaction(self, **kwargs):
                yield

        conn = Connection()
        conn.execute = execute
        yield lambda *args, **kwargs: conn


class ColdCopy(OfflineCase):
    def test_complete_cluster_copy_has_equal_bytes_and_no_shared_inodes(self):
        manifest = f.tree_manifest(self.source / "data")
        f.cold_copy(self.source / "data", self.base / "copy", manifest)
        self.assertEqual(f.tree_manifest(self.base / "copy"), manifest)
        for name, entry in manifest.items():
            if not entry.get("directory"):
                src, dst = self.source / "data" / name, self.base / "copy" / name
                self.assertNotEqual(src.stat().st_ino, dst.stat().st_ino)
                self.assertEqual(dst.stat().st_nlink, 1)
        self.assertIn("pg_wal/0001", manifest)
        self.assertIn("pg_xact/0000", manifest)
        f.subprocess.run.assert_not_called()

    def test_existing_destination_is_not_overwritten(self):
        dest = self.base / "copy"
        dest.mkdir()
        self.private(dest / "marker", b"preserve")
        with self.assertRaises(FileExistsError):
            f.cold_copy(self.source / "data", dest, f.tree_manifest(self.source / "data"))
        self.assertEqual((dest / "marker").read_bytes(), b"preserve")

    def test_copy_destination_cannot_be_inside_or_alias_the_protected_source(self):
        source = self.source / "data"
        before = f.tree_manifest(source)
        for destination in (source, source / "new-copy", self.source):
            with self.assertRaises(f.Blocked):
                f.cold_copy(source, destination, before)
        self.assertEqual(f.tree_manifest(source), before)

    def test_changed_source_and_incomplete_copy_fail_closed(self):
        manifest = f.tree_manifest(self.source / "data")
        self.private(self.source / "data/pg_wal/0001", b"changed")
        with self.assertRaises(f.Blocked):
            f.cold_copy(self.source / "data", self.base / "copy", manifest)
        self.assertFalse((self.base / "copy").exists())

    def test_symlinks_hardlinks_special_files_and_nonprivate_directories_are_rejected(self):
        extra = self.source / "data/extra"
        extra.symlink_to(self.source / "data/PG_VERSION")
        with self.assertRaises(f.Blocked):
            f.tree_manifest(self.source)
        extra.unlink()
        os.link(self.source / "data/PG_VERSION", extra)
        with self.assertRaises(f.Blocked):
            f.tree_manifest(self.source)
        extra.unlink()
        os.mkfifo(extra)
        with self.assertRaises(f.Blocked):
            f.tree_manifest(self.source)
        extra.unlink()
        (self.source / "data").chmod(0o755)
        with self.assertRaises(f.Blocked):
            f.tree_manifest(self.source)

    def test_cold_layout_rejects_pid_socket_tablespaces_missing_wal_and_external_configs(self):
        f.verify_cold_layout()
        for relative, data in (("data/postmaster.pid", b"123"), ("socket/active", b"socket"),
                               ("data/pg_tblspc/123", b"external"), ("data/standby.signal", b"")):
            path = self.source / relative
            self.private(path, data)
            with self.subTest(relative=relative), self.assertRaises(f.Blocked):
                f.verify_cold_layout()
            path.unlink()
        for line in ("include = unsafe", "data_directory = unsafe", "shared_preload_libraries = unsafe",
                     "restore_command = unsafe", "hba_file = unsafe"):
            self.private(self.source / "data/postgresql.conf", line.encode())
            with self.subTest(line=line), self.assertRaises(f.Blocked):
                f.verify_cold_layout()
        self.private(self.source / "data/postgresql.conf", b"max_connections=100")
        (self.source / "data/pg_wal").rename(self.source / "data/renamed-wal")
        with self.assertRaises(f.Blocked):
            f.verify_cold_layout()
        (self.source / "data/renamed-wal").rename(self.source / "data/pg_wal")
        self.private(self.source / "data/PG_VERSION", b"17\n")
        with self.assertRaises(f.Blocked):
            f.verify_cold_layout()
        self.private(self.source / "data/PG_VERSION", b"18\n")
        self.private(self.source / "data/postgresql.auto.conf", b"port=5432")
        with self.assertRaises(f.Blocked):
            f.verify_cold_layout()

    def test_shutdown_and_physical_identity_are_required_but_not_a_new_system_id(self):
        good = f"Database system identifier: {f.SYSTEM}\nDatabase cluster state: shut down\n".encode()
        f.verify_control(good, stopped=True)
        for output in (good.replace(b"shut down", b"in production"),
                       good.replace(f.SYSTEM.encode(), f.c.PRODUCTION_SYSTEM.encode()),
                       good.replace(f.SYSTEM.encode(), f.c.SOURCE_SYSTEM.encode()),
                       good.replace(f.SYSTEM.encode(), b"99999")):
            with self.assertRaises(f.Blocked):
                f.verify_control(output, stopped=True)

    def test_source_process_and_socket_guards_use_readonly_proc_entries(self):
        proc = self.base / "proc"
        (proc / "1").mkdir(parents=True)
        (proc / "1/comm").write_text("postgres\n")
        (proc / "1/cmdline").write_bytes(b"postgres -D " + os.fsencode(str(self.source / "data")))
        (proc / "net").mkdir()
        (proc / "net/unix").write_text("header\n")
        real_path = Path

        def path(value):
            return proc / value.removeprefix("/proc/") if value.startswith("/proc/") else proc if value == "/proc" else real_path(value)

        with patch.object(f, "Path", side_effect=path):
            with self.assertRaises(f.Blocked):
                f.no_source_processes()
            (proc / "1/cmdline").write_bytes(b"postgres -D /some/other/cluster")
            f.no_source_processes()
            (proc / "net/unix").write_text("header\n0 0 0 0 0 0 0 " + str(self.source / "socket/.s.PGSQL.65425"))
            with self.assertRaises(f.Blocked):
                f.no_source_processes()


class PoliciesAndBaselines(OfflineCase):
    def test_owner_input_pins_fail_before_any_evidence_read(self):
        for path, policy_hash, report_hash in ((self.base / "wrong-policy", f.POLICY_SHA256, f.EVIDENCE_SHA256),
                (self.owner_policy, "0" * 64, f.EVIDENCE_SHA256),
                (self.owner_policy, f.POLICY_SHA256, "0" * 64)):
            with patch.object(f.c, "read_private") as read, self.assertRaises(f.Blocked):
                f.load_source(path, policy_hash, report_hash)
            read.assert_not_called()

    def test_changed_report_hash_is_rejected_before_using_its_contents(self):
        for name in ("code", "retained"):
            (self.source / name).mkdir(mode=0o700)
        with patch.object(f.c, "read_private", return_value=b"changed report") as read, self.assertRaises(f.Blocked):
            f.load_source(self.owner_policy, f.POLICY_SHA256, f.EVIDENCE_SHA256)
        self.assertEqual(read.call_count, 1)
        f.c.privileged_export.assert_not_called()

    def test_phase_c_success_flags_are_required_even_with_matching_fixture_report_hash(self):
        for name in ("code", "retained"):
            (self.source / name).mkdir(mode=0o700)
        accepted = {"status": "PHASE_C_REHEARSAL_PASS", "rollback_proven": True,
            "protected_unchanged": True, "cleanup_errors": [], "production_certified": False,
            "account_activation_deferred": True, "organization_state": "PROVISIONING",
            "isolated_system_identifier": f.SYSTEM}
        for key, value in (("status", "BLOCKED"), ("rollback_proven", False),
                           ("protected_unchanged", False), ("cleanup_errors", ["error"]),
                           ("production_certified", True), ("organization_state", "ACTIVE"),
                           ("isolated_system_identifier", f.c.PRODUCTION_SYSTEM)):
            raw = json.dumps({**accepted, key: value}).encode()
            fixture_hash = f.c.digest(raw)
            with patch.object(f, "EVIDENCE_SHA256", fixture_hash), \
                    patch.object(f.c, "read_private", return_value=raw) as read, self.assertRaises(f.Blocked):
                f.load_source(self.owner_policy, f.POLICY_SHA256, fixture_hash)
            self.assertEqual(read.call_count, 1)

    def test_approved_policy_is_unchanged_and_test_link_policy_preserves_all_classes(self):
        original = policy()
        before = copy.deepcopy(original)
        linked, negative = f.classify_policy(original)
        self.assertEqual(original, before)
        self.assertEqual(len(linked["entries"]), 19)
        self.assertEqual(len(negative["entries"]), 18)
        self.assertNotIn("p2admin", {e["legacy_actor"] for e in negative["entries"]})
        for a, b in zip(original["entries"], linked["entries"]):
            self.assertEqual({k: v for k, v in a.items() if k != "account_login"},
                             {k: v for k, v in b.items() if k != "account_login"})
            self.assertEqual(b["account_login"], f.TEST_LOGINS.get(a["legacy_actor"]))
        self.assertEqual(sum(e["account_login"] is not None for e in linked["entries"]), 10)
        self.assertIn("JOEL MUÑOZ MALDONADO", f.TEST_LOGINS)
        self.assertIn("Jesús Guillermo Bautista S.", f.TEST_LOGINS)

    def test_role_case_whitespace_accent_and_historical_exclusion_cannot_change(self):
        for index, mutation in ((0, {"intended_role": "TC"}), (1, {"legacy_actor": " carlos"}),
                                (5, {"legacy_actor": "JOEL MUNOZ MALDONADO"}),
                                (10, {"status": "LINK", "intended_role": "OA"}),
                                (0, {"account_login": "real-login"})):
            document = policy()
            document["entries"][index].update(mutation)
            with self.assertRaises(f.Blocked):
                f.classify_policy(document)

    def test_existing_parser_and_planner_link_ten_and_exclude_nine(self):
        ad = pure_adoption()
        linked, negative = f.classify_policy(policy())
        inv = {("administradores", "actor_id"): [(a.encode(), 1) for a, role in f.APPROVED]}
        accounts = {login: ("fixture-" + login, "fixture-org", dict(f.APPROVED)[actor])
                    for actor, login in f.TEST_LOGINS.items()}
        plan = ad.plan_reconciliation(inv, ad.parse_policy(linked), accounts, "fixture-org")
        self.assertEqual(len(plan.by_status("linked")), 10)
        self.assertEqual(len(plan.by_status("historical_only")), 9)
        with self.assertRaises(ad.ActorReconciliationHalt) as result:
            ad.plan_reconciliation(inv, ad.parse_policy(negative), accounts, "fixture-org")
        self.assertTrue(any("p2admin" in reason for reason in result.exception.reasons))

    def test_full_baseline_equality_for_negative_and_activation_and_only_expected_links(self):
        before = baseline()
        self.assertTrue(self.r.compare(before, copy.deepcopy(before), links=0)["passed"])
        mapped = copy.deepcopy(before)
        mapped["additive_data"]["equipos_integrantes.account_id_non_null"] = 11
        self.assertTrue(self.r.compare(before, mapped, links=11)["passed"])
        self.assertTrue(self.r.compare(mapped, copy.deepcopy(mapped), links=11)["passed"])
        for key, value in (("rows", {}), ("ledger", {}), ("stock", {}), ("movements", {}),
                           ("revision", "0030"), ("database", "p2"), ("functions", {"evil": "x"})):
            after = copy.deepcopy(before)
            after[key] = value
            with self.subTest(key=key), self.assertRaises(f.Blocked):
                self.r.compare(before, after, links=0)
        with self.assertRaises(f.Blocked):
            self.r.compare(before, mapped, links=0)
        with self.assertRaises(f.Blocked):
            self.r.compare(before, mapped, links=10)

    def test_no_new_schema_or_check_equivalence_waiver(self):
        before = baseline()
        after = copy.deepcopy(before)
        after["columns"]["equipos_integrantes"].append({"name": "unexpected", "type": "text"})
        with self.assertRaises(f.Blocked):
            self.r.compare(before, after, links=0)

    def test_secret_values_cannot_enter_reports_or_logs(self):
        self.r.key = "fixture-fernet-key"
        self.r.activation = SimpleNamespace(password="fixture-private-password", secret="fixture-private-totp")
        for value in (self.r.key, self.r.activation.password, self.r.activation.secret):
            with self.assertRaises(f.Blocked):
                self.r.secret_free({"details": "leak:" + value})
        self.r.secret_free({"activation": {"password_verified": True, "encrypted_totp_verified": True}})


class EndpointsAndCLI(OfflineCase):
    def cli_files(self):
        self.root.mkdir(mode=0o700)
        self.r.targets = {db: SimpleNamespace(database=db) for db in (f.c.TENANT, f.c.CONTROL)}
        linked, negative = f.classify_policy(policy())
        for name, document in (("deferred_policy.json", policy()), ("test_link_policy.json", linked),
                               ("negative_policy.json", negative), ("targets.json", {
                                   "tenant": vars(self.r.targets[f.c.TENANT]),
                                   "control": vars(self.r.targets[f.c.CONTROL])})):
            f.c.write_json(self.root / name, document)

    def targets(self):
        class Error(Exception):
            pass

        from urllib.parse import parse_qs, urlsplit

        def checked(url, target):
            parsed = urlsplit(url or "")
            if (parsed.scheme not in {"postgresql", "postgresql+psycopg"} or parsed.hostname is not None
                    or parsed.username != f.c.ADMIN or parsed.password is not None
                    or parsed.port != f.PORT or parsed.path != "/" + target.database
                    or parse_qs(parsed.query) != {"host": [str(self.root / "socket")]}):
                raise Error()
            return url

        self.r.targets = {db: SimpleNamespace(database=db) for db in (f.c.TENANT, f.c.CONTROL)}
        self.r.adopt = SimpleNamespace(_checked_url=Mock(side_effect=checked), AdoptionError=Error,
            _pin_connection=Mock(), psycopg=SimpleNamespace(connect=Mock()))

    def test_only_independent_socket_port_database_and_explicit_role_are_accepted(self):
        self.targets()
        conn = SimpleNamespace(close=Mock())
        self.r.original_connect = Mock(return_value=conn)
        from urllib.parse import quote
        for url in (self.r.url(f.c.TENANT), self.r.url(f.c.TENANT).replace(str(self.root / "socket"), quote(str(self.root / "socket"), safe=""))):
            self.assertIs(self.r.checked_connect(url, autocommit=True), conn)
        self.r.adopt._pin_connection.assert_called()
        for url in (self.r.url(f.c.TENANT).replace(str(self.root), str(self.source)),
                    self.r.url(f.c.TENANT).replace(str(f.PORT), "5432"),
                    self.r.url(f.c.TENANT).replace(f.c.TENANT, "p2"),
                    self.r.url(f.c.TENANT) + "&options=-c+role=postgres", None):
            with self.subTest(url=url), self.assertRaises(f.Blocked):
                self.r.checked_connect(url)
        for kw in ({"host": "production"}, {"options": "-c role=postgres"}):
            with self.assertRaises(f.Blocked):
                self.r.checked_connect(self.r.url(f.c.CONTROL), **kw)
        self.r.adopt._pin_connection.side_effect = f.Blocked("OID differs")
        with self.assertRaises(f.Blocked):
            self.r.checked_connect(self.r.url(f.c.CONTROL))
        conn.close.assert_called_once()

    def test_original_postgres_operations_and_restore_tools_are_forbidden(self):
        with self.assertRaises(f.Blocked):
            self.r.tool("pg_ctl", ["-D", str(self.source / "data"), "start"])
        for name in ("pg_restore", "initdb", "psql", "sudo"):
            with self.assertRaises(f.Blocked):
                self.r.tool(name, [])
        with self.assertRaises(f.Blocked):
            self.r.tool("pg_ctl", ["-D", str(self.root / "data"), "restart"])
        f.subprocess.run.assert_not_called()

    def test_startup_uses_only_copy_and_explicit_private_socket_without_tcp(self):
        args = self.r.start_args()
        self.assertEqual(args[:2], ["-D", str(self.root / "data")])
        self.assertNotIn(str(self.source), " ".join(args))
        options = args[-1]
        for part in (str(self.root / "socket"), "-p 65426", "listen_addresses=", "unix_socket_permissions=0700", "log_statement=none"):
            self.assertIn(part, options)

    def test_migration_subprocess_is_pinned_to_staged_code_and_copy(self):
        self.targets()
        self.r.application_subprocess = Mock(return_value="fixture-result")
        args = [sys.executable, "-m", "alembic", "-x", "tenant_url=" + self.r.url(f.c.TENANT), "upgrade", "head"]
        kw = {"cwd": self.root / "code/backend", "env": {"P2_DATABASE_URL": self.r.url(f.c.TENANT),
            "P2_CONTROL_DATABASE_URL": self.r.url(f.c.CONTROL), "PGOPTIONS": "-c role=" + f.c.OWNER,
            "PYTHONPATH": str(self.root / "code/backend")}}
        self.assertEqual(self.r.checked_migration(args, **kw), "fixture-result")
        for change in (lambda k: k.update(cwd=f.c.REPO / "backend"),
                       lambda k: k["env"].update(PGHOST="production"),
                       lambda k: k["env"].update(P2_CONTROL_DATABASE_URL="postgresql:///dms_control")):
            other = copy.deepcopy(kw)
            change(other)
            with self.assertRaises(f.Blocked):
                self.r.checked_migration(args, **other)
        with self.assertRaises(f.Blocked):
            self.r.checked_migration(["sudo", "anything"], **kw)

    def test_actual_cli_arguments_include_policy_and_all_copy_identity_pins(self):
        self.cli_files()
        result = object()

        def main(args):
            self.assertEqual(args[0], "adopt-tenant")
            for name, value in (("--admin-url", self.r.url(f.c.TENANT)),
                                ("--control-url", self.r.url(f.c.CONTROL)),
                                ("--rehearsal-targets", str(self.root / "targets.json")),
                                ("--first-oa-login", f.TEST_LOGINS["demo-operador"])):
                self.assertEqual(args[args.index(name) + 1], value)
            self.r.cli.adopt_tenant()
            return 0

        self.r.adopt = SimpleNamespace(adopt_tenant=Mock(return_value=result))
        self.r.cli = SimpleNamespace(adopt_tenant=Mock(), main=main)
        self.assertIs(self.r.cli_adopt("deferred_policy.json", first_oa=True), result)
        self.r.adopt.adopt_tenant.assert_called_once()

    def test_negative_cli_requires_real_reconciliation_halt_not_any_nonzero_exit(self):
        self.cli_files()
        ad = pure_adoption()

        def main(args):
            try:
                self.r.cli.adopt_tenant()
            except ad.ActorReconciliationHalt:
                return 1

        self.r.adopt = SimpleNamespace(adopt_tenant=Mock(side_effect=ad.ActorReconciliationHalt(
            "fixture", ["auditoria_eventos.usuario: actor p2admin"])), ActorReconciliationHalt=ad.ActorReconciliationHalt)
        self.r.cli = SimpleNamespace(adopt_tenant=Mock(), main=main)
        self.assertEqual(self.r.cli_adopt("negative_policy.json", reject=True)["unmapped_actor"], "p2admin")
        self.r.cli.main = lambda args: 1
        with self.assertRaises(f.Blocked):
            self.r.cli_adopt("negative_policy.json", reject=True)

    def test_changed_private_policy_or_target_file_stops_before_cli(self):
        self.cli_files()
        self.r.cli = SimpleNamespace(main=Mock())
        self.private(self.root / "test_link_policy.json", b"changed")
        with self.assertRaises(f.Blocked):
            self.r.cli_adopt("test_link_policy.json")
        self.private(self.root / "targets.json", b"changed")
        with self.assertRaises(f.Blocked):
            self.r.cli_adopt("deferred_policy.json")
        self.r.cli.main.assert_not_called()

    def test_negative_case_compares_full_baseline_and_rejects_any_operational_mutation(self):
        self.root.mkdir()
        before = baseline()
        self.r.cli_adopt = Mock(return_value={"cli_exitcode": 1, "unmapped_actor": "p2admin"})
        self.r.control_state = Mock(return_value=("fixture-org", "FAILED"))
        self.r.verify_actors = Mock()
        self.r.capture = Mock(return_value=copy.deepcopy(before))
        with self.connect(lambda sql: SimpleNamespace(fetchone=lambda: (0,))) as driver:
            self.r.adopt = SimpleNamespace(psycopg=SimpleNamespace(connect=driver))
            self.r.negative_case(before)
            evidence = json.loads((self.root / "negative_result.json").read_bytes())
            self.assertTrue(evidence["baseline_comparison"]["passed"])
            changed = copy.deepcopy(before)
            changed["ledger"]["auditoria_eventos"]["ordered_sha256"] = "mutation"
            self.r.capture.return_value = changed
            with self.assertRaises(f.Blocked):
                self.r.negative_case(before)

    def test_exact_persisted_ten_mappings_and_eleven_memberships_are_required(self):
        rows = [(actor, "id-" + login, login, dict(f.APPROVED)[actor], "fixture-org")
                for actor, login in f.TEST_LOGINS.items()]
        members = [(actor, "id-" + login) for actor, login in f.TEST_LOGINS.items() if actor != "demo-operador"]
        members += [members[0], members[4]]  # 9 TC identities, 11 exact historical memberships
        members += [("demo-operador", None)] * 3 + [("Test 1", None)] * 6

        def execute(sql):
            return SimpleNamespace(fetchall=lambda: members if "usuario, account_id" in sql else rows,
                                   fetchone=lambda: (10,))

        with self.connect(execute) as driver:
            self.r.adopt = SimpleNamespace(psycopg=SimpleNamespace(connect=driver))
            self.r.control_state = Mock(return_value=("fixture-org", "PENDING_ADMIN_ACTIVATION"))
            result = SimpleNamespace(state="PENDING_ADMIN_ACTIVATION", revision="0031", actors={
                "membership_rows_linked": 11, "totals": {"policy_entries": 19, "occurrences": 1780,
                    "linked": 10, "deferred_no_login": 0, "deferred_account_not_found": 0,
                    "historical_only": 9, "not_observed": 0}})
            self.assertEqual(len(self.r.verify_links(result, new_memberships=11)["persisted_mappings"]), 10)
            result.actors["membership_rows_linked"] = 0
            self.r.verify_links(result, new_memberships=0)
            members[-1] = ("Test 1", rows[0][1])
            with self.assertRaises(f.Blocked):
                self.r.verify_links(result, new_memberships=0)

    def test_activation_io_never_emits_or_reuses_secret(self):
        driver = f.ActivationIO()
        self.assertEqual(driver.prompt_secret("password"), driver.prompt_secret("repeat"))
        driver.write("Secreto TOTP (se muestra una sola vez): FIXTURE-ONLY")
        self.assertEqual(driver.secret_displays, 1)
        with self.assertRaises(f.Blocked):
            driver.write("Secreto TOTP (se muestra una sola vez): another")
        with self.assertRaises(f.Blocked):
            driver.prompt("unexpected")

    def test_activation_calls_real_command_interface_only_for_copied_control(self):
        # Synthetic rows below are mock responses, not accounts or DB operations.
        from cryptography.fernet import Fernet
        self.root.mkdir()
        self.r.key = Fernet.generate_key().decode()
        state = {"active": False, "password": None, "secret": None}
        org = "fixture-org"

        def execute(sql):
            if "count(*) FROM accounts" in sql or "count(*) FROM sessions" in sql:
                return SimpleNamespace(fetchone=lambda: (0,))
            if "details::text" in sql:
                return SimpleNamespace(fetchall=lambda: [(json.dumps({"action": "activate-org-admin", "tenant_state": "ACTIVE"}),)])
            rows = [(login, dict(f.APPROVED)[actor], org, state["active"] if actor == "demo-operador" else False,
                     state["password"] if actor == "demo-operador" else None,
                     Fernet(self.r.key.encode()).encrypt(state["secret"].encode()).decode() if actor == "demo-operador" else None,
                     1 if actor == "demo-operador" else None) for actor, login in f.TEST_LOGINS.items()]
            return SimpleNamespace(fetchall=lambda: rows)

        def main(args):
            self.assertEqual(args, ["activate-org-admin", "--tenant", "dms_telecom", "--control-url", self.r.url(f.c.CONTROL)])
            driver = self.r.cli.CliIO()
            state["password"] = driver.prompt_secret("password")
            self.assertEqual(state["password"], driver.prompt_secret("repeat"))
            state["secret"] = "KRSXG5CTMVRXEZLU"
            driver.write("Secreto TOTP (se muestra una sola vez): " + state["secret"])
            self.assertEqual(len(driver.prompt_secret("totp")), 6)
            state["active"] = True
            return 0

        passwords = ModuleType("app.auth.passwords")
        passwords.verify_password = lambda plain, stored: plain == stored
        self.r.cli = SimpleNamespace(CliIO=Mock(), main=main)
        self.r.control_state = lambda: (org, "ACTIVE" if state["active"] else "PENDING_ADMIN_ACTIVATION")
        before = baseline()
        before["additive_data"]["equipos_integrantes.account_id_non_null"] = 11
        self.r.capture = Mock(return_value=copy.deepcopy(before))
        self.r.verify_actors = Mock()
        with self.connect(execute) as driver, patch.dict(sys.modules, {"app.auth.passwords": passwords}):
            self.r.adopt = SimpleNamespace(psycopg=SimpleNamespace(connect=driver))
            self.r.activation_case(before)
        self.assertEqual(self.r.report["organization_state"], "ACTIVE")
        self.assertEqual(self.r.report["activation"]["active_oa"], 1)
        self.assertNotIn(state["secret"], json.dumps(self.r.report))
        self.assertNotIn(state["password"], json.dumps(self.r.report))

    def test_relocation_changes_only_expected_copied_registry_and_requires_empty_identities(self):
        queries = []

        def execute(sql, params=()):
            queries.append((sql, params))
            return SimpleNamespace(fetchone=lambda: (0,), fetchall=lambda: [("fixture-org",)])

        self.r.control_state = Mock(return_value=("fixture-org", "PROVISIONING"))
        with self.connect(execute) as driver:
            self.r.adopt = SimpleNamespace(psycopg=SimpleNamespace(connect=driver))
            self.r.relocate_registry()
        updates = [(sql, params) for sql, params in queries if sql.startswith("UPDATE")]
        self.assertEqual(len(updates), 1)
        self.assertEqual(updates[0][1], (str(self.root / "socket"), f.PORT, f.c.TENANT,
                                       str(self.source / "socket"), f.c.PORT, f.c.TENANT_RT))

    def test_mapping_flow_uses_pending_oa_then_nine_tc_fixtures_and_idempotent_cli(self):
        self.root.mkdir()
        first = SimpleNamespace(actors={"totals": {"linked": 10}, "membership_rows_linked": 11})
        repeat = SimpleNamespace(actors={"totals": {"linked": 10}, "membership_rows_linked": 0})
        pending = SimpleNamespace(state="PENDING_ADMIN_ACTIVATION", first_oa=f.TEST_LOGINS["demo-operador"],
            actors={"totals": self.r.source["report"]["actor_totals"], "membership_rows_linked": 0})
        self.r.cli_adopt = Mock(side_effect=[pending, first, repeat])
        self.r.control_state = Mock(return_value=("fixture-org", "PENDING_ADMIN_ACTIVATION"))
        self.r.verify_links = Mock(return_value={"persisted_mappings": [{"fixture": "unchanged"}]})
        self.r.verify_actors = Mock()
        before = baseline()
        after = copy.deepcopy(before)
        after["additive_data"]["equipos_integrantes.account_id_non_null"] = 11
        self.r.capture = Mock(side_effect=[after, copy.deepcopy(after)])
        statements = []

        def execute(sql, params=()):
            statements.append((sql, params))
            return SimpleNamespace(fetchone=lambda: (1,))

        with self.connect(execute) as driver:
            self.r.adopt = SimpleNamespace(psycopg=SimpleNamespace(connect=driver))
            self.assertEqual(self.r.mapping_case(before), after)
        inserts = [(sql, params) for sql, params in statements if sql.startswith("INSERT")]
        self.assertEqual(len(inserts), 9)
        self.assertEqual({params[0] for sql, params in inserts}, set(f.TEST_LOGINS.values()) - {f.TEST_LOGINS["demo-operador"]})
        self.assertTrue(all("false" in sql and "password" not in sql for sql, params in inserts))
        self.assertEqual(self.r.report["idempotent_new_memberships"], 0)

    def test_shutdown_never_stops_source_and_requires_pid_and_socket_absence(self):
        self.root.mkdir()
        (self.root / "data").mkdir()
        (self.root / "socket").mkdir()
        output = f"Database system identifier: {f.SYSTEM}\nDatabase cluster state: shut down\n".encode()
        self.r.tool = Mock(return_value=(0, output))
        self.r.shutdown()
        stop = [call.args for call in self.r.tool.call_args_list if "stop" in call.args[1]]
        self.assertEqual(stop, [("pg_ctl", ["-D", str(self.root / "data"), "-m", "fast", "-w", "stop"])])
        self.private(self.root / "data/postmaster.pid", b"fixture PID")
        with self.assertRaises(f.Blocked):
            self.r.shutdown()


class FlowAndFailures(OfflineCase):
    def test_launcher_compiles_and_pins_exact_components_without_executing_it(self):
        launcher = (f.c.REPO / "run_t24_acceptance_followup.sh").read_text()
        for name in ("t24_acceptance_followup.py", "t24_phase_c_rehearsal.py"):
            match = re.search(r'"' + re.escape(name) + r'": "([0-9a-f]{64})"', launcher)
            self.assertIsNotNone(match)
            self.assertEqual(match[1], f.c.digest((f.c.REPO / name).read_bytes()))
        embedded = launcher.split("-c '\n", 1)[1].rsplit("\n' \"$@\"", 1)[0]
        compile(embedded, "followup_launcher_embedded", "exec")
        self.assertIn("ModuleType", embedded)
        f.subprocess.run.assert_not_called()

    def test_pinned_application_staging_import_is_offline_and_ignores_repository_environment(self):
        import psycopg
        self.root.mkdir(mode=0o700)
        (self.root / "home").mkdir(mode=0o700)
        self.r.source["code"] = f.c.code_files()
        self.r.source["report"]["database_identities"] = {
            db: {"database_oid": index + 100} for index, db in enumerate((f.c.TENANT, f.c.CONTROL))}
        before_env, before_path = dict(os.environ), list(sys.path)
        # Other offline suites may install fake app modules during collection.
        # This smoke check models the launcher's fresh process, then restores
        # those fixtures without weakening the real staging preflight.
        saved_apps = {name: module for name, module in sys.modules.items() if name.startswith("app")}
        for name in saved_apps:
            del sys.modules[name]
        try:
            with patch.object(psycopg, "connect", side_effect=AssertionError("database forbidden")) as connect, \
                    patch.dict(os.environ, {"P2_DATABASE_URL": "postgresql:///production"}):
                self.r.stage_code()
                self.assertEqual(os.environ["P2_DATABASE_URL"], self.r.url(f.c.TENANT))
                self.assertEqual(os.environ["P2_CONTROL_DATABASE_URL"], self.r.url(f.c.CONTROL))
                self.assertEqual(self.r.targets[f.c.TENANT].system_identifier, f.SYSTEM)
                self.assertEqual(self.r.targets[f.c.TENANT].data_directory, str(self.root / "data"))
                connect.assert_not_called()
                f.subprocess.run.assert_not_called()
        finally:
            os.environ.clear()
            os.environ.update(before_env)
            sys.path[:] = before_path
            for name in list(sys.modules):
                if name.startswith("app"):
                    del sys.modules[name]
            sys.modules.update(saved_apps)

    def prepare(self):
        self.r.source_stopped = Mock()
        self.r.stage_code = Mock()
        self.r.shutdown = Mock()
        self.r.acceptance = Mock(side_effect=lambda: self.r.report["steps"].append("fixture-acceptance"))
        self.r.adopt = SimpleNamespace(parse_policy=pure_adoption().parse_policy)
        self.r.targets = {db: SimpleNamespace(database=db) for db in (f.c.TENANT, f.c.CONTROL)}
        self.r.tool = Mock(return_value=(0, f"Database system identifier: {f.SYSTEM}\nDatabase cluster state: shut down\n".encode()))

    def test_mocked_flow_copies_then_starts_only_copy_and_preserves_source(self):
        self.prepare()
        before = f.tree_manifest(self.source)
        original_policy = self.owner_policy.read_bytes()
        report = self.r.run()
        self.assertEqual(report["status"], "T24_ACCEPTANCE_FOLLOWUP_PASS")
        self.assertTrue(report["protected_unchanged"])
        self.assertFalse(report["phase_c_repeated"])
        self.assertEqual(f.tree_manifest(self.source), before)
        self.assertEqual(self.owner_policy.read_bytes(), original_policy)
        self.assertEqual(f.tree_manifest(self.root / "data"), f.tree_manifest(self.source / "data"))
        self.r.shutdown.assert_called_once()
        for call in self.r.tool.call_args_list:
            if call.args[0] == "pg_ctl":
                self.assertEqual(call.args[1][:2], ["-D", str(self.root / "data")])
        self.assertEqual((self.root / "test_link_policy.json").stat().st_mode & 0o777, 0o600)
        self.assertTrue((self.root / "followup_evidence.json").is_file())
        f.subprocess.run.assert_not_called()
        f.c.privileged_export.assert_not_called()

    def test_preexisting_workspace_is_not_reused(self):
        self.prepare()
        self.root.mkdir()
        self.private(self.root / "marker", b"existing")
        with self.assertRaises(f.Blocked):
            self.r.run()
        self.assertEqual(list(self.root.iterdir()), [self.root / "marker"])
        self.r.tool.assert_not_called()

    def test_workspace_creation_race_preserves_existing_marker_and_never_starts(self):
        self.prepare()
        mkdir = Path.mkdir

        def race(path, *args, **kwargs):
            if path == self.root:
                mkdir(path, *args, **kwargs)
                self.private(path / "marker", b"existing work")
                raise FileExistsError()
            return mkdir(path, *args, **kwargs)

        with patch.object(Path, "mkdir", race):
            report = self.r.run()
        self.assertEqual(report["status"], "BLOCKED")
        self.assertEqual(list(self.root.iterdir()), [self.root / "marker"])
        self.r.tool.assert_not_called()

    def test_unconfirmed_cold_source_blocks_before_workspace_or_any_start(self):
        self.prepare()
        self.r.source_stopped.side_effect = f.Blocked("source not stopped")
        with self.assertRaises(f.Blocked):
            self.r.run()
        self.assertFalse(self.root.exists())
        self.r.tool.assert_not_called()

    def test_copy_failure_preserves_partial_workspace_and_safe_failure_report(self):
        self.prepare()
        with patch.object(f, "cold_copy", side_effect=RuntimeError("private detail")):
            report = self.r.run()
        self.assertEqual(report["status"], "BLOCKED")
        self.assertNotIn("private detail", json.dumps(report))
        self.r.acceptance.assert_not_called()
        self.r.shutdown.assert_not_called()
        self.assertTrue((self.root / "followup_evidence.json").exists())

    def test_partial_start_failure_attempts_shutdown_and_preserves_evidence(self):
        self.prepare()

        def tool(name, args):
            if name == "pg_ctl":
                raise RuntimeError("start failed")
            return 0, f"Database system identifier: {f.SYSTEM}\nDatabase cluster state: shut down\n".encode()

        self.r.tool.side_effect = tool
        report = self.r.run()
        self.assertEqual(report["status"], "BLOCKED")
        self.r.shutdown.assert_called_once()
        self.r.acceptance.assert_not_called()

    def test_acceptance_exception_shutdown_exception_and_source_change_cannot_pass(self):
        self.prepare()

        def fail():
            self.private(self.source / "data/pg_wal/0001", b"concurrent-source-change")
            raise RuntimeError("do not expose credentials")

        self.r.acceptance.side_effect = fail
        self.r.shutdown.side_effect = RuntimeError("shutdown failed")
        report = self.r.run()
        self.assertEqual(report["status"], "BLOCKED")
        self.assertFalse(report["protected_unchanged"])
        self.assertEqual(len(report["cleanup_errors"]), 2)
        self.assertNotIn("credentials", json.dumps(report))
        self.assertTrue(self.root.is_dir())

    def test_signal_and_environment_are_restored_after_failure(self):
        self.prepare()
        old_env, old_path = dict(os.environ), list(sys.path)
        self.r.acceptance.side_effect = f.Blocked("interrupted fixture")
        self.r.run()
        self.assertEqual(dict(os.environ), old_env)
        self.assertEqual(sys.path, old_path)
        self.assertTrue(any(call.args[1] == signal.SIG_IGN for call in f.signal.signal.call_args_list))

    def test_report_write_failure_never_returns_success(self):
        self.prepare()
        real_write = f.c.write_json

        def write(path, value):
            if path.name == "followup_evidence.json":
                raise OSError("disk full")
            real_write(path, value)

        with patch.object(f.c, "write_json", side_effect=write):
            self.assertEqual(self.r.run()["status"], "BLOCKED")

    def test_main_pg_override_or_missing_owner_action_stops_before_source_read(self):
        args = ["--execute-isolated-followup", "--policy", str(self.owner_policy),
                "--policy-sha256", f.POLICY_SHA256, "--source-evidence-sha256", f.EVIDENCE_SHA256]
        with patch.object(f, "load_source") as load, patch.dict(os.environ, {"PGHOST": "production"}), \
                redirect_stdout(io.StringIO()):
            self.assertEqual(f.main(args), 1)
            load.assert_not_called()
        with patch.object(f, "load_source") as load, redirect_stdout(io.StringIO()), \
                redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            f.main(args[1:])
        load.assert_not_called()


if __name__ == "__main__":
    unittest.main()
