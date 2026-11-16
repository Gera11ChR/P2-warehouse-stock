"""Offline verifier checks. No administrative entry point or PostgreSQL is executed.

python3 -B -m unittest discover -s backend/scripts -p test_t24_verify_backup_identity.py -v
"""

import ast
from contextlib import ExitStack, redirect_stdout
import copy
import io
import json
import os
from pathlib import Path
import re
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import t24_verify_backup_identity as sut


class VerifierTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(
            sut.subprocess, "run", side_effect=AssertionError("Real subprocess execution forbidden")
        ))
        self.stack.enter_context(patch.object(
            sut.subprocess, "Popen", side_effect=AssertionError("Real subprocess execution forbidden")
        ))
        root = self.stack.enter_context(tempfile.TemporaryDirectory(dir="/tmp/opencode"))
        self.root = Path(root)
        self.candidates = (self.root / "reported", self.root / "discovered")
        self.config = self.root / "config"
        self.config.mkdir()
        self.originals = (b"local all postgres peer\n", b"# original mappings\n")
        (self.config / "pg_hba.conf").write_bytes(sut.HBA_PREFIX + self.originals[0])
        (self.config / "pg_ident.conf").write_bytes(sut.IDENT_PREFIX + self.originals[1])
        for path in self.config.iterdir():
            path.chmod(0o640)
        self.stack.enter_context(patch.object(sut, "CONFIG", self.config))
        self.stack.enter_context(patch.object(sut, "CANDIDATES", self.candidates))
        self.metadata = {key: True for key in (
            "role_safe", "p2admin_safe", "database_owner_ok", "objects_safe",
            "other_source_objects_absent", "privileges_safe", "direct_grants_safe",
            "mapping_ok", "authentication_files_ok", "configuration_clean", "wildcard_listener",
        )}
        self.metadata.update(role_oid=41001, counts=[37, 19, 1, 57],
                             rules=copy.deepcopy(sut.EXPECTED_RULES), active_backup_sessions=0)
        self.calls = []
        self.acl = "a" * 32
        self.settings = "b" * 32

        def query(statement):
            self.calls.append(statement)
            if statement == sut.METADATA_SQL:
                return copy.deepcopy(self.metadata)
            if statement == sut.ACL_SQL:
                return self.acl
            if statement == sut.SETTINGS_SQL:
                return self.settings
            raise AssertionError("Unexpected SQL")

        self.fake_query = self.stack.enter_context(patch.object(sut, "query", side_effect=query))

    def snapshot(self, index=1, **updates):
        directory = self.candidates[index]
        directory.mkdir(mode=0o700)
        state = {
            "version": 2, "system_identifier": sut.SYSTEM_ID, "role_oid": 41001,
            "phase": "verified", "consumed": False, "verified": True,
            "final_nologin": True, "source_records_read": False, "rejected_connections": 9,
            "settings_fingerprint": "b" * 32, "existing_acl_fingerprint": "a" * 32,
            "original_sha256": [sut.hashlib.sha256(data).hexdigest() for data in self.originals],
        }
        state.update(updates)
        (directory / "state.json").write_text(json.dumps(state))
        (directory / "state.json").chmod(0o600)
        for name, data in zip(("pg_hba.conf", "pg_ident.conf"), self.originals):
            (directory / name).write_bytes(data)
            (directory / name).chmod(0o640)
        return directory

    def verify_output(self):
        output = io.StringIO()
        with redirect_stdout(output):
            sut.verify()
        return output.getvalue()

    def test_discovered_path_resolves_typo_by_cluster_and_oid_without_writes(self):
        directory = self.snapshot()
        before = {p: p.read_bytes() for p in directory.iterdir()}
        before.update({p: p.read_bytes() for p in self.config.iterdir()})
        output = self.verify_output()
        self.assertIn("PASS:", output)
        self.assertIn(str(directory), output)
        self.assertIn("Reported snapshot path:", output)
        self.assertIn("absent; discovered path reconciled", output)
        self.assertEqual(before, {p: p.read_bytes() for p in before})
        self.assertFalse(self.candidates[0].exists())

    def test_reported_path_is_selected_if_it_is_the_actual_match(self):
        directory = self.snapshot(0)
        self.assertIn(str(directory), self.verify_output())

    def test_missing_both_paths_stops_before_postgresql_query(self):
        with self.assertRaisesRegex(sut.Blocked, "Neither"):
            sut.verify()
        self.fake_query.assert_not_called()

    def test_duplicate_matching_snapshots_are_ambiguous(self):
        self.snapshot(0)
        self.snapshot(1)
        with self.assertRaisesRegex(sut.Blocked, "ambiguous"):
            sut.verify()

    def test_distinct_generations_select_only_current_role_oid(self):
        self.snapshot(0, role_oid=41000)
        current = self.snapshot(1)
        self.assertIn(str(current), self.verify_output())

    def test_mismatched_oid_or_cluster_is_blocked(self):
        for updates in ({"role_oid": 41002}, {"system_identifier": "different"}):
            with self.subTest(updates=updates):
                directory = self.snapshot(**updates)
                with self.assertRaisesRegex(sut.Blocked, "ambiguous"):
                    sut.verify()
                for path in directory.iterdir():
                    path.unlink()
                directory.rmdir()

    def test_incomplete_or_consumed_state_is_not_accepted(self):
        for updates in ({"phase": "verifying"}, {"consumed": True},
                        {"verified": False}, {"final_nologin": False},
                        {"source_records_read": True}, {"rejected_connections": 0}):
            with self.subTest(updates=updates):
                directory = self.snapshot(**updates)
                with self.assertRaisesRegex(sut.Blocked, "completed, unconsumed"):
                    sut.verify()
                for path in directory.iterdir():
                    path.unlink()
                directory.rmdir()

    def test_corrupt_original_authentication_snapshot_is_blocked(self):
        directory = self.snapshot()
        (directory / "pg_hba.conf").write_bytes(b"unexpected bytes")
        with self.assertRaisesRegex(sut.Blocked, "hashes"):
            sut.verify()

    def test_snapshot_directory_symlink_is_rejected(self):
        directory = self.snapshot()
        self.candidates[0].symlink_to(directory, target_is_directory=True)
        with self.assertRaisesRegex(sut.Blocked, "mode-0700"):
            sut.verify()

    def test_private_state_permissions_are_enforced(self):
        directory = self.snapshot()
        (directory / "state.json").chmod(0o644)
        with self.assertRaisesRegex(sut.Blocked, "permissions"):
            sut.verify()

    def test_original_authentication_bytes_must_be_preserved(self):
        self.snapshot()
        (self.config / "pg_hba.conf").write_bytes(sut.HBA_PREFIX + b"# unrelated edit\n")
        with self.assertRaisesRegex(sut.Blocked, "authentication bytes"):
            sut.verify()

    def test_acl_and_settings_digests_must_match(self):
        self.snapshot()
        for attribute in ("acl", "settings"):
            with self.subTest(attribute=attribute):
                original = getattr(self, attribute)
                setattr(self, attribute, "c" * 32)
                with self.assertRaisesRegex(sut.Blocked, "differ"):
                    sut.verify()
                setattr(self, attribute, original)

    def test_each_metadata_security_condition_fails_closed(self):
        self.snapshot()
        alternatives = {key: False for key in (
            "role_safe", "p2admin_safe", "database_owner_ok", "objects_safe",
            "other_source_objects_absent", "privileges_safe", "direct_grants_safe",
            "mapping_ok", "authentication_files_ok", "configuration_clean", "wildcard_listener",
        )}
        alternatives.update(counts=[36, 19, 1, 56], active_backup_sessions=1,
                            rules=list(reversed(sut.EXPECTED_RULES)), role_oid=None)
        for key, changed in alternatives.items():
            with self.subTest(key=key):
                original = self.metadata[key]
                self.metadata[key] = changed
                with self.assertRaises(sut.Blocked):
                    sut.verify()
                self.metadata[key] = original

    def test_role_generation_change_during_verification_is_blocked(self):
        self.snapshot()
        final = dict(self.metadata, role_oid=41002)
        self.fake_query.side_effect = [copy.deepcopy(self.metadata), self.acl, self.settings, final]
        with self.assertRaisesRegex(sut.Blocked, "generation changed"):
            sut.verify()

    def test_secret_like_unrecognized_state_fields_are_never_reported(self):
        self.snapshot(unrecognized_private_field="DO_NOT_DISCLOSE_SENTINEL")
        self.assertNotIn("DO_NOT_DISCLOSE_SENTINEL", self.verify_output())

class QueryAndStaticTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(
            sut.subprocess, "run", side_effect=AssertionError("Real subprocess execution forbidden")
        ))
        self.stack.enter_context(patch.object(
            sut.subprocess, "Popen", side_effect=AssertionError("Real subprocess execution forbidden")
        ))

    def test_psql_command_and_environment_are_pinned_and_read_only(self):
        with patch.object(sut.subprocess, "run", return_value=SimpleNamespace(
            returncode=0, stdout='{"ok":true}', stderr="")) as run:
            self.assertEqual(sut.query("SELECT jsonb_build_object('ok',true);"), {"ok": True})
        command = run.call_args.args[0]
        options = run.call_args.kwargs
        self.assertEqual(command[0], "/usr/lib/postgresql/18/bin/psql")
        self.assertEqual(command[command.index("-h") + 1], "/var/run/postgresql")
        self.assertEqual(command[command.index("-U") + 1], "postgres")
        self.assertEqual(command[command.index("-d") + 1], "p2")
        self.assertIn("-X", command)
        self.assertIn("-w", command)
        self.assertTrue(options["input"].startswith("\nBEGIN READ ONLY;"))
        self.assertTrue(options["input"].endswith("ROLLBACK;\n"))
        self.assertEqual(options["env"]["PGOPTIONS"], "-c default_transaction_read_only=on")
        self.assertEqual(options["env"]["PGAPPNAME"], "p2_backup_identity_prerequisite")
        self.assertNotIn("PGPASSWORD", options["env"])

    def test_raw_database_errors_and_invalid_output_are_suppressed(self):
        for result in (
            SimpleNamespace(returncode=3, stdout="", stderr="DO_NOT_DISCLOSE_SENTINEL"),
            SimpleNamespace(returncode=0, stdout="DO_NOT_DISCLOSE_SENTINEL", stderr=""),
        ):
            with self.subTest(returncode=result.returncode), \
                    patch.object(sut.subprocess, "run", return_value=result):
                with self.assertRaises(sut.Blocked) as caught:
                    sut.query("SELECT true;")
                self.assertNotIn("DO_NOT_DISCLOSE_SENTINEL", str(caught.exception))

    def test_static_no_filesystem_writes_or_admin_script_imports(self):
        source = Path(sut.__file__).read_text()
        tree = ast.parse(source)
        forbidden = {"write_text", "write_bytes", "chmod", "chown", "fchmod", "fchown",
                     "unlink", "rename", "replace", "mkdir", "makedirs", "mkstemp", "mkdtemp"}
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                self.assertNotIn(node.func.attr, forbidden)
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                self.assertNotIn("t24_backup_identity_prerequisite", ast.unparse(node))
        statements = "\n".join((sut.HEADER, sut.METADATA_SQL, sut.ACL_SQL, sut.SETTINGS_SQL))
        self.assertIsNone(re.search(r"(?im)^\s*(CREATE|ALTER|GRANT|REVOKE|DROP|INSERT|UPDATE|DELETE|COPY)\b", statements))
        self.assertNotIn("pg_reload_conf", statements)
        self.assertNotIn("rolpassword", statements)
        self.assertNotIn("pg_read_file", statements)
        self.assertIsNone(re.search(r"(?i)\bSELECT\s+\*", statements))


if __name__ == "__main__":
    unittest.main()
