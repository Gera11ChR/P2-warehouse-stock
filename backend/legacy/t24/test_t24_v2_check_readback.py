"""Offline fault-injection tests. No sudo, no PostgreSQL, no real subprocess."""

import contextlib
import copy
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import tempfile
import types
import unittest
from unittest.mock import patch


HERE = Path(__file__).parent
SPEC = importlib.util.spec_from_file_location("readback", HERE / "t24_v2_check_readback.py")
m = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(m)

SOURCE_ID = "7675862123398147199"
RESTORED_ID = "7700000000000000001"
FORBIDDEN_SQL = re.compile(r"\b(CREATE|DROP|ALTER|INSERT|UPDATE|DELETE|TRUNCATE|GRANT|REVOKE|COPY|LOGIN)\b")


def archive_definition(labels):
    items = ", ".join(f"'{label}'::character varying" for label in labels.split(","))
    return f"CHECK (((tipo)::text = ANY ((ARRAY[{items}])::text[])))"


def pretty_definition(labels):
    items = ", ".join(f"'{label}'::character varying" for label in labels.split(","))
    return f"CHECK (tipo::text = ANY (ARRAY[{items}]::text[]))"


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class Fake:
    """Simulates the PostgreSQL client tools against a temp workspace."""

    def __init__(self, root, checks):
        self.root, self.checks = root, checks
        self.calls, self.commands = [], []
        self.identity_overrides = {}
        self.start_fails = self.stop_fails = False
        self.psql_hook = None
        self.controldata_state = "shut down"
        self.controldata_id = RESTORED_ID
        self.ddl = None
        self.leave_pid_on_stop = False

    def identity(self):
        value = {"database": m.COPY_DB, "session_user": m.RESTORE_ROLE,
                 "current_user": m.RESTORE_ROLE, "system_identifier": RESTORED_ID,
                 "data_directory": str(self.root / "data"), "listener": "",
                 "socket": str(self.root / "socket"), "port": m.PORT,
                 "socket_permissions": "0700", "logging_collector": "off",
                 "in_recovery": False, "transaction_read_only": "on"}
        value.update(self.identity_overrides)
        return value

    def pid(self):
        return self.root / "data" / "postmaster.pid"

    def __call__(self, command, **kwargs):
        tool = Path(command[0]).name
        args = command[1:]
        self.commands.append((tool, args, kwargs))
        if tool == "pg_restore":
            self.calls.append("pg_restore")
            return self.result(0, self.ddl)
        if tool == "pg_controldata":
            self.calls.append("pg_controldata")
            return self.result(0, f"Database system identifier:           {self.controldata_id}\n"
                                  f"Database cluster state:               {self.controldata_state}\n")
        if tool == "pg_ctl":
            return self.pg_ctl(args)
        if tool == "psql":
            sql = kwargs["input"].decode()
            kind = "checks" if "'checks'" in sql else "identity"
            self.calls.append("psql:" + kind)
            if self.psql_hook:
                self.psql_hook(kind)
            if kind == "identity":
                return self.result(0, json.dumps(self.identity()))
            return self.result(0, json.dumps({"identity": self.identity(), "checks": self.checks}))
        raise AssertionError("unexpected tool " + tool)

    def pg_ctl(self, args):
        if "start" in args:
            self.calls.append("pg_ctl:start")
            if self.start_fails:
                self.pid().write_text("1\n")
                return self.result(1, "")
            self.pid().write_text("1\n")
            (self.root / "socket" / f".s.PGSQL.{m.PORT}").write_text("")
            return self.result(0, "")
        if "stop" in args:
            self.calls.append("pg_ctl:stop")
            if self.stop_fails:
                return self.result(1, "")
            if not self.leave_pid_on_stop:
                self.pid().unlink(missing_ok=True)
            for item in (self.root / "socket").iterdir():
                if not self.leave_pid_on_stop:
                    item.unlink()
            return self.result(0, "")
        self.calls.append("pg_ctl:status")
        return self.result(0 if self.pid().exists() else 3, "")

    @staticmethod
    def result(code, text):
        return types.SimpleNamespace(returncode=code, stdout=(text or "").encode())


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.root = base / "v2"
        self.proc = base / "proc"
        self.proc.mkdir()
        self.root.mkdir(mode=0o700)
        (self.root / "data").mkdir(mode=0o700)
        (self.root / "socket").mkdir(mode=0o700)
        (self.root / "data" / "PG_VERSION").write_text("18\n")
        self.archived = {n: archive_definition(l) for n, (t, l) in m.TARGETS.items()}
        self.pretty = {n: pretty_definition(l) for n, (t, l) in m.TARGETS.items()}
        restored = [{"kind": "constraint", "name": f"public.{t}.{n}", "hash": sha(self.pretty[n])}
                    for n, (t, l) in m.TARGETS.items()]
        source = [{"kind": "constraint", "name": f"public.{t}.{n}", "hash": sha("source:" + n)}
                  for n, (t, l) in m.TARGETS.items()]
        dump = b"synthetic dump bytes"
        self.evidence = {
            "status": "BLOCKED", "failure": m.MISMATCH, "backup_role_oid": 6686892,
            "source_system_identifier": SOURCE_ID, "workspace": str(self.root),
            "copy_database": m.COPY_DB, "restore_role": m.RESTORE_ROLE,
            "archive_sha256": hashlib.sha256(dump).hexdigest(),
            "isolated_cluster_stopped": True,
            "source_final": {"role_nologin": True, "identity_ok": True, "backup_sessions": 0},
        }
        self.write("p2.dump", dump)
        self.write("postgres.log", b"log\n")
        self.write("source_baseline.json", json.dumps({"structure": source}).encode())
        self.write("restored_baseline.json", json.dumps({"structure": restored}).encode())
        self.write_evidence()
        checks = [{"table": t, "name": n, "validated": True, "enforced": True, "no_inherit": False,
                   "plain": self.archived[n], "pretty": self.pretty[n]}
                  for n, (t, l) in m.TARGETS.items()]
        self.fake = Fake(self.root, checks)
        self.fake.ddl = "".join(f"    CONSTRAINT {n} {self.archived[n]},\n" for n in m.TARGETS)
        self.sig = []
        patches = [patch.object(m, "ROOT", self.root), patch.object(m, "PROC", self.proc),
                   patch.object(m, "require_operator", lambda: None),
                   patch.object(m.subprocess, "run", self.fake),
                   patch.object(m.time, "sleep", lambda s: None),
                   patch.object(m.signal, "signal", lambda n, h: self.sig.append((n, h)))]
        for item in patches:
            item.start()
            self.addCleanup(item.stop)

    def write(self, name, data, mode=0o600):
        path = self.root / name
        path.write_bytes(data)
        path.chmod(mode)

    def write_evidence(self):
        self.write("execution_evidence.json", json.dumps(self.evidence).encode())

    def go(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = m.main()
        return code, out.getvalue()

    def hashes(self):
        return {n: hashlib.sha256((self.root / n).read_bytes()).hexdigest() for n in m.PROTECTED}

    def readback_evidence(self):
        return json.loads((self.root / m.READBACK_EVIDENCE).read_text())

    def assertNoStart(self, out, code=1):
        self.assertEqual(code, 1)
        self.assertNotIn("pg_ctl:start", self.fake.calls)
        self.assertNotIn("psql:identity", self.fake.calls)
        self.assertFalse((self.root / m.READBACK_LOG).exists())
        self.assertFalse((self.root / m.READBACK_EVIDENCE).exists())
        self.assertIn("BLOCKED", out)


class StaticTests(unittest.TestCase):
    source = (HERE / "t24_v2_check_readback.py").read_text()

    def test_sql_is_read_only_catalog_only_and_bounded(self):
        for sql in (m.identity_sql(), m.checks_sql()):
            self.assertTrue(sql.startswith("BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;"))
            self.assertTrue(sql.rstrip().endswith("ROLLBACK;"))
            self.assertIn("SET LOCAL search_path=pg_catalog;", sql)
            self.assertIsNone(FORBIDDEN_SQL.search(sql))
        tables = set(re.findall(r"\b(?:FROM|JOIN)\s+(\w+)", m.checks_sql()))
        self.assertEqual(tables, {"pg_constraint", "pg_class", "pg_namespace", "pg_control_system"})
        self.assertIn("pg_get_constraintdef(c.oid,false)", m.checks_sql())
        self.assertIn("pg_get_constraintdef(c.oid,true)", m.checks_sql())

    def test_source_never_targeted_and_no_role_or_ddl_operations(self):
        self.assertNotIn("5432", self.source)
        self.assertNotIn('"-d", "p2"', self.source)
        self.assertNotIn("p2_backup_ro", self.source)
        self.assertIsNone(re.search(r"ALTER\s+ROLE|\bLOGIN\b|pg_dump|initdb|CREATE DATABASE", self.source))
        self.assertIn('"-U", RESTORE_ROLE, "-d", COPY_DB', self.source)

    def test_exactly_ten_targets_with_approved_domains(self):
        self.assertEqual(len(m.TARGETS), 10)
        self.assertEqual(m.TARGETS["ck_secciones_tipo"][1], "GENERAL,FO")

    def test_existing_discovery_files_are_unchanged(self):
        self.assertEqual(hashlib.sha256((HERE / "t24_manual_actor_discovery.py").read_bytes()).hexdigest(),
                         "4a40c32f486553a763d816785d0295c66fc6c4c9077ec1ec016672ebc433104b")
        self.assertEqual(hashlib.sha256((HERE / "t24_manual_actor_discovery.txt").read_bytes()).hexdigest(),
                         "1dcf22bd41c5b349addddbc75f73937fb1454cbb73e76402a231f047550b9b27")

    def test_real_operator_check_rejects_non_postgres(self):
        with patch.object(m.os, "geteuid", return_value=os.geteuid()):
            if m.pwd.getpwuid(os.geteuid()).pw_name != "postgres":
                with self.assertRaises(m.Blocked):
                    m.require_operator()


class LauncherTests(unittest.TestCase):
    launcher = HERE / "t24_v2_check_readback.sh"

    def test_launcher_is_private_syntactically_valid_and_hash_pinned(self):
        text = self.launcher.read_text()
        self.assertEqual(stat.S_IMODE(self.launcher.stat().st_mode), 0o700)
        subprocess.run(["bash", "-n", str(self.launcher)], check=True)
        pinned = re.search(r'expected = "([0-9a-f]{64})"', text)[1]
        self.assertEqual(pinned, hashlib.sha256((HERE / "t24_v2_check_readback.py").read_bytes()).hexdigest())
        self.assertIn("sudo -u postgres /usr/bin/env -i", text)
        self.assertIn("PATH=/usr/lib/postgresql/18/bin:/usr/bin:/bin", text)
        self.assertIn("/usr/bin/python3 -B -", text)
        self.assertIn("set -euo pipefail", text)
        self.assertNotIn("psql", text)
        self.assertNotIn("pg_ctl", text)

    def test_launcher_executes_the_hashed_copy_not_the_original(self):
        text = self.launcher.read_text()
        self.assertIn("mktemp", text)
        self.assertIn("trap 'rm -f -- \"$copy\"' EXIT", text)
        self.assertIn('cp -- "$script" "$copy"', text)
        self.assertIn('/usr/bin/python3 -B - "$copy" <<\'PY\'', text)
        self.assertIn('/usr/bin/python3 -B - < "$copy"', text)
        self.assertEqual(text.count('"$script"'), 1)  # only copied, never hashed/run directly


class PreconditionTests(Base):
    def test_success_path_order_and_zero_exit(self):
        before = self.hashes()
        code, out = self.go()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.fake.calls, [
            "pg_controldata", "pg_restore", "pg_ctl:start", "psql:identity", "psql:checks",
            "pg_ctl:status", "pg_ctl:stop", "pg_ctl:status"])
        self.assertEqual(self.hashes(), before)
        self.assertIn("ALL_RESTORED_TEXT_IDENTICAL_TO_ARCHIVE", out)
        self.assertEqual(os.listdir(self.root / "socket"), [])
        self.assertFalse((self.root / "data" / "postmaster.pid").exists())
        path = self.root / m.READBACK_EVIDENCE
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        data = self.readback_evidence()
        self.assertEqual(data["status"], "READBACK_COMPLETE")
        self.assertTrue(data["protected_unchanged"])
        self.assertEqual(data["protected_sha256_before"], before)
        self.assertEqual(len(data["constraints"]), 10)
        self.assertTrue((self.root / m.READBACK_LOG).exists())

    def test_start_command_is_socket_only_with_separate_log(self):
        self.go()
        start = next(a for t, a, k in self.fake.commands if t == "pg_ctl" and "start" in a)
        joined = " ".join(start)
        self.assertIn("-l " + str(self.root / m.READBACK_LOG), joined)
        self.assertIn("-w start", joined)
        self.assertIn(f"-k {self.root / 'socket'} -p 65424 -c listen_addresses='' "
                      "-c unix_socket_permissions=0700", joined)
        self.assertNotIn(str(self.root / "postgres.log"), joined)

    def test_psql_targets_only_isolated_socket_db_and_role(self):
        self.go()
        for tool, args, kwargs in self.fake.commands:
            if tool == "psql":
                self.assertEqual(args[args.index("-h") + 1], str(self.root / "socket"))
                self.assertEqual(args[args.index("-p") + 1], "65424")
                self.assertEqual(args[args.index("-U") + 1], "t24_restore")
                self.assertEqual(args[args.index("-d") + 1], "p2_actor_discovery")
                self.assertEqual(kwargs["env"]["PGOPTIONS"], "-c default_transaction_read_only=on")

    def test_output_never_contains_tool_stderr_or_credentials(self):
        code, out = self.go()
        for _, _, kwargs in self.fake.commands:
            self.assertIs(kwargs["stderr"], subprocess.DEVNULL)
        self.assertNotIn("password", out.lower())

    def test_wrong_workspace_owner_or_mode(self):
        self.root.chmod(0o755)
        code, out = self.go()
        self.assertNoStart(out)
        self.root.chmod(0o700)

    def test_data_dir_wrong_mode(self):
        (self.root / "data").chmod(0o750)
        code, out = self.go()
        self.assertNoStart(out)
        (self.root / "data").chmod(0o700)

    def test_socket_dir_symlink(self):
        (self.root / "socket").rmdir()
        (self.root / "socket").symlink_to(self.tmp.name)
        code, out = self.go()
        self.assertNoStart(out)

    def test_workspace_symlink(self):
        link = Path(self.tmp.name) / "link"
        link.symlink_to(self.root)
        with patch.object(m, "ROOT", link):
            code, out = self.go()
        self.assertNoStart(out)

    def test_postmaster_pid_present(self):
        (self.root / "data" / "postmaster.pid").write_text("1\n")
        code, out = self.go()
        self.assertNoStart(out)
        self.assertTrue((self.root / "data" / "postmaster.pid").exists())

    def test_socket_directory_not_empty(self):
        (self.root / "socket" / "stale").write_text("")
        code, out = self.go()
        self.assertNoStart(out)

    def test_process_referencing_workspace(self):
        entry = self.proc / "4242"
        entry.mkdir()
        (entry / "cmdline").write_bytes(b"postgres\0-D\0" + str(self.root / "data").encode() + b"\0")
        code, out = self.go()
        self.assertNoStart(out)

    def test_unrelated_and_unreadable_processes_are_ignored(self):
        other = self.proc / "11"
        other.mkdir()
        (other / "cmdline").write_bytes(b"bash\0/var/lib/postgresql/t24-actor-discovery\0")
        (self.proc / "12").mkdir()  # no cmdline: vanished process
        (self.proc / "self").mkdir()
        code, out = self.go()
        self.assertEqual(code, 0, out)

    def test_preexisting_readback_log_or_evidence_or_inventory(self):
        for name in (m.READBACK_LOG, m.READBACK_EVIDENCE, "actor_inventory.json"):
            (self.root / name).write_text("x")
            self.fake.calls.clear()
            code, out = self.go()
            self.assertEqual(code, 1)
            self.assertNotIn("pg_ctl:start", self.fake.calls)
            (self.root / name).unlink()

    def test_missing_expected_entry(self):
        (self.root / "postgres.log").unlink()
        code, out = self.go()
        self.assertNoStart(out)

    def test_evidence_state_faults(self):
        faults = [
            ("status", "PASS"), ("failure", "other"), ("isolated_cluster_stopped", False),
            ("cleanup_errors", ["x"]), ("backup_role_oid", 1), ("source_system_identifier", "1"),
            ("workspace", "/elsewhere"), ("copy_database", "x"), ("restore_role", "x"),
            ("archive_sha256", "0" * 64),
            ("source_final", {"role_nologin": False, "identity_ok": True, "backup_sessions": 0}),
            ("source_final", {"role_nologin": True, "identity_ok": True, "backup_sessions": 1}),
            ("source_final", {"role_nologin": True, "identity_ok": False, "backup_sessions": 0}),
        ]
        good = copy.deepcopy(self.evidence)
        for key, value in faults:
            self.evidence = copy.deepcopy(good)
            self.evidence[key] = value
            self.write_evidence()
            self.fake.calls.clear()
            code, out = self.go()
            self.assertNoStart(out)

    def test_evidence_artifact_mode_and_type_faults(self):
        for name in ("p2.dump", "execution_evidence.json", "source_baseline.json", "restored_baseline.json"):
            (self.root / name).chmod(0o644)
            code, out = self.go()
            self.assertNoStart(out)
            (self.root / name).chmod(0o600)
        target = self.root / "p2.dump"
        data = target.read_bytes()
        target.unlink()
        (self.root / "real").write_bytes(data)
        target.symlink_to(self.root / "real")
        (self.root / "real").unlink()
        os.symlink(self.tmp.name, self.root / "real")
        code, out = self.go()
        self.assertNoStart(out)

    def test_archive_hash_mismatch(self):
        self.write("p2.dump", b"tampered")
        code, out = self.go()
        self.assertNoStart(out)

    def test_recorded_baselines_missing_target(self):
        baseline = json.loads((self.root / "restored_baseline.json").read_text())
        baseline["structure"].pop()
        self.write("restored_baseline.json", json.dumps(baseline).encode())
        code, out = self.go()
        self.assertNoStart(out)

    def test_controldata_faults(self):
        for state, ident in (("in production", RESTORED_ID), ("shut down", SOURCE_ID)):
            self.fake.controldata_state, self.fake.controldata_id = state, ident
            code, out = self.go()
            self.assertNoStart(out)

    def test_wrong_pg_version(self):
        (self.root / "data" / "PG_VERSION").write_text("17\n")
        code, out = self.go()
        self.assertNoStart(out)

    def test_archive_extraction_faults(self):
        self.fake.ddl = self.fake.ddl.replace("ck_skus_tipo", "ck_other")
        code, out = self.go()
        self.assertNoStart(out)
        self.fake.ddl = "".join(f"    CONSTRAINT {n} {self.archived[n]},\n" for n in m.TARGETS)
        self.fake.ddl += self.fake.ddl.splitlines(True)[0]
        code, out = self.go()
        self.assertNoStart(out)

    def test_non_postgres_operator_is_rejected_by_real_check(self):
        if m.pwd.getpwuid(os.geteuid()).pw_name == "postgres":
            self.skipTest("running as postgres")
        with patch.object(m, "require_operator", self.real_require_operator()):
            code, out = self.go()
        self.assertNoStart(out)

    @staticmethod
    def real_require_operator():
        spec = importlib.util.spec_from_file_location("readback2", HERE / "t24_v2_check_readback.py")
        other = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(other)
        return other.require_operator


class IdentityPinTests(Base):
    def assertPinFails(self, **override):
        self.fake.identity_overrides = override
        self.fake.calls.clear()
        code, out = self.go()
        self.assertEqual(code, 1)
        self.assertNotIn("psql:checks", self.fake.calls)
        self.assertIn("pg_ctl:stop", self.fake.calls)
        self.assertEqual(self.readback_evidence()["status"], "BLOCKED")
        self.assertEqual(self.readback_evidence()["constraints"], [])
        (self.root / m.READBACK_LOG).unlink()
        (self.root / m.READBACK_EVIDENCE).unlink()

    def test_each_identity_field_is_pinned(self):
        for field, value in (
            ("database", "p2"), ("session_user", "postgres"), ("current_user", "postgres"),
            ("system_identifier", SOURCE_ID), ("system_identifier", "123"),
            ("data_directory", "/var/lib/postgresql/18/main"),
            ("listener", "*"), ("socket", "/var/run/postgresql"), ("port", "5432"),
            ("socket_permissions", "0777"), ("logging_collector", "on"),
            ("in_recovery", True), ("transaction_read_only", "off"),
        ):
            self.assertPinFails(**{field: value})

    def test_missing_identity_field(self):
        self.fake.identity = lambda: {"database": m.COPY_DB}
        code, out = self.go()
        self.assertEqual(code, 1)
        self.assertNotIn("psql:checks", self.fake.calls)
        self.assertIn("pg_ctl:stop", self.fake.calls)


class ConstraintFaultTests(Base):
    def run_with(self, mutate):
        mutate(self.fake.checks)
        code, out = self.go()
        return code, out, self.readback_evidence()

    def test_wrong_inventory_shapes(self):
        for mutate in (lambda c: c.pop(), lambda c: c.append(copy.deepcopy(c[0])),
                       lambda c: c[0].update(name="ck_unknown"),
                       lambda c: c[0].update(table="other"),
                       lambda c: c.__setitem__(1, copy.deepcopy(c[0]))):
            self.setUp()
            code, out, ev = self.run_with(mutate)
            self.assertEqual(code, 1)
            self.assertEqual(ev["status"], "BLOCKED")
            self.assertEqual(ev["constraints"], [])
            self.assertIn("pg_ctl:stop", self.fake.calls)

    def test_flag_faults_are_anomalies(self):
        for field, value in (("validated", False), ("enforced", False), ("no_inherit", True)):
            self.setUp()
            code, out, ev = self.run_with(lambda c: c[0].update({field: value}))
            self.assertEqual(code, 1)
            self.assertEqual(ev["verdict"], "ANOMALY_BLOCKED")
            self.assertTrue(any("flags" in a for a in ev["anomalies"]))

    def test_unexpected_literal_blocks_and_withholds_definition(self):
        self.setUp()
        secret = "SECRETVALUE"
        code, out, ev = self.run_with(lambda c: c[0].update(
            plain=c[0]["plain"].replace("ENTREGA", secret)))
        self.assertEqual(code, 1)
        self.assertTrue(any("unexpected literal" in a for a in ev["anomalies"]))
        self.assertNotIn(secret, out)
        self.assertNotIn(secret, json.dumps(ev))

    def test_missing_literal_is_anomaly(self):
        code, out, ev = self.run_with(lambda c: c[0].update(
            plain=c[0]["plain"].replace(", 'CONSUMO'::character varying", ""),
            pretty=c[0]["pretty"]))
        self.assertEqual(code, 1)
        self.assertTrue(any("literal missing" in a for a in ev["anomalies"]))

    def test_pretty_fingerprint_must_match_recorded_restored_baseline(self):
        code, out, ev = self.run_with(lambda c: c[0].update(pretty=c[0]["pretty"] + " "))
        self.assertEqual(code, 1)
        self.assertTrue(any("recorded restored baseline" in a for a in ev["anomalies"]))

    def test_recorded_source_fingerprint_difference_is_reported_not_gated(self):
        code, out, ev = self.run_with(lambda c: None)
        self.assertEqual(code, 0)
        for row in ev["constraints"]:
            self.assertFalse(row["restored_pretty_fingerprint_equals_recorded_source"])

    def test_text_difference_with_equal_signature_is_evidence_only(self):
        def mutate(checks):
            checks[0]["plain"] = ("CHECK ((tipo)::text = ANY (ARRAY['CONSUMO'::character varying, "
                                  "'ENTREGA'::character varying]::text[]))")
        code, out, ev = self.run_with(mutate)
        self.assertEqual(code, 0)
        self.assertEqual(ev["verdict"], "SEMANTIC_SIGNATURE_EQUAL_TEXT_DIFFERS_OWNER_REVIEW")
        self.assertEqual(ev["constraints"][0]["result"], "semantic_signature_equal_text_differs")
        self.assertFalse(ev["constraints"][0]["restored_plain_equals_archive"])

    def test_text_difference_with_different_shape_is_not_equivalent(self):
        code, out, ev = self.run_with(lambda c: c[0].update(
            plain="CHECK (((tipo)::text = 'ENTREGA'::text) OR ((tipo)::text = 'CONSUMO'::text))"))
        self.assertEqual(code, 0)
        self.assertEqual(ev["verdict"], "DIFFERENCES_OWNER_REVIEW")
        self.assertEqual(ev["constraints"][0]["result"], "differs_from_archive")

    def test_signature_function_rejects_duplicates_and_other_columns(self):
        a = archive_definition("A,A")
        self.assertIsNone(m.signature(a))
        self.assertNotEqual(m.signature(archive_definition("A,B")),
                            m.signature(archive_definition("A,B").replace("tipo", "estado")))
        self.assertEqual(m.signature(archive_definition("A,B")), m.signature(pretty_definition("B,A")))

    def test_invalid_json_from_database(self):
        original = self.fake.__call__

        def broken(command, **kwargs):
            result = original(command, **kwargs)
            if Path(command[0]).name == "psql":
                result.stdout = b"not json SECRETROW"
            return result
        with patch.object(m.subprocess, "run", broken):
            code, out = self.go()
        self.assertEqual(code, 1)
        self.assertNotIn("SECRETROW", out)
        self.assertIn("pg_ctl:stop", self.fake.calls)


class ShutdownGuaranteeTests(Base):
    def test_stop_called_after_query_exception(self):
        def hook(kind):
            if kind == "checks":
                raise RuntimeError("boom SECRET")
        self.fake.psql_hook = hook
        code, out = self.go()
        self.assertEqual(code, 1)
        self.assertEqual(self.fake.calls.count("pg_ctl:stop"), 1)
        self.assertNotIn("SECRET", out)
        self.assertNotIn("SECRET", json.dumps(self.readback_evidence()))
        self.assertEqual(os.listdir(self.root / "socket"), [])

    def test_stop_called_for_each_signal(self):
        for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            self.setUp()

            def hook(kind, number=number):
                if kind == "checks":
                    m.interrupted(number, None)
            self.fake.psql_hook = hook
            code, out = self.go()
            self.assertEqual(code, 1)
            self.assertEqual(self.fake.calls.count("pg_ctl:stop"), 1)
            self.assertIn("interruption", out)
            self.assertIn((signal.SIGINT, signal.SIG_IGN), self.sig)

    def test_signal_during_start_still_stops_a_half_started_cluster(self):
        original = self.fake.pg_ctl

        def start_then_signal(args):
            result = original(args)
            if "start" in args:
                m.interrupted(signal.SIGTERM, None)
            return result
        self.fake.pg_ctl = start_then_signal
        code, out = self.go()
        self.assertEqual(code, 1)
        self.assertEqual(self.fake.calls.count("pg_ctl:stop"), 1)
        self.assertNotIn("psql:identity", self.fake.calls)

    def test_handlers_installed_then_ignored_during_cleanup(self):
        self.go()
        installed = [n for n, h in self.sig if h is m.interrupted]
        self.assertEqual(set(installed), {signal.SIGINT, signal.SIGTERM, signal.SIGHUP})
        ignored = [n for n, h in self.sig if h is signal.SIG_IGN]
        self.assertEqual(set(ignored), {signal.SIGINT, signal.SIGTERM, signal.SIGHUP})

    def test_failed_start_with_half_started_postmaster_is_stopped(self):
        self.fake.start_fails = True
        code, out = self.go()
        self.assertEqual(code, 1)
        self.assertEqual(self.fake.calls.count("pg_ctl:stop"), 1)
        self.assertNotIn("psql:identity", self.fake.calls)
        self.assertEqual(self.readback_evidence()["status"], "BLOCKED")

    def test_failed_stop_is_reported_with_recovery_command(self):
        self.fake.stop_fails = True
        code, out = self.go()
        self.assertEqual(code, 1)
        self.assertIn("RECOVERY: sudo -u postgres /usr/lib/postgresql/18/bin/pg_ctl -D "
                      f"{self.root}/data -m fast -w stop", out)
        self.assertTrue(self.readback_evidence()["cleanup_errors"])

    def test_leftover_pid_and_socket_become_cleanup_errors(self):
        self.fake.leave_pid_on_stop = True
        original = self.fake.pg_ctl

        def stop_leaves_pid(args):
            result = original(args)
            if "stop" in args:
                self.fake.pid().write_text("1\n")
            return result
        self.fake.pg_ctl = stop_leaves_pid
        code, out = self.go()
        self.assertEqual(code, 1)
        errors = " ".join(self.readback_evidence()["cleanup_errors"])
        self.assertIn("postmaster.pid remains", errors)
        self.assertIn("Socket directory is not empty", errors)

    def test_leftover_process_becomes_cleanup_error(self):
        original = self.fake.pg_ctl

        def stop_but_process_remains(args):
            result = original(args)
            if "stop" in args:
                entry = self.proc / "777"
                entry.mkdir(exist_ok=True)
                (entry / "cmdline").write_bytes(str(self.root).encode())
            return result
        self.fake.pg_ctl = stop_but_process_remains
        code, out = self.go()
        self.assertEqual(code, 1)
        self.assertIn("still references", " ".join(self.readback_evidence()["cleanup_errors"]))

    def test_changed_protected_artifact_is_detected(self):
        original = self.fake.pg_ctl

        def stop_mutates_log(args):
            result = original(args)
            if "stop" in args:
                with (self.root / "postgres.log").open("ab") as stream:
                    stream.write(b"x")
            return result
        self.fake.pg_ctl = stop_mutates_log
        code, out = self.go()
        self.assertEqual(code, 1)
        ev = self.readback_evidence()
        self.assertFalse(ev["protected_unchanged"])
        self.assertIn("byte-identity", " ".join(ev["cleanup_errors"]))

    def test_stopped_cluster_is_not_stopped_twice(self):
        self.go()
        self.assertEqual(self.fake.calls.count("pg_ctl:stop"), 1)

    def test_precondition_failure_never_touches_cluster_or_writes_files(self):
        (self.root / "data" / "postmaster.pid").write_text("1\n")
        code, out = self.go()
        self.assertEqual(code, 1)
        self.assertNotIn("pg_ctl:stop", self.fake.calls)
        self.assertEqual(sorted(os.listdir(self.root)), sorted(m.EXPECTED_ENTRIES))

    def test_evidence_is_one_shot(self):
        self.go()
        with self.assertRaises(FileExistsError):
            fd = os.open(self.root, os.O_RDONLY)
            try:
                m.write_evidence(fd, {})
            finally:
                os.close(fd)


if __name__ == "__main__":
    unittest.main()
