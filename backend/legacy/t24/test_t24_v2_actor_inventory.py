"""Offline tests for the actor inventory. No sudo, no PostgreSQL, no real subprocess."""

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
import unittest
from unittest.mock import patch


HERE = Path(__file__).parent


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


m = load("inventory", "t24_v2_actor_inventory.py")
rb = load("rbtests", "test_t24_v2_check_readback.py")
discovery = load("discovery", "t24_manual_actor_discovery.py")

SOURCE_ID = "7675862123398147199"
RESTORED_ID = "7700000000000000001"
FORBIDDEN_SQL = re.compile(r"\b(CREATE|DROP|ALTER|INSERT|UPDATE|DELETE|TRUNCATE|GRANT|REVOKE|COPY|LOGIN)\b")
TOTAL = 5


def entries(*items):
    return [{"identifier": i, "identifier_utf8_hex": (i or "").encode().hex(),
             "is_null": i is None, "is_empty": i == "", "occurrences": n} for i, n in items]


class InvFake(rb.Fake):
    def __init__(self, root):
        super().__init__(root, [])
        self.results = [entries(("alice", 3), (" Alice", 1), (None, 1)) for _ in m.ACTOR_FIELDS]
        self.types = [{"table": t, "column": c, "type": "text"} for t, c in m.ACTOR_FIELDS]
        self.sql = None

    def __call__(self, command, **kwargs):
        if Path(command[0]).name != "psql":
            return super().__call__(command, **kwargs)
        self.commands.append(("psql", command[1:], kwargs))
        self.sql = kwargs["input"].decode()
        self.calls.append("psql:session")
        if self.psql_hook:
            self.psql_hook("session")
        lines = [self.identity(), self.types, *self.results]
        return self.result(0, "\n".join(json.dumps(x) for x in lines) + "\n")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.root, self.proc = base / "v2", base / "proc"
        self.proc.mkdir()
        self.root.mkdir(mode=0o700)
        (self.root / "data").mkdir(mode=0o700)
        (self.root / "socket").mkdir(mode=0o700)
        (self.root / "data" / "PG_VERSION").write_text("18\n")
        dump = b"synthetic dump"
        self.evidence = {
            "status": "BLOCKED", "failure": m.MISMATCH, "backup_role_oid": 6686892,
            "source_system_identifier": SOURCE_ID, "workspace": str(self.root),
            "copy_database": m.COPY_DB, "restore_role": m.RESTORE_ROLE,
            "archive_sha256": hashlib.sha256(dump).hexdigest(), "isolated_cluster_stopped": True,
            "source_final": {"role_nologin": True, "identity_ok": True, "backup_sessions": 0}}
        self.write("p2.dump", dump)
        self.write("postgres.log", b"log\n", 0o600)
        self.write("readback_postgres.log", b"rb log\n", 0o600)
        self.write("source_baseline.json", b"{}")
        rows = {t: {"count": TOTAL, "sha256": "0" * 64} for t, _ in m.ACTOR_FIELDS}
        self.write("restored_baseline.json", json.dumps({"rows": rows}).encode())
        self.write("execution_evidence.json", json.dumps(self.evidence).encode())
        self.readback = {"status": "READBACK_COMPLETE", "anomalies": [], "cleanup_errors": [],
                         "protected_unchanged": True, "verdict": "DIFFERENCES_OWNER_REVIEW",
                         "protected_sha256_before": {
                             n: hashlib.sha256((self.root / n).read_bytes()).hexdigest()
                             for n in m.ORIGINAL}}
        self.write_readback()
        self.fake = InvFake(self.root)
        self.sig = []
        for item in (patch.object(m, "ROOT", self.root), patch.object(m, "PROC", self.proc),
                     patch.object(m, "require_operator", lambda: None),
                     patch.object(m.subprocess, "run", self.fake),
                     patch.object(m.time, "sleep", lambda s: None),
                     patch.object(m.signal, "signal", lambda n, h: self.sig.append((n, h)))):
            item.start()
            self.addCleanup(item.stop)

    def write(self, name, data, mode=0o600):
        (self.root / name).write_bytes(data)
        (self.root / name).chmod(mode)

    def write_readback(self):
        self.write("readback_evidence.json", json.dumps(self.readback).encode())

    def go(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = m.main()
        return code, out.getvalue()

    def hashes(self):
        return {n: hashlib.sha256((self.root / n).read_bytes()).hexdigest() for n in m.PROTECTED}

    def inventory(self):
        return json.loads((self.root / m.INVENTORY).read_text())

    def assertNoStart(self, code, out):
        self.assertEqual(code, 1)
        self.assertNotIn("pg_ctl:start", self.fake.calls)
        self.assertNotIn("psql:session", self.fake.calls)
        self.assertFalse((self.root / m.INVENTORY_LOG).exists())
        self.assertFalse((self.root / m.INVENTORY).exists())
        self.assertIn("BLOCKED", out)


class StaticTests(unittest.TestCase):
    source = (HERE / "t24_v2_actor_inventory.py").read_text()

    def test_actor_fields_and_queries_match_the_discovery_script_exactly(self):
        self.assertEqual(m.ACTOR_FIELDS, discovery.ACTOR_FIELDS)
        self.assertEqual(m.identifier("a\"b"), discovery.identifier("a\"b"))
        for table, column in discovery.ACTOR_FIELDS:
            self.assertEqual(m.actor_query(table, column), discovery.actor_query(table, column))

    def test_session_sql_is_one_read_only_rolled_back_transaction(self):
        sql = m.session_sql()
        self.assertTrue(sql.startswith("BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;"))
        self.assertTrue(sql.rstrip().endswith("ROLLBACK;"))
        self.assertEqual(sql.count("BEGIN"), 1)
        self.assertIn("SET LOCAL search_path=pg_catalog;", sql)
        self.assertIsNone(FORBIDDEN_SQL.search(sql))
        actor_tables = re.findall(r"FROM public\.\"(\w+)\"", sql)
        self.assertEqual(actor_tables, [t for t, _ in m.ACTOR_FIELDS])

    def test_never_targets_source_or_backup_role_or_mutates_roles(self):
        self.assertNotIn("5432", self.source)
        self.assertNotIn('"-d", "p2"', self.source)
        self.assertNotIn("p2_backup_ro", self.source)
        self.assertIsNone(re.search(r"ALTER\s+ROLE|pg_dump|initdb|CREATE DATABASE|pg_restore", self.source))
        self.assertIn('"-U", RESTORE_ROLE, "-d", COPY_DB', self.source)

    def test_pinned_files_are_unchanged(self):
        for name, digest in (
            ("t24_manual_actor_discovery.py", "4a40c32f486553a763d816785d0295c66fc6c4c9077ec1ec016672ebc433104b"),
            ("t24_manual_actor_discovery.txt", "1dcf22bd41c5b349addddbc75f73937fb1454cbb73e76402a231f047550b9b27"),
            ("t24_v2_check_readback.py", "80368a7954cfea8bf251dc755908f92de1869664d1311ec62eacae0f9f907520"),
            ("t24_v2_check_readback.sh", "94eefdb98a613b4cd6e8e13429dbd2807fe72c31bdc23114074dcaf68772fbe6")):
            self.assertEqual(hashlib.sha256((HERE / name).read_bytes()).hexdigest(), digest, name)


class LauncherTests(unittest.TestCase):
    launcher = HERE / "t24_v2_actor_inventory.sh"

    def test_launcher_is_private_valid_and_hash_pinned(self):
        text = self.launcher.read_text()
        self.assertEqual(stat.S_IMODE(self.launcher.stat().st_mode), 0o700)
        subprocess.run(["bash", "-n", str(self.launcher)], check=True)
        pinned = re.search(r'expected = "([0-9a-f]{64})"', text)[1]
        self.assertEqual(pinned, hashlib.sha256((HERE / "t24_v2_actor_inventory.py").read_bytes()).hexdigest())
        for needle in ("set -euo pipefail", "sudo -u postgres /usr/bin/env -i",
                       "PATH=/usr/lib/postgresql/18/bin:/usr/bin:/bin",
                       'cp -- "$script" "$copy"', '/usr/bin/python3 -B - "$copy" <<\'PY\'',
                       '/usr/bin/python3 -B - < "$copy"'):
            self.assertIn(needle, text)
        self.assertEqual(text.count('"$script"'), 1)
        self.assertNotIn("psql", text)
        self.assertNotIn("pg_ctl", text)


class SuccessTests(Base):
    def test_success_path_outputs_and_byte_identity(self):
        before = self.hashes()
        code, out = self.go()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.fake.calls, [
            "pg_controldata", "pg_ctl:start", "psql:session", "pg_ctl:status", "pg_ctl:stop",
            "pg_ctl:status"])
        self.assertEqual(self.hashes(), before)
        path = self.root / m.INVENTORY
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        data = self.inventory()
        self.assertEqual(data["status"], "INVENTORY_COMPLETE")
        self.assertIs(data["v2_certified"], False)
        self.assertIs(data["mappings_applied"], False)
        self.assertIn("not certified for production cutover", data["approved_use"])
        self.assertEqual(len(data["known_unresolved_limitation"]["constraints"]), 10)
        self.assertTrue(data["protected_unchanged"])
        self.assertEqual(data["protected_sha256_before"], before)
        self.assertEqual(len(data["fields"]), 9)
        self.assertEqual(data["fields"][0]["entries"][1]["identifier"], " Alice")
        self.assertEqual(data["readback_verdict"], "DIFFERENCES_OWNER_REVIEW")
        self.assertEqual(os.listdir(self.root / "socket"), [])
        self.assertTrue((self.root / m.INVENTORY_LOG).exists())
        self.assertIn('" Alice"  occurrences=1', out)
        self.assertIn("<NULL>  occurrences=1", out)
        self.assertIn("administradores.actor_id: distinct=3 rows=5 null=1 empty=0", out)
        self.assertIn("NOT certified for production cutover", out)

    def test_start_command_and_psql_targets(self):
        self.go()
        start = next(a for t, a, k in self.fake.commands if t == "pg_ctl" and "start" in a)
        joined = " ".join(start)
        self.assertIn("-l " + str(self.root / m.INVENTORY_LOG), joined)
        self.assertIn(f"-k {self.root / 'socket'} -p 65424 -c listen_addresses='' "
                      "-c unix_socket_permissions=0700", joined)
        for tool, args, kwargs in self.fake.commands:
            if tool == "psql":
                self.assertEqual(args[args.index("-h") + 1], str(self.root / "socket"))
                self.assertEqual(args[args.index("-p") + 1], "65424")
                self.assertEqual(args[args.index("-U") + 1], "t24_restore")
                self.assertEqual(args[args.index("-d") + 1], "p2_actor_discovery")
                self.assertEqual(kwargs["env"]["PGOPTIONS"], "-c default_transaction_read_only=on")
        for _, _, kwargs in self.fake.commands:
            self.assertIs(kwargs["stderr"], subprocess.DEVNULL)


class PreconditionTests(Base):
    def check_blocked(self):
        code, out = self.go()
        self.assertNoStart(code, out)

    def test_filesystem_faults(self):
        (self.root / "data").chmod(0o750)
        self.check_blocked()
        (self.root / "data").chmod(0o700)
        self.root.chmod(0o755)
        self.check_blocked()
        self.root.chmod(0o700)
        (self.root / "data" / "postmaster.pid").write_text("1\n")
        self.check_blocked()
        (self.root / "data" / "postmaster.pid").unlink()
        (self.root / "socket" / "stale").write_text("")
        self.check_blocked()
        (self.root / "socket" / "stale").unlink()
        (self.root / "data" / "PG_VERSION").write_text("17\n")
        self.check_blocked()

    def test_process_referencing_workspace(self):
        (self.proc / "4242").mkdir()
        (self.proc / "4242" / "cmdline").write_bytes(b"postgres\0-D\0" + str(self.root / "data").encode())
        self.check_blocked()

    def test_existing_or_missing_entries(self):
        for name in (m.INVENTORY, m.INVENTORY_LOG):
            (self.root / name).write_text("x")
            code, out = self.go()
            self.assertEqual(code, 1)
            self.assertNotIn("pg_ctl:start", self.fake.calls)
            self.assertEqual((self.root / name).read_text(), "x")
            (self.root / name).unlink()
        (self.root / "readback_postgres.log").unlink()
        self.check_blocked()

    def test_readback_not_clean(self):
        good = copy.deepcopy(self.readback)
        for key, value in (("status", "BLOCKED"), ("anomalies", ["x"]), ("cleanup_errors", ["x"]),
                           ("protected_unchanged", False)):
            self.readback = copy.deepcopy(good)
            self.readback[key] = value
            self.write_readback()
            self.check_blocked()
        self.readback = copy.deepcopy(good)
        self.readback["protected_sha256_before"]["postgres.log"] = "0" * 64
        self.write_readback()
        self.check_blocked()

    def test_execution_evidence_and_archive_faults(self):
        self.evidence["status"] = "PASS"
        self.write("execution_evidence.json", json.dumps(self.evidence).encode())
        self.check_blocked()
        self.evidence["status"] = "BLOCKED"
        self.write("execution_evidence.json", json.dumps(self.evidence).encode())
        self.write("p2.dump", b"tampered")
        self.check_blocked()

    def test_artifact_mode_and_controldata_faults(self):
        (self.root / "readback_evidence.json").chmod(0o644)
        self.check_blocked()
        (self.root / "readback_evidence.json").chmod(0o600)
        for state, ident in (("in production", RESTORED_ID), ("shut down", SOURCE_ID)):
            self.fake.controldata_state, self.fake.controldata_id = state, ident
            self.check_blocked()

    def test_missing_actor_row_count(self):
        self.write("restored_baseline.json", b'{"rows": {}}')
        self.check_blocked()


class BlockedAfterStartTests(Base):
    def assertBlockedAndStopped(self, code):
        self.assertEqual(code, 1)
        self.assertEqual(self.fake.calls.count("pg_ctl:stop"), 1)
        data = self.inventory()
        self.assertEqual(data["status"], "BLOCKED")
        self.assertEqual(data["fields"], [])
        self.assertIs(data["v2_certified"], False)
        self.assertEqual(os.listdir(self.root / "socket"), [])

    def test_identity_pin_failure(self):
        for field, value in (("database", "p2"), ("session_user", "postgres"),
                             ("system_identifier", SOURCE_ID), ("port", "5432"),
                             ("listener", "*"), ("transaction_read_only", "off")):
            self.setUp()
            self.fake.identity_overrides = {field: value}
            code, out = self.go()
            self.assertBlockedAndStopped(code)
            self.assertNotIn("alice", out)

    def test_occurrence_count_mismatch(self):
        self.fake.results[2] = entries(("alice", 1))
        code, out = self.go()
        self.assertBlockedAndStopped(code)
        self.assertNotIn("alice", out)
        self.assertNotIn("alice", (self.root / m.INVENTORY).read_text())

    def test_unsupported_column_type_or_missing_field(self):
        self.fake.types[0]["type"] = "integer"
        code, out = self.go()
        self.assertBlockedAndStopped(code)
        self.setUp()
        self.fake.types.pop()
        code, out = self.go()
        self.assertBlockedAndStopped(code)

    def test_wrong_result_count_and_invalid_json(self):
        self.fake.results.pop()
        code, out = self.go()
        self.assertBlockedAndStopped(code)
        self.setUp()
        original = self.fake.__call__

        def broken(command, **kwargs):
            result = original(command, **kwargs)
            if Path(command[0]).name == "psql":
                result.stdout = b"not json SECRETROW"
            return result
        with patch.object(m.subprocess, "run", broken):
            code, out = self.go()
        self.assertBlockedAndStopped(code)
        self.assertNotIn("SECRETROW", out)


class ShutdownTests(Base):
    def test_stop_after_exception_without_leaking_it(self):
        def hook(kind):
            raise RuntimeError("boom SECRET")
        self.fake.psql_hook = hook
        code, out = self.go()
        self.assertEqual(code, 1)
        self.assertEqual(self.fake.calls.count("pg_ctl:stop"), 1)
        self.assertNotIn("SECRET", out)
        self.assertNotIn("SECRET", (self.root / m.INVENTORY).read_text())

    def test_stop_after_each_signal(self):
        for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            self.setUp()

            def hook(kind, number=number):
                m.interrupted(number, None)
            self.fake.psql_hook = hook
            code, out = self.go()
            self.assertEqual(code, 1)
            self.assertEqual(self.fake.calls.count("pg_ctl:stop"), 1)
            self.assertIn("interruption", out)
        self.assertEqual({n for n, h in self.sig if h is signal.SIG_IGN},
                         {signal.SIGINT, signal.SIGTERM, signal.SIGHUP})

    def test_failed_start_is_still_stopped(self):
        self.fake.start_fails = True
        code, out = self.go()
        self.assertEqual(code, 1)
        self.assertEqual(self.fake.calls.count("pg_ctl:stop"), 1)
        self.assertNotIn("psql:session", self.fake.calls)

    def test_failed_stop_prints_recovery_command(self):
        self.fake.stop_fails = True
        code, out = self.go()
        self.assertEqual(code, 1)
        self.assertIn("RECOVERY: sudo -u postgres /usr/lib/postgresql/18/bin/pg_ctl -D "
                      f"{self.root}/data -m fast -w stop", out)
        self.assertNotIn("alice", out)  # inventory is not printed on a blocked run

    def test_changed_protected_file_is_detected(self):
        original = self.fake.pg_ctl

        def stop_mutates(args):
            result = original(args)
            if "stop" in args:
                with (self.root / "readback_postgres.log").open("ab") as stream:
                    stream.write(b"x")
            return result
        self.fake.pg_ctl = stop_mutates
        code, out = self.go()
        self.assertEqual(code, 1)
        data = self.inventory()
        self.assertFalse(data["protected_unchanged"])
        self.assertIn("byte-identity", " ".join(data["cleanup_errors"]))

    def test_leftover_pid_is_a_cleanup_error(self):
        original = self.fake.pg_ctl

        def leaves_pid(args):
            result = original(args)
            if "stop" in args:
                self.fake.pid().write_text("1\n")
            return result
        self.fake.pg_ctl = leaves_pid
        code, out = self.go()
        self.assertEqual(code, 1)
        self.assertIn("postmaster.pid remains", " ".join(self.inventory()["cleanup_errors"]))

    def test_inventory_is_one_shot(self):
        self.go()
        fd = os.open(self.root, os.O_RDONLY)
        try:
            with self.assertRaises(FileExistsError):
                m.write_inventory(fd, {})
        finally:
            os.close(fd)


if __name__ == "__main__":
    unittest.main()
