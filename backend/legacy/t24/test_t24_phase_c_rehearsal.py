"""Offline only: synthetic evidence, private temp fixtures, all subprocesses forbidden."""

import base64
from contextlib import contextmanager, redirect_stdout
import copy
import io
import json
import os
from pathlib import Path
import signal
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import t24_phase_c_rehearsal as c


def encoded(value):
    return (json.dumps(value, ensure_ascii=True, indent=2) + "\n").encode()


def policy():
    # Synthetic identities, never an owner-approved operational classification.
    names = ["demo-operador", " Técnico Á ", *[f"Técnico {i}" for i in range(8)],
             *[f"Histórico {i}" for i in range(9)]]
    return {"version": 1, "entries": [
        {"legacy_actor": actor, "status": "LINK" if i < 10 else "HISTORICAL_ONLY",
         "intended_role": "OA" if i == 0 else "TC" if i < 10 else None, "account_login": None}
        for i, actor in enumerate(names)]}


def retained():
    files = {n: b"retained bytes\n" for n in c.BASE_FILES}
    archive_hash = c.digest(files["p2.dump"])
    files["execution_evidence.json"] = encoded({
        "source_system_identifier": c.PRODUCTION_SYSTEM, "isolated_cluster_stopped": True,
        "archive_sha256": archive_hash, "isolated_cluster": {"system_identifier": c.SOURCE_SYSTEM}})
    files["source_baseline.json"] = files["restored_baseline.json"] = encoded({"test_snapshot": True})

    def hashes(names):
        return {n: c.digest(files[n]) for n in names}

    before = hashes(c.BASE_FILES[:5])
    files["readback_evidence.json"] = encoded({"status": "READBACK_COMPLETE", "cleanup_errors": [],
        "protected_unchanged": True, "protected_sha256_before": before, "protected_sha256_after": before,
        "identity": {"system_identifier": c.SOURCE_SYSTEM}})
    fields = []
    for i, (table, column) in enumerate(c.ACTOR_FIELDS):
        entries = [{"identifier": e["legacy_actor"], "identifier_utf8_hex": e["legacy_actor"].encode().hex(),
                    "is_null": False, "is_empty": False, "occurrences": 1}
                   for e in policy()["entries"]] if i == 0 else []
        fields.append({"schema": "public", "table": table, "column": column,
                       "total_rows": len(entries), "entries": entries})
    before = hashes(c.BASE_FILES[:7])
    files["actor_inventory.json"] = encoded({"status": "INVENTORY_COMPLETE", "cleanup_errors": [],
        "protected_unchanged": True, "protected_sha256_before": before, "protected_sha256_after": before,
        "identity": {"system_identifier": c.SOURCE_SYSTEM}, "source_archive_sha256": archive_hash,
        "fields": fields})
    before = hashes(c.BASE_FILES)
    for name in c.OLD_RESULTS:
        files[name] = encoded({"status": "BLOCKED", "checks": [],
                               "protected_sha256_before": dict(before), "protected_sha256_after": dict(before)})
        before[name] = c.digest(files[name])
    files[c.OLD_LOGS[1]] = b"previous attempt log\n"
    before[c.OLD_LOGS[1]] = c.digest(files[c.OLD_LOGS[1]])
    locale = {"provider": "c", "encoding": 6, "collate": "C", "ctype": "C", "locale": None,
              "version": None, "actual_version": None}
    files[c.CERTIFICATE] = encoded({"status": "CHECK_RECONCILIATION_PASS",
        "eligible_for_t24_snapshot_rehearsal": True, "production_certified": False, "rollback_proven": False,
        "protected_unchanged": True, "cleanup_errors": [], "protected_sha256_before": before,
        "protected_sha256_after": before,
        "checks": [{"constraint": n, "semantic_equal": True, "type": "c", "validated": True,
                    "enforced": True, "no_inherit": False, "collation": {"database": locale}}
                   for n in sorted(c.CHECK_NAMES)]})
    files[c.CERTIFICATE_LOG] = b"successful certification log\n"
    return files


class OfflineCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir="/tmp/opencode")
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.root = self.base / "rehearsal"
        self.files = retained()
        self.policy = policy()
        self.code = {"backend/sentinel.py": b"# offline code\n"}
        for p in (patch.object(c, "ROOT", self.root),
                  patch.object(c, "CODE_SHA256", c.code_digest(self.code)),
                  patch.object(c.subprocess, "run", side_effect=AssertionError("real subprocess forbidden"))):
            p.start()
            self.addCleanup(p.stop)

    def policy_file(self, document=None):
        path = self.base / "approved_policy.json"
        data = encoded(document if document is not None else self.policy)
        path.write_bytes(data)
        path.chmod(0o600)
        return path, c.digest(data)

    def runner(self):
        return c.Rehearsal(self.files, self.policy, self.code)


class EvidenceAndPolicy(OfflineCase):
    def test_exact_certificate_and_all_fourteen_available_artifacts_are_hashed(self):
        hashes = c.verify_retained(self.files)
        self.assertEqual(len(hashes), 14)
        self.assertEqual(hashes, {n: c.digest(v) for n, v in self.files.items()})
        self.assertEqual(c.locale_options(json.loads(self.files[c.CERTIFICATE]))[1]["provider"], "c")

    def test_archive_baseline_failed_reports_and_logs_cannot_change(self):
        for name in (*c.BASE_FILES, *c.OLD_RESULTS, c.OLD_LOGS[1]):
            files = dict(self.files)
            files[name] += b"changed"
            with self.subTest(name=name), self.assertRaises(c.Blocked):
                c.verify_retained(files)

    def test_failed_or_partial_certification_is_never_success(self):
        mutations = [("status", "BLOCKED"), ("cleanup_errors", ["stop failure"]),
                     ("eligible_for_t24_snapshot_rehearsal", False), ("production_certified", True),
                     ("rollback_proven", True), ("protected_unchanged", False),
                     ("checks", []), ("protected_sha256_after", {})]
        for key, value in mutations:
            files = dict(self.files)
            cert = json.loads(files[c.CERTIFICATE])
            cert[key] = value
            files[c.CERTIFICATE] = encoded(cert)
            with self.subTest(key=key), self.assertRaises(c.Blocked):
                c.verify_retained(files)

    def test_unexpected_missing_and_duplicate_check_names_fail_closed(self):
        for mutation in (lambda f: f.update({"unexpected.json": b"unknown"}),
                         lambda f: f.pop(c.OLD_RESULTS[0]),
                         lambda f: f.update({c.CERTIFICATE: encoded({**json.loads(f[c.CERTIFICATE]),
                             "checks": [json.loads(f[c.CERTIFICATE])["checks"][0]] * 10})})):
            files = dict(self.files)
            mutation(files)
            with self.assertRaises((c.Blocked, KeyError)):
                c.verify_retained(files)

    def test_policy_matches_exact_utf8_bytes_and_deferred_counts(self):
        path, sha = self.policy_file()
        fields = json.loads(self.files["actor_inventory.json"])["fields"]
        result = c.policy_input(path, sha, fields)
        self.assertEqual(result, self.policy)
        self.assertEqual(result["entries"][1]["legacy_actor"], " Técnico Á ")
        for changed in ("Técnico Á", " técnico á ", " Te\u0301cnico A\u0301 "):
            document = copy.deepcopy(self.policy)
            document["entries"][1]["legacy_actor"] = changed
            path, sha = self.policy_file(document)
            with self.subTest(changed=changed), self.assertRaises(c.Blocked):
                c.policy_input(path, sha, fields)

    def test_policy_cannot_create_logins_infer_roles_or_omit_identifiers(self):
        for mutation in (lambda d: d["entries"][0].update(account_login="created-account"),
                         lambda d: d["entries"][1].update(intended_role="OA"),
                         lambda d: d["entries"][-1].update(intended_role="TC"),
                         lambda d: d["entries"].pop(),
                         lambda d: d["entries"].append(dict(d["entries"][0]))):
            document = copy.deepcopy(self.policy)
            mutation(document)
            path, sha = self.policy_file(document)
            with self.assertRaises(c.Blocked):
                c.policy_input(path, sha)

    def test_policy_hash_permissions_and_symlinks_are_checked(self):
        path, sha = self.policy_file()
        with self.assertRaises(c.Blocked):
            c.policy_input(path, "0" * 64)
        path.chmod(0o644)
        with self.assertRaises(c.Blocked):
            c.policy_input(path, sha)
        link = self.base / "policy_link.json"
        link.symlink_to(path)
        with self.assertRaises(OSError):
            c.policy_input(link, sha)

    def test_inventory_hex_count_null_and_duplicate_fields_are_validated(self):
        original = json.loads(self.files["actor_inventory.json"])["fields"]
        for mutation in (lambda f: f[0]["entries"][0].update(identifier_utf8_hex="616263"),
                         lambda f: f[0]["entries"][0].update(is_null=True),
                         lambda f: f[0].update(total_rows=999),
                         lambda f: f.__setitem__(1, copy.deepcopy(f[0]))):
            fields = copy.deepcopy(original)
            mutation(fields)
            with self.assertRaises(c.Blocked):
                c.inventory_from_fields(fields)

    def test_locale_mismatch_has_no_fallback(self):
        cert = json.loads(self.files[c.CERTIFICATE])
        cert["checks"][0]["collation"]["database"]["encoding"] = 8
        with self.assertRaises(c.Blocked):
            c.locale_options(cert)


class RetainedReader(OfflineCase):
    def setUp(self):
        super().setUp()
        self.source = self.base / "retained_v2"
        self.source.mkdir(mode=0o700)
        for name in ("data", "socket"):
            (self.source / name).mkdir(mode=0o700)
        for name, data in self.files.items():
            path = self.source / name
            path.write_bytes(data)
            path.chmod(0o600)
        for p in (patch.object(c, "SOURCE", self.source),
                  patch.object(c.pwd, "getpwnam", return_value=SimpleNamespace(pw_uid=os.geteuid()))):
            p.start()
            self.addCleanup(p.stop)

    def test_export_is_file_only_and_byte_identical(self):
        result = c.export_source()
        self.assertEqual({n: base64.b64decode(data) for n, data in result["files"].items()}, self.files)
        self.assertEqual(result["hashes"], c.export_source(hashes_only=True)["hashes"])
        self.assertEqual({n: (self.source / n).read_bytes() for n in self.files}, self.files)
        c.subprocess.run.assert_not_called()

    def test_running_v2_extra_entries_modes_and_symlinks_block_export(self):
        pid = self.source / "data/postmaster.pid"
        pid.write_text("123")
        with self.assertRaises(c.Blocked):
            c.export_source()
        pid.unlink()
        extra = self.source / "unknown"
        extra.write_bytes(b"unknown")
        with self.assertRaises(c.Blocked):
            c.export_source()
        extra.unlink()
        path = self.source / c.CERTIFICATE
        path.chmod(0o644)
        with self.assertRaises(c.Blocked):
            c.export_source()
        path.unlink()
        path.symlink_to(self.source / "execution_evidence.json")
        with self.assertRaises(OSError):
            c.export_source()
        c.subprocess.run.assert_not_called()


def before_baseline():
    empty = c.digest(b"")
    return {"format": 1, "database": c.TENANT, "revision": "0030",
        "tables": ["equipos_integrantes"],
        "columns": {"equipos_integrantes": [{"name": "usuario", "type": "text", "not_null": False,
                                            "generated": "", "identity": "", "default_sha256": empty}]},
        "constraints": [], "indexes": [], "triggers": [], "views": [], "functions": {},
        "sequences": {"original": "19"}, "rows": {"equipos_integrantes": {"count": 19, "sha256": "a" * 64}},
        "ledger": {"auditoria_eventos": {"count": 100, "ordered_sha256": "b" * 64}},
        "stock": {"inventario_fibra": {"count": 2, "sum": "12.500", "min": "2.500", "non_negative": True}},
        "movements": {"TEAMS/CONFIRMADO": 5}, "additive_data": {"equipos_integrantes.account_id_non_null": 0}}


def after_baseline(before):
    after = copy.deepcopy(before)
    after["revision"] = "0031"
    after["columns"]["equipos_integrantes"].append({"name": "account_id", "type": "uuid", "not_null": False,
        "generated": "", "identity": "", "default_sha256": c.digest(b"")})
    after["indexes"].append({"table": "equipos_integrantes", "name": "ix_equipos_integrantes_account_id",
        "definition": "CREATE INDEX ix_equipos_integrantes_account_id ON public.equipos_integrantes USING btree (account_id)"})
    return after


class RehearsalFlow(OfflineCase):
    def setUp(self):
        super().setUp()
        self.r = self.runner()
        baseline = c.load_module("t24_offline_baseline", c.REPO / "backend/scripts/baseline_p2.py")
        self.r.baseline = baseline
        self.events = []
        self.before = before_baseline()
        self.after = after_baseline(self.before)
        self.rollback = copy.deepcopy(self.before)
        self.rollback["database"] = c.ROLLBACK
        self.r.stage_code = Mock()
        self.r.create_databases = Mock()
        self.r.verify_restored_snapshot = Mock()
        self.r.adopt_tenant = Mock(side_effect=lambda: self.events.append("adoption"))
        self.r.capture = Mock(side_effect=[self.before, self.after, self.rollback])
        self.r.shutdown = Mock()
        self.r.control_identity = Mock(return_value=("9999999999999999999", b"Database cluster state: shut down\n"))
        self.r.tool = Mock(side_effect=self.tool)
        self.r.connect = self.connect
        for p in (patch.object(c, "privileged_export", return_value={"hashes": self.r.hashes}),
                  patch.object(c.signal, "signal", return_value=signal.SIG_DFL)):
            p.start()
            self.addCleanup(p.stop)

    @contextmanager
    def connect(self, database):
        self.assertIn(database, {c.TENANT, c.ROLLBACK})

        def execute(sql):
            if "count(*)" in sql:
                return SimpleNamespace(fetchone=lambda: (0,))
            if "version_num" in sql:
                return SimpleNamespace(fetchone=lambda: ("0030",))
            raise AssertionError("unexpected SQL")

        yield SimpleNamespace(execute=execute)

    def tool(self, name, args, **kw):
        if args == ["--version"]:
            return 0, (name + " (PostgreSQL) 18.6\n").encode()
        if name == "initdb":
            (self.root / "data").mkdir(mode=0o700)
        if name == "pg_restore":
            self.events.append(("restore", args[args.index("-d") + 1]))
        return 0, b""

    def test_real_restore_command_sequence_and_data_comparisons(self):
        result = self.r.run()
        self.assertEqual(result["status"], "PHASE_C_REHEARSAL_PASS")
        self.assertEqual(self.events, [("restore", c.TENANT), "adoption", ("restore", c.ROLLBACK)])
        self.assertTrue(result["rollback_proven"])
        self.assertTrue(result["protected_unchanged"])
        self.assertFalse(result["production_certified"])
        self.assertEqual(result["protected_sha256_before"], result["protected_sha256_after"])
        self.r.shutdown.assert_called_once()
        calls = [call.args[1] for call in self.r.tool.call_args_list
                 if call.args[0] == "pg_restore" and call.args[1] != ["--version"]]
        self.assertEqual(len(calls), 2)
        for args in calls:
            self.assertEqual(args[args.index("-h") + 1], str(self.root / "socket"))
            self.assertEqual(args[args.index("-p") + 1], "65425")
            self.assertIn("--single-transaction", args)
            self.assertIn("--no-owner", args)
            self.assertIn("--no-privileges", args)
            self.assertNotIn("--create", args)
            self.assertNotIn("--clean", args)
            self.assertNotIn("--disable-triggers", args)
        for name in ("phase_c_evidence.json", "actor_policy.json", "baseline_before.json",
                     "baseline_after.json", "baseline_rollback.json", "rollback_comparison.json"):
            self.assertEqual((self.root / name).stat().st_mode & 0o777, 0o600)
        self.assertEqual({n: (self.root / "retained" / n).read_bytes() for n in self.files}, self.files)
        c.subprocess.run.assert_not_called()

    def test_all_endpoint_overrides_and_production_names_are_rejected(self):
        for db in ("p2", "p2_test", "dms_control", "unknown", "p2;DROP"):
            with self.subTest(db=db), self.assertRaises(c.Blocked):
                self.r.url(db)
        with self.assertRaises(c.Blocked):
            self.r.url(c.TENANT, "postgres")

    def test_restore_target_or_archive_change_blocks_before_restore(self):
        with self.assertRaises(c.Blocked):
            self.r.restore("p2")
        self.root.mkdir()
        (self.root / "retained").mkdir()
        (self.root / "retained/p2.dump").write_bytes(b"changed archive")
        with self.assertRaises(c.Blocked):
            self.r.restore(c.TENANT)
        self.r.tool.assert_not_called()

    def test_existing_workspace_is_not_reused_or_written(self):
        self.root.mkdir()
        marker = self.root / "existing"
        marker.write_bytes(b"preserve")
        with self.assertRaises(c.Blocked):
            self.r.run()
        self.assertEqual(list(self.root.iterdir()), [marker])
        self.assertEqual(marker.read_bytes(), b"preserve")
        self.r.tool.assert_not_called()

    def test_workspace_creation_race_never_writes_existing_destination(self):
        real_mkdir = Path.mkdir

        def race(path, *args, **kw):
            if path == self.root:
                real_mkdir(path)
                (path / "marker").write_bytes(b"existing")
                raise FileExistsError()
            return real_mkdir(path, *args, **kw)

        with patch.object(Path, "mkdir", race):
            result = self.r.run()
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(list(self.root.iterdir()), [self.root / "marker"])
        self.r.tool.assert_not_called()

    def test_restore_failure_still_stops_and_preserves_failed_workspace(self):
        original = self.tool

        def fail(name, args, **kw):
            if name == "pg_restore" and args != ["--version"]:
                raise c.Blocked("injected restore failure")
            return original(name, args, **kw)

        self.r.tool.side_effect = fail
        result = self.r.run()
        self.assertEqual(result["status"], "BLOCKED")
        self.assertFalse(result["rollback_proven"])
        self.r.shutdown.assert_called_once()
        self.r.adopt_tenant.assert_not_called()
        self.assertTrue((self.root / "phase_c_evidence.json").exists())
        self.assertEqual((self.root / "retained/p2.dump").read_bytes(), self.files["p2.dump"])

    def test_partial_startup_failure_also_attempts_shutdown(self):
        original = self.tool

        def fail(name, args, **kw):
            if name == "pg_ctl" and "start" in args:
                raise c.Blocked("start acknowledgement lost")
            return original(name, args, **kw)

        self.r.tool.side_effect = fail
        self.assertEqual(self.r.run()["status"], "BLOCKED")
        self.r.shutdown.assert_called_once()

    def test_restored_snapshot_difference_blocks_before_adoption(self):
        self.r.verify_restored_snapshot.side_effect = c.Blocked("snapshot changed")
        result = self.r.run()
        self.assertEqual(result["status"], "BLOCKED")
        self.assertFalse(result["rollback_proven"])
        self.r.adopt_tenant.assert_not_called()
        self.r.shutdown.assert_called_once()
        self.assertEqual(self.events, [("restore", c.TENANT)])

    def test_shutdown_error_does_not_skip_protected_hash_verification(self):
        self.r.shutdown.side_effect = RuntimeError("private detail")
        result = self.r.run()
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(result["protected_unchanged"])
        self.assertIn("isolated shutdown unconfirmed", result["cleanup_errors"])
        c.privileged_export.assert_called_once_with(hashes_only=True)
        self.assertNotIn("private detail", json.dumps(result))

    def test_changed_retained_hash_and_rollback_data_prevent_success(self):
        c.privileged_export.return_value = {"hashes": {**self.r.hashes, "p2.dump": "0" * 64}}
        self.rollback["ledger"]["auditoria_eventos"]["ordered_sha256"] = "c" * 64
        result = self.r.run()
        self.assertEqual(result["status"], "BLOCKED")
        self.assertFalse(result["rollback_proven"])
        self.assertFalse(result["protected_unchanged"])
        self.r.shutdown.assert_called_once()

    def test_operational_records_and_deferred_links_cannot_be_silently_changed(self):
        mutations = [lambda b: b["rows"]["equipos_integrantes"].update(count=20),
                     lambda b: b["ledger"]["auditoria_eventos"].update(ordered_sha256="changed"),
                     lambda b: b["stock"]["inventario_fibra"].update(sum="13.500"),
                     lambda b: b["movements"].update({"TEAMS/CONFIRMADO": 6}),
                     lambda b: b["additive_data"].update({"equipos_integrantes.account_id_non_null": 1})]
        for mutate in mutations:
            after = copy.deepcopy(self.after)
            mutate(after)
            with self.assertRaises(c.Blocked):
                self.r.compare_preserved(self.before, after, strict=False)

    def test_no_new_check_equivalence_waiver_is_allowed_within_the_rehearsal(self):
        before = copy.deepcopy(self.before)
        before["constraints"] = [{"table": "secciones", "name": "ck_secciones_tipo", "type": "c",
            "validated": True, "enforced": True, "no_inherit": False, "pretty": "audit only",
            "definition": "CHECK (((tipo)::text = ANY ((ARRAY['GENERAL'::character varying, 'FO'::character varying])::text[])))"}]
        after = after_baseline(before)
        after["constraints"][0]["definition"] = (
            "CHECK (tipo::text = ANY (ARRAY['FO'::character varying, 'GENERAL'::character varying]::text[]))")
        self.assertTrue(self.r.baseline.compare(before, after)["passed"])
        with self.assertRaisesRegex(c.Blocked, "unexpected CHECK representation"):
            self.r.compare_preserved(before, after, strict=False)


class EntrypointAndIdentity(OfflineCase):
    def test_missing_policy_and_pg_overrides_stop_before_export_or_workspace(self):
        path, sha = self.policy_file()
        with patch.object(c, "privileged_export") as export, \
                patch.dict(os.environ, {"PGHOST": "production"}), redirect_stdout(io.StringIO()):
            self.assertEqual(c.main(["--policy", str(path), "--policy-sha256", sha]), 1)
        export.assert_not_called()
        self.assertFalse(self.root.exists())
        with patch.object(c, "privileged_export") as export, redirect_stdout(io.StringIO()):
            self.assertEqual(c.main(["--policy", str(self.base / "missing"), "--policy-sha256", sha]), 1)
        export.assert_not_called()

    def test_cluster_control_identity_rejects_production_v2_and_changed_new_identity(self):
        r = self.runner()
        self.root.mkdir()
        (self.root / "data").mkdir()
        r.tool = Mock()
        for value in (c.PRODUCTION_SYSTEM, c.SOURCE_SYSTEM):
            r.tool.return_value = (0, f"Database system identifier: {value}\n".encode())
            with self.assertRaises(c.Blocked):
                r.control_identity()
        r.system = "99999"
        r.tool.return_value = (0, b"Database system identifier: 88888\n")
        with self.assertRaises(c.Blocked):
            r.control_identity()

    def test_code_manifest_change_blocks_before_workspace_creation(self):
        r = self.runner()
        r.code["backend/sentinel.py"] += b"changed"
        with self.assertRaises(c.Blocked):
            r.run()
        self.assertFalse(self.root.exists())

    def test_private_output_is_exclusive(self):
        path = self.base / "evidence.json"
        c.write_json(path, {"status": "first"})
        original = path.read_bytes()
        with self.assertRaises(FileExistsError):
            c.write_json(path, {"status": "second"})
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)


class ReuseAndIsolation(OfflineCase):
    def test_existing_identity_guard_runs_before_connection_is_exposed(self):
        r = self.runner()
        r.system = "99999"
        target = SimpleNamespace(system_identifier=r.system)
        r.targets[c.TENANT] = target
        connection = object()

        @contextmanager
        def driver(*args, **kw):
            yield connection

        r.adopt = SimpleNamespace(_checked_url=Mock(), _pin_connection=Mock(side_effect=c.Blocked("wrong OID")),
                                 psycopg=SimpleNamespace(connect=Mock(side_effect=driver)))
        body = Mock()
        with self.assertRaises(c.Blocked):
            with r.connect(c.TENANT):
                body()
        body.assert_not_called()
        r.adopt._pin_connection.assert_called_once_with(connection, target)
        r.adopt._checked_url.assert_called_once_with(r.url(c.TENANT), target)

    def test_existing_adopter_receives_only_explicit_account_deferred_parameters(self):
        r = self.runner()
        totals = {"policy_entries": 19, "deferred_no_login": 10, "historical_only": 9,
                  "linked": 0, "deferred_account_not_found": 0, "not_observed": 0}
        result = SimpleNamespace(state="PROVISIONING", revision="0031", first_oa="deferred",
                                 actors={"totals": totals, "membership_rows_linked": 0})

        @contextmanager
        def connection(database):
            def execute(query):
                row = (0,) if "count(*)" in query else (
                    "PROVISIONING", c.TENANT, str(self.root / "socket"), c.PORT, c.TENANT_RT)
                return SimpleNamespace(fetchone=lambda: row)
            yield SimpleNamespace(execute=execute)

        r.connect = connection
        r.entries = ("approved deferred entries",)
        r.targets = {c.TENANT: object(), c.CONTROL: object()}
        r.adopt = SimpleNamespace(
            AdoptionRequest=lambda **kw: SimpleNamespace(first_oa_login=None, first_oa_name=None, **kw),
            RehearsalTargets=lambda t, ctl: (t, ctl), adopt_tenant=Mock(return_value=result))
        r.cli = SimpleNamespace(init_control=Mock())
        r.verify_actors, r.verify_isolation = Mock(), Mock()
        r.adopt_tenant()
        request = r.adopt.adopt_tenant.call_args.args[0]
        self.assertEqual((request.slug, request.database, request.owner_role, request.runtime_role),
                         ("dms_telecom", c.TENANT, c.OWNER, c.TENANT_RT))
        self.assertIsNone(request.first_oa_login)
        self.assertIsNone(request.first_oa_name)
        self.assertEqual(r.adopt.adopt_tenant.call_args.kwargs["admin_url"], r.url(c.TENANT))
        self.assertEqual(r.adopt.adopt_tenant.call_args.kwargs["control_url"], r.url(c.CONTROL))
        r.cli.init_control.assert_called_once_with(admin_url=r.url(c.CONTROL), control_url=r.url(c.CONTROL),
                                                  control_runtime_role=c.CONTROL_RT)
        result.state = "ACTIVE"
        with self.assertRaises(c.Blocked):
            r.adopt_tenant()

    def test_runtime_isolation_requires_explicit_server_denial_not_network_failure(self):
        r = self.runner()
        r.targets = {c.TENANT: SimpleNamespace(database_oid=101), c.CONTROL: SimpleNamespace(database_oid=102)}
        tables = {"organizations", "accounts", "account_permissions", "sessions", "security_audit",
                  "legacy_actor_map", "provisioning_requests", "migration_manifest", "alembic_version"}

        @contextmanager
        def admin(database):
            def execute(query, params=None):
                if "has_database_privilege" in query:
                    value = (params[0], params[1]) in {(c.TENANT_RT, c.TENANT), (c.CONTROL_RT, c.CONTROL)}
                    return SimpleNamespace(fetchone=lambda: (value,))
                if "has_table_privilege" in query:
                    return SimpleNamespace(fetchone=lambda: (False,))
                if "pg_tables" in query:
                    names = tables if database == c.CONTROL else {"auditoria_eventos", "equipos_integrantes"}
                    return SimpleNamespace(fetchall=lambda: [(n,) for n in names])
                raise AssertionError("unexpected SQL")
            yield SimpleNamespace(execute=execute)

        class OperationalError(Exception):
            sqlstate = None

        class InsufficientPrivilege(Exception):
            sqlstate = "42501"

        message = ["denied"]

        @contextmanager
        def driver(url, **kw):
            role = url.split("://")[1].split("@")[0]
            from urllib.parse import urlsplit
            database = urlsplit(url).path.lstrip("/")
            if (database, role) not in {(c.TENANT, c.TENANT_RT), (c.CONTROL, c.CONTROL_RT)}:
                text = (f'permission denied for database "{database}"; User does not have CONNECT privilege.'
                        if message[0] == "denied" else "connection refused")
                raise OperationalError(text)
            row = (database, role, role, r.targets[database].database_oid)
            yield SimpleNamespace(execute=lambda query: SimpleNamespace(fetchone=lambda: row))

        # connect() raises during connection establishment, before a context manager enters.
        def connect(url, **kw):
            from urllib.parse import urlsplit
            parsed = urlsplit(url)
            database, role = parsed.path.lstrip("/"), parsed.username
            if (database, role) not in {(c.TENANT, c.TENANT_RT), (c.CONTROL, c.CONTROL_RT)}:
                text = (f'permission denied for database "{database}"; User does not have CONNECT privilege.'
                        if message[0] == "denied" else "connection refused")
                raise OperationalError(text)
            return driver(url, **kw)

        r.connect = admin
        r.baseline = SimpleNamespace(LEDGER_TABLES=("auditoria_eventos", "actas_reportes", "actividades_reportes"))
        r.adopt = SimpleNamespace(psycopg=SimpleNamespace(connect=connect, OperationalError=OperationalError,
            errors=SimpleNamespace(InsufficientPrivilege=InsufficientPrivilege)))
        r.verify_isolation()
        message[0] = "network_failure"
        with self.assertRaisesRegex(c.Blocked, "denial is unconfirmed"):
            r.verify_isolation()


if __name__ == "__main__":
    unittest.main()
