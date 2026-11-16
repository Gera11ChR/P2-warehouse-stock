"""Offline fault-injection checks: no PostgreSQL process or connection allowed."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import types
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location(
    "discovery", Path(__file__).with_name("t24_manual_actor_discovery.py")
)
m = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(m)


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir="/tmp/opencode")
        self.root = Path(self.temp.name) / "discovery"
        self.events = []
        self.fail_tool = None
        self.bad_identity = False
        self.bad_backup = False
        self.drift = False
        self.baseline_calls = 0
        self.signals = {s: signal.getsignal(s) for s in (signal.SIGINT, signal.SIGTERM)}
        self.patches = [
            patch.object(m, "ROOT", self.root),
            patch.object(m.pwd, "getpwuid", return_value=types.SimpleNamespace(pw_name="postgres")),
            patch.object(m, "source_state", return_value={"identity_ok": True,
                "role_nologin": True, "backup_sessions": 0, "database_bytes": 12000000,
                "database_oid": 10000}),
            patch.object(m, "toggle_login", side_effect=lambda on: self.events.append(("login", on))),
            patch.object(m, "run", side_effect=self.run_tool),
            patch.object(m, "baseline", side_effect=self.baseline),
            patch.object(m, "Snapshot", side_effect=self.snapshot),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        for s, handler in self.signals.items():
            signal.signal(s, handler)
        self.temp.cleanup()

    def identity(self):
        return {"system_identifier": m.SOURCE_ID if self.bad_identity else "different-cluster",
            "data_directory": str(self.root / "data"), "listener": "",
            "socket": str(self.root / "socket"), "port": m.PORT,
            "operator": m.RESTORE_ROLE, "databases": ["postgres", "template0", "template1"]}

    def run_tool(self, tool, args, **kwargs):
        self.events.append((tool, args, kwargs))
        if self.fail_tool == tool:
            raise m.Blocked("Injected tool failure.")
        if tool == "pg_dump":
            (self.root / "p2.dump").write_bytes(b"fake-archive-for-offline-test")
        if tool == "psql" and "CREATE DATABASE" not in kwargs.get("sql", ""):
            return json.dumps(self.identity())
        return ""

    def snapshot(self, *, source=False):
        test = self
        class FakeSnapshot:
            def query(self, sql, *, stage):
                if "pg_export_snapshot" in sql:
                    return "0001-0002-1"
                if "'session_user',session_user" in sql:
                    return {"database": "p2", "session_user": m.BACKUP_ROLE,
                            "current_user": m.BACKUP_ROLE,
                            "role_oid": 999 if test.bad_backup else m.BACKUP_OID,
                            "database_oid": 10000}
                if "'database',current_database()" in sql:
                    return {"database": m.COPY_DB, "operator": m.RESTORE_ROLE,
                        "data_directory": str(test.root / "data"),
                        "system_identifier": "different-cluster"}
                test.events.append(("actor_query", sql))
                return []
            def close(self):
                test.events.append(("snapshot_closed", source))
        return FakeSnapshot()

    def baseline(self, snapshot):
        self.baseline_calls += 1
        result = {"rows": {table: {"count": 0, "sha256": "test"}
                           for table, _ in m.ACTOR_FIELDS}}
        if self.drift and self.baseline_calls == 3:
            result["rows"]["auditoria_eventos"]["count"] = 1
        return result

    def execute(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            status = m.execute()
        return status, out.getvalue()

    def test_success_disables_login_before_restore_and_stops_cluster(self):
        status, out = self.execute()
        self.assertEqual(status, 0)
        kinds = [event[0] for event in self.events]
        self.assertLess(self.events.index(("login", False)), kinds.index("initdb"))
        self.assertEqual(sum(e[0] == "pg_dump" for e in self.events), 1)
        restore = next(e for e in self.events if e[0] == "pg_restore" and "--single-transaction" in e[1])
        self.assertEqual(restore[1][restore[1].index("-d") + 1], m.COPY_DB)
        self.assertEqual(restore[1][restore[1].index("-h") + 1], str(self.root / "socket"))
        self.assertIn("--no-owner", restore[1])
        self.assertIn("--no-privileges", restore[1])
        self.assertIn("stop", self.events[-1][1])
        self.assertEqual(self.root.stat().st_mode & 0o777, 0o700)
        for name in ("source_baseline.json", "restored_baseline.json",
                     "actor_inventory.json", "execution_evidence.json"):
            self.assertEqual((self.root / name).stat().st_mode & 0o777, 0o600)
        self.assertIn("T24 remains BLOCKED", out)

    def test_dump_failure_disables_login_without_starting_restore(self):
        self.fail_tool = "pg_dump"
        status, _ = self.execute()
        self.assertEqual(status, 1)
        self.assertIn(("login", False), self.events)
        self.assertFalse(any(e[0] in ("initdb", "pg_ctl", "actor_query") for e in self.events))

    def test_wrong_actual_backup_role_oid_prevents_dump(self):
        self.bad_backup = True
        status, _ = self.execute()
        self.assertEqual(status, 1)
        self.assertIn(("login", False), self.events)
        self.assertFalse(any(e[0] == "pg_dump" for e in self.events))

    def test_archive_change_during_restore_prevents_inventory(self):
        original = self.run_tool
        def corrupt_archive(tool, args, **kwargs):
            value = original(tool, args, **kwargs)
            if tool == "pg_restore" and "--single-transaction" in args:
                (self.root / "p2.dump").write_bytes(b"changed")
            return value
        m.run.side_effect = corrupt_archive
        status, _ = self.execute()
        self.assertEqual(status, 1)
        self.assertFalse(any(e[0] == "actor_query" for e in self.events))

    def test_cluster_shutdown_failure_cannot_report_pass(self):
        original = self.run_tool
        def fail_stop(tool, args, **kwargs):
            if tool == "pg_ctl" and "stop" in args:
                raise m.Blocked("Injected stop failure.")
            return original(tool, args, **kwargs)
        m.run.side_effect = fail_stop
        status, out = self.execute()
        self.assertEqual(status, 1)
        self.assertIn("cluster stop unconfirmed", out)
        evidence = json.loads((self.root / "execution_evidence.json").read_text())
        self.assertEqual(evidence["status"], "BLOCKED")

    def test_missing_actor_metadata_blocks_before_reading_rows(self):
        real_baseline = self.patches[5].temp_original
        fake = types.SimpleNamespace(query=lambda sql, **kwargs:
            ["table" + str(i) for i in range(37)] if sql == m.TABLES_SQL else [])
        with self.assertRaisesRegex(m.Blocked, "actor field missing"):
            real_baseline(fake)

    def test_restore_failure_stops_cluster_and_never_queries_actors(self):
        original = self.run_tool
        def fail_restore(tool, args, **kwargs):
            if tool == "pg_restore" and "--single-transaction" in args:
                raise m.Blocked("Injected restore failure.")
            return original(tool, args, **kwargs)
        m.run.side_effect = fail_restore
        status, _ = self.execute()
        self.assertEqual(status, 1)
        self.assertIn("stop", self.events[-1][1])
        self.assertFalse(any(e[0] == "actor_query" for e in self.events))

    def test_isolation_mismatch_stops_before_create_or_restore(self):
        self.bad_identity = True
        status, _ = self.execute()
        self.assertEqual(status, 1)
        self.assertFalse(any(e[0] == "actor_query" for e in self.events))
        self.assertFalse(any(e[0] == "psql" and "CREATE DATABASE" in e[2].get("sql", "")
                             for e in self.events))

    def test_baseline_mismatch_prevents_inventory(self):
        self.drift = True
        status, _ = self.execute()
        self.assertEqual(status, 1)
        self.assertFalse((self.root / "actor_inventory.json").exists())
        self.assertFalse(any(e[0] == "actor_query" for e in self.events))

    def test_lost_login_acknowledgement_still_disables_login(self):
        def toggle(on):
            self.events.append(("login", on))
            if on:
                raise m.Blocked("Injected lost acknowledgement.")
        m.toggle_login.side_effect = toggle
        status, _ = self.execute()
        self.assertEqual(status, 1)
        self.assertIn(("login", False), self.events)

    def test_nologin_cleanup_failure_cannot_report_pass(self):
        def toggle(on):
            self.events.append(("login", on))
            if not on:
                raise m.Blocked("Injected role cleanup failure.")
        m.toggle_login.side_effect = toggle
        status, out = self.execute()
        self.assertEqual(status, 1)
        self.assertIn("NOLOGIN cleanup unconfirmed", out)
        self.assertFalse(any(e[0] == "initdb" for e in self.events))

    def test_existing_workspace_is_never_reused(self):
        self.root.mkdir()
        marker = self.root / "keep"
        marker.write_text("owner data")
        with self.assertRaises(m.Blocked):
            self.execute()
        self.assertEqual(marker.read_text(), "owner data")
        self.assertEqual(self.events, [])

    def test_inventory_query_preserves_bytes_and_does_not_select_payloads(self):
        sql = m.actor_query("auditoria_eventos", "usuario")
        self.assertIn('convert_to("usuario"::text,\'UTF8\') raw', sql)
        self.assertIn("GROUP BY 1", sql)
        self.assertIn("raw IS NULL", sql)
        self.assertIn("octet_length(raw)=0", sql)
        for forbidden in ("lower(", "trim(", "valores_anteriores", "valores_nuevos", "SELECT *"):
            self.assertNotIn(forbidden, sql)

    def test_role_toggle_is_oid_and_source_guarded(self):
        real_toggle = self.patches[3].temp_original
        with patch.object(m, "admin_query") as query:
            real_toggle(False)
        sql = query.call_args.args[0]
        self.assertIn("oid=6686892::oid", sql)
        self.assertIn(m.SOURCE_ID, sql)
        self.assertIn("ALTER ROLE p2_backup_ro NOLOGIN", sql)
        self.assertNotIn("GRANT", sql)

    def test_termination_during_dump_runs_nologin_cleanup(self):
        original = self.run_tool
        def interrupt(tool, args, **kwargs):
            if tool == "pg_dump":
                m.interrupted(signal.SIGTERM, None)
            return original(tool, args, **kwargs)
        m.run.side_effect = interrupt
        status, _ = self.execute()
        self.assertEqual(status, 1)
        self.assertIn(("login", False), self.events)

    def test_snapshot_failure_is_recorded_without_sensitive_details(self):
        m.baseline.side_effect = m.SnapshotFailure(
            "Read-only snapshot query failed; raw database errors suppressed.",
            "source.catalog_structure", "42725", "sql_error_on_error_stop")
        status, out = self.execute()
        self.assertEqual(status, 1)
        self.assertIn(("login", False), self.events)
        evidence = json.loads((self.root / "execution_evidence.json").read_text())
        self.assertEqual(evidence["snapshot_diagnostic"], {
            "stage": "source.catalog_structure", "sqlstate": "42725",
            "process_exit_classification": "sql_error_on_error_stop"})
        self.assertFalse(any(e[0] == "pg_dump" for e in self.events))
        self.assertNotIn("SELECT", out)

    def test_primary_snapshot_diagnostic_survives_cleanup_error(self):
        m.baseline.side_effect = m.SnapshotFailure(
            "Read-only snapshot query failed; raw database errors suppressed.",
            "source.catalog_structure", "42725", "sql_error_on_error_stop")
        def toggle(on):
            if not on:
                raise m.Blocked("Injected cleanup error.")
        m.toggle_login.side_effect = toggle
        status, _ = self.execute()
        self.assertEqual(status, 1)
        evidence = json.loads((self.root / "execution_evidence.json").read_text())
        self.assertEqual(evidence["snapshot_diagnostic"]["sqlstate"], "42725")
        self.assertTrue(evidence["cleanup_errors"])


class FakePsql:
    """Pipe-backed fake: exercises the real reader, starts no child process."""

    def __init__(self, *, setup_error=None):
        self.returncode = None
        self.out_read, self.out_write = os.pipe()
        self.err_read, self.err_write = os.pipe()
        self.stdout = os.fdopen(self.out_read, "rb", buffering=0)
        self.stderr = os.fdopen(self.err_read, "rb", buffering=0)
        process = self
        class Input(io.BytesIO):
            def write(self, data):
                count = super().write(data)
                if b"\\q" in data:
                    process.returncode = 0
                    process.close_writers()
                return count
        self.stdin = Input()
        if setup_error:
            self.fail(setup_error, 3)
        else:
            os.write(self.out_write, b"true\n")

    def fail(self, stderr, code):
        os.write(self.err_write, stderr)
        self.returncode = code
        self.close_writers()

    def close_writers(self):
        for attr in ("out_write", "err_write"):
            fd = getattr(self, attr)
            if fd is not None:
                os.close(fd)
                setattr(self, attr, None)

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        if self.returncode is None:
            raise subprocess.TimeoutExpired("fake-psql", timeout)
        return self.returncode

    def kill(self):
        self.returncode = -9
        self.close_writers()


class SnapshotDiagnosticTests(unittest.TestCase):
    def open_snapshot(self, *, setup_error=None):
        process = FakePsql(setup_error=setup_error)
        self.addCleanup(process.close_writers)
        self.addCleanup(process.stdout.close)
        self.addCleanup(process.stderr.close)
        self.addCleanup(process.stdin.close)
        with patch.object(m.subprocess, "Popen", return_value=process) as popen:
            snapshot = m.Snapshot(source=True)
        self.addCleanup(snapshot.close)
        return snapshot, process, popen.call_args

    def test_actual_pipe_error_retains_only_stage_sqlstate_and_exit_class(self):
        snapshot, process, invocation = self.open_snapshot()
        process.fail(b"ERROR: 42725\nDETAIL: password=DO_NOT_LEAK\n"
                     b"CONTEXT: actor=PRIVATE_ACTOR\nSELECT PRIVATE_SQL;\n", 3)
        with self.assertRaises(m.SnapshotFailure) as raised:
            snapshot.query("SELECT PRIVATE_SQL;", stage="catalog_structure")
        self.assertEqual(raised.exception.diagnostic, {
            "stage": "source.catalog_structure", "sqlstate": "42725",
            "process_exit_classification": "sql_error_on_error_stop"})
        serialized = json.dumps(raised.exception.diagnostic) + str(raised.exception)
        for secret in ("DO_NOT_LEAK", "PRIVATE_ACTOR", "PRIVATE_SQL", "DETAIL", "CONTEXT"):
            self.assertNotIn(secret, serialized)
        self.assertIn("VERBOSITY=sqlstate", invocation.args[0])
        self.assertIn("SHOW_CONTEXT=never", invocation.args[0])
        self.assertEqual(invocation.kwargs["stderr"], subprocess.PIPE)

    def test_setup_error_is_identified_before_first_identity_query(self):
        process = FakePsql(setup_error=b"ERROR: 42501\n")
        with patch.object(m.subprocess, "Popen", return_value=process):
            with self.assertRaises(m.SnapshotFailure) as raised:
                m.Snapshot(source=True)
        self.assertEqual(raised.exception.diagnostic["stage"], "source.setup")
        self.assertEqual(raised.exception.diagnostic["sqlstate"], "42501")
        self.assertTrue(process.stdout.closed)
        self.assertTrue(process.stderr.closed)

    def test_connection_error_without_sqlstate_does_not_leak_message(self):
        snapshot, process, _ = self.open_snapshot()
        process.fail(b"psql: error: connection lost; credential=PRIVATE\n", 2)
        with self.assertRaises(m.SnapshotFailure) as raised:
            snapshot.query("SELECT 1;", stage="export_snapshot")
        self.assertEqual(raised.exception.diagnostic, {
            "stage": "source.export_snapshot", "sqlstate": None,
            "process_exit_classification": "connection_failure"})
        self.assertNotIn("PRIVATE", str(raised.exception))

    def test_timeout_records_running_process_and_no_guessed_sqlstate(self):
        snapshot, process, _ = self.open_snapshot()
        with patch.object(snapshot, "read_ready", return_value=False):
            with self.assertRaises(m.SnapshotFailure) as raised:
                snapshot.query("SELECT 1;", stage="catalog_tables")
        self.assertEqual(raised.exception.diagnostic, {
            "stage": "source.catalog_tables", "sqlstate": None,
            "process_exit_classification": "still_running"})

    def test_sqlstate_partial_line_is_collected_at_eof(self):
        snapshot, process, _ = self.open_snapshot()
        process.fail(b"psql: error: ERROR: 42725", 3)
        with self.assertRaises(m.SnapshotFailure) as raised:
            snapshot.query("SELECT 1;", stage="catalog_structure")
        self.assertEqual(raised.exception.diagnostic["sqlstate"], "42725")

    def test_invalid_json_is_not_exposed(self):
        snapshot, process, _ = self.open_snapshot()
        os.write(process.out_write, b"PRIVATE_ROW_NOT_JSON\n")
        with self.assertRaises(m.SnapshotFailure) as raised:
            snapshot.query("SELECT 1;", stage="backup_identity")
        self.assertNotIn("PRIVATE_ROW", str(raised.exception))
        self.assertIsNone(raised.exception.diagnostic["sqlstate"])

    def test_message_context_cannot_be_misclassified_as_sqlstate(self):
        snapshot, process, _ = self.open_snapshot()
        process.fail(b"CONTEXT: ERROR: TOKEN\nDETAIL: ERROR: 42501\n", 3)
        with self.assertRaises(m.SnapshotFailure) as raised:
            snapshot.query("SELECT 1;", stage="catalog_structure")
        self.assertIsNone(raised.exception.diagnostic["sqlstate"])

    def test_result_channel_error_is_sanitized_and_classified(self):
        snapshot, process, _ = self.open_snapshot()
        with patch.object(snapshot, "read_ready", side_effect=OSError("PRIVATE_DETAIL")):
            with self.assertRaises(m.SnapshotFailure) as raised:
                snapshot.query("SELECT 1;", stage="catalog_columns")
        self.assertEqual(raised.exception.diagnostic["stage"], "source.catalog_columns")
        self.assertEqual(raised.exception.diagnostic["process_exit_classification"], "still_running")
        self.assertNotIn("PRIVATE_DETAIL", str(raised.exception))


class StaticRegressionTests(unittest.TestCase):
    def test_launcher_checksum_matches_prepared_procedure(self):
        import hashlib
        root = Path(__file__).parent
        digest = hashlib.sha256((root / "t24_manual_actor_discovery.py").read_bytes()).hexdigest()
        self.assertIn('expected = "' + digest + '"',
                      (root / "t24_manual_actor_discovery.txt").read_text())

    def test_every_snapshot_query_has_a_fixed_non_secret_stage(self):
        import ast
        procedure = Path(__file__).with_name("t24_manual_actor_discovery.py")
        tree = ast.parse(procedure.read_text())
        queries = [node for node in ast.walk(tree)
                   if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                   and node.func.attr == "query"]
        self.assertTrue(queries)
        for query in queries:
            stage = next(keyword.value for keyword in query.keywords if keyword.arg == "stage")
            self.assertIsInstance(stage, ast.Constant)
            self.assertRegex(stage.value, r"^[a-z_]+$")

    def test_trigger_state_uses_explicit_text_cast(self):
        self.assertIn("pg_get_triggerdef(t.oid)||':'||t.tgenabled::text", m.STRUCTURE_SQL)

    def test_activity_actor_matches_approved_migration_table_and_column(self):
        import ast
        migration = Path(__file__).parent / "backend/alembic/versions/0029_actividades_unidad.py"
        tree = ast.parse(migration.read_text())
        table = next(node for node in ast.walk(tree)
                     if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                     and node.func.attr == "create_table" and node.args
                     and isinstance(node.args[0], ast.Constant)
                     and node.args[0].value == "actividades_reportes")
        columns = {arg.args[0].value for arg in table.args[1:]
                   if isinstance(arg, ast.Call) and isinstance(arg.func, ast.Attribute)
                   and arg.func.attr == "Column" and isinstance(arg.args[0], ast.Constant)}
        self.assertIn("usuario", columns)
        self.assertIn((table.args[0].value, "usuario"), m.ACTOR_FIELDS)
        self.assertNotIn(("actividades", "usuario"), m.ACTOR_FIELDS)

    def test_retry_path_does_not_reuse_original_workspace(self):
        self.assertEqual(m.ROOT, Path("/var/lib/postgresql/t24-actor-discovery-v2"))
        self.assertNotEqual(m.ROOT, Path("/var/lib/postgresql/t24-actor-discovery"))


if __name__ == "__main__":
    unittest.main()
