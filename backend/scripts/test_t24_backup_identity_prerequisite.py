"""Offline safety/regression tests; never use backend's database test bootstrap.

Run from the repository root:
  python3 -B -m unittest discover -s backend/scripts \
    -p test_t24_backup_identity_prerequisite.py -v

All subprocess entry points are blocked unless explicitly replaced by a test fake.
Filesystem tests use disposable directories under /tmp/opencode, not PostgreSQL paths.
"""

from contextlib import ExitStack, redirect_stdout
import io
import json
import os
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import t24_backup_identity_prerequisite as sut


class OfflineCase(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(
            sut.subprocess, "run", side_effect=AssertionError("Real subprocess execution forbidden")
        ))
        self.stack.enter_context(patch.object(
            sut.subprocess, "Popen", side_effect=AssertionError("Real subprocess execution forbidden")
        ))


class ExistingSafetyTests(OfflineCase):
    """The 18 checks previously run inline, now retained as offline tests."""

    HBA = b"local all postgres peer\nhost template1 postgres 0.0.0.0/0 scram-sha-256\n"
    IDENT = b"# original mappings\n"

    def test_01_preserves_original_authentication_bytes(self):
        hba, ident = sut.expected_images(self.HBA, self.IDENT)
        self.assertEqual(hba, sut.HBA_PREFIX + self.HBA)
        self.assertEqual(ident, sut.IDENT_PREFIX + self.IDENT)

    def test_02_restrictions_precede_generic_rules(self):
        hba, _ = sut.expected_images(self.HBA, self.IDENT)
        self.assertEqual(hba.splitlines()[1:4], [
            b"local p2 p2_backup_ro peer map=p2_backup_local",
            b"local all p2_backup_ro reject",
            b"host all p2_backup_ro all reject",
        ])

    def test_03_rejects_existing_role_authentication(self):
        with self.assertRaises(RuntimeError):
            sut.expected_images(b"local p2 p2_backup_ro peer\n", self.IDENT)

    def test_04_rejects_existing_mapping(self):
        with self.assertRaises(RuntimeError):
            sut.expected_images(self.HBA, b"p2_backup_local other p2_backup_ro\n")

    def test_05_accepts_original_rollback_image(self):
        sut.require_owned_image(self.HBA, self.HBA, sut.HBA_PREFIX + self.HBA)

    def test_06_accepts_installed_rollback_image(self):
        image = sut.HBA_PREFIX + self.HBA
        sut.require_owned_image(image, self.HBA, image)

    def test_07_rejects_independent_authentication_edit(self):
        image = sut.HBA_PREFIX + self.HBA
        with self.assertRaises(RuntimeError):
            sut.require_owned_image(image + b"# independent edit\n", self.HBA, image)

    def test_08_quotes_identifiers(self):
        self.assertEqual(sut.identifier('a"b'), '"a""b"')

    def assert_value(self, text, expected):
        with patch.object(sut, "sql", return_value=text):
            self.assertEqual(sut.value("metadata"), expected)

    def test_09_boolean_true(self):
        self.assert_value("t", True)

    def test_10_boolean_false(self):
        self.assert_value("f", False)

    def test_11_json_array(self):
        self.assert_value("[1,2]", [1, 2])

    def test_12_json_object(self):
        self.assert_value('{"verified":true}', {"verified": True})

    def test_13_rejects_remote_connection(self):
        with self.assertRaises(RuntimeError):
            sut.execute("SELECT 1;", host="remote.example")

    def test_14_rejects_connection_string_database(self):
        with self.assertRaises(RuntimeError):
            sut.execute("SELECT 1;", database="host=remote.example")

    def test_15_rejects_connection_uri_database(self):
        with self.assertRaises(RuntimeError):
            sut.execute("SELECT 1;", database="postgresql://remote.example/p2")

    def test_16_rejects_backup_write_transaction(self):
        with self.assertRaises(RuntimeError):
            sut.execute("SELECT 1;", write=True, user=sut.ROLE)

    def test_17_backup_connections_are_read_only(self):
        with patch.object(sut.subprocess, "run", return_value=SimpleNamespace(returncode=0)) as run:
            sut.execute("SELECT current_user;", user=sut.ROLE)
        options = run.call_args.kwargs
        self.assertIn("BEGIN READ ONLY;", options["input"])
        self.assertTrue(options["input"].endswith("ROLLBACK;"))
        self.assertEqual(options["env"]["PGOPTIONS"], "-c default_transaction_read_only=on")
        self.assertNotIn("PGPASSWORD", options["env"])

    def test_18_admin_mutations_use_explicit_transaction(self):
        with patch.object(sut.subprocess, "run", return_value=SimpleNamespace(returncode=0)) as run:
            sut.execute("ALTER ROLE p2_backup_ro NOLOGIN;", write=True)
        self.assertIn("BEGIN READ WRITE;", run.call_args.kwargs["input"])
        self.assertTrue(run.call_args.kwargs["input"].endswith("COMMIT;"))


class DurableStateTests(OfflineCase):
    def setUp(self):
        super().setUp()
        directory = self.stack.enter_context(tempfile.TemporaryDirectory(dir="/tmp/opencode"))
        self.directory = Path(directory)

    def test_failed_replace_preserves_previous_valid_state(self):
        original = {"phase": "create_pending", "role_oid": None}
        sut.save_state(self.directory, original)
        with patch.object(sut.os, "replace", side_effect=OSError("injected replace failure")):
            with self.assertRaises(OSError):
                sut.save_state(self.directory, {"phase": "role_created", "role_oid": 41001})
        self.assertEqual(json.loads((self.directory / "state.json").read_text()), original)
        self.assertEqual(sorted(p.name for p in self.directory.iterdir()), ["state.json"])

    def test_file_fsync_precedes_replace_and_directory_fsync_follows(self):
        events = []
        real_sync, real_replace = os.fsync, os.replace

        def sync(descriptor):
            events.append("directory_sync" if stat.S_ISDIR(os.fstat(descriptor).st_mode) else "file_sync")
            return real_sync(descriptor)

        def replace(source, target):
            events.append("replace")
            self.assertEqual(json.loads(Path(source).read_text()), {"phase": "prepared"})
            return real_replace(source, target)

        with patch.object(sut.os, "fsync", side_effect=sync), \
                patch.object(sut.os, "replace", side_effect=replace):
            sut.save_state(self.directory, {"phase": "prepared"})
        self.assertEqual(events, ["file_sync", "replace", "directory_sync"])
        self.assertEqual(stat.S_IMODE((self.directory / "state.json").stat().st_mode), 0o600)

    def test_failed_file_fsync_does_not_replace_state(self):
        sut.save_state(self.directory, {"phase": "prepared"})
        with patch.object(sut.os, "fsync", side_effect=OSError("injected fsync failure")), \
                patch.object(sut.os, "replace") as replace:
            with self.assertRaises(OSError):
                sut.save_state(self.directory, {"phase": "create_pending"})
        replace.assert_not_called()
        self.assertEqual(json.loads((self.directory / "state.json").read_text()), {"phase": "prepared"})

    def test_directory_fsync_failure_retains_complete_replacement(self):
        sut.save_state(self.directory, {"phase": "prepared"})
        with patch.object(sut, "fsync_directory", side_effect=OSError("injected directory sync failure")):
            with self.assertRaises(OSError):
                sut.save_state(self.directory, {"phase": "create_pending"})
        self.assertEqual(json.loads((self.directory / "state.json").read_text()), {"phase": "create_pending"})

    def test_phase_is_not_advanced_in_memory_when_persistence_fails(self):
        state = {"phase": "create_pending", "role_oid": None}
        with patch.object(sut, "save_state", side_effect=OSError("injected journal failure")):
            with self.assertRaises(OSError):
                sut.transition(self.directory, state, "role_created", role_oid=41001)
        self.assertEqual(state, {"phase": "create_pending", "role_oid": None})

    def test_invalid_json_requires_explicit_recovery(self):
        (self.directory / "state.json").write_text('{"phase":')
        with self.assertRaisesRegex(RuntimeError, "explicit operator recovery"):
            sut.load_state(self.directory)


class ConfigurationGuardTests(OfflineCase):
    def test_pending_configuration_is_rejected_before_fingerprint(self):
        with patch.object(sut, "value", return_value=False), \
                patch.object(sut, "settings_fingerprint") as fingerprint:
            with self.assertRaisesRegex(RuntimeError, "pending"):
                sut.guard_configuration("original")
        fingerprint.assert_not_called()

    def test_effective_configuration_mismatch_is_rejected(self):
        with patch.object(sut, "value", return_value=True), \
                patch.object(sut, "settings_fingerprint", return_value="changed"):
            with self.assertRaisesRegex(RuntimeError, "before changes/reload"):
                sut.guard_configuration("original")

    def test_safe_configuration_is_accepted(self):
        with patch.object(sut, "value", return_value=True), \
                patch.object(sut, "settings_fingerprint", return_value="original"):
            sut.guard_configuration("original")

    def test_reload_guard_precedes_reload_signal(self):
        with patch.object(sut, "guard_configuration", side_effect=RuntimeError("pending")), \
                patch.object(sut, "sql") as sql:
            with self.assertRaisesRegex(RuntimeError, "pending"):
                sut.reload_auth("original")
        sql.assert_not_called()


class RecoveryTests(OfflineCase):
    """Exercise real journaling/file transitions with a fake metadata/SQL backend."""

    def setUp(self):
        super().setUp()
        root = self.stack.enter_context(tempfile.TemporaryDirectory(dir="/tmp/opencode"))
        self.root = Path(root)
        self.directory = self.root / "snapshot"
        self.directory.mkdir(mode=0o700)
        self.config = self.root / "config"
        self.config.mkdir()
        self.originals = (b"local all postgres peer\n", b"# original identity mappings\n")
        for name, original in zip(("pg_hba.conf", "pg_ident.conf"), self.originals):
            (self.directory / name).write_bytes(original)
        self.images = sut.expected_images(*self.originals)
        self.write_images(self.images)
        self.current_oid = 41001
        self.login = False
        self.writes = []
        self.creation_outcome = "acknowledged"
        self.drop_ack_failure = False
        self.stack.enter_context(patch.object(sut, "CONFIG", self.config))
        self.target = self.stack.enter_context(patch.object(sut, "check_target"))
        self.guard = self.stack.enter_context(patch.object(sut, "guard_configuration"))
        self.reload = self.stack.enter_context(patch.object(sut, "reload_auth"))
        self.stack.enter_context(patch.object(sut, "auth_valid", return_value=True))
        self.stack.enter_context(patch.object(sut, "settings_fingerprint", return_value="settings0"))
        self.stack.enter_context(patch.object(sut, "existing_acl_fingerprint", return_value="acl0"))
        self.stack.enter_context(patch.object(sut, "current_role_oid", side_effect=lambda: self.current_oid))
        self.stack.enter_context(patch.object(sut, "sql", side_effect=self.fake_sql))
        self.stack.enter_context(redirect_stdout(io.StringIO()))
        self.write_state()

    def write_images(self, images):
        for name, image in zip(("pg_hba.conf", "pg_ident.conf"), images):
            (self.config / name).write_bytes(image)

    def read_images(self):
        return tuple((self.config / name).read_bytes() for name in ("pg_hba.conf", "pg_ident.conf"))

    def write_state(self, **updates):
        state = {
            "version": sut.STATE_VERSION, "system_identifier": sut.SYSTEM_ID,
            "phase": "verified", "consumed": False, "role_oid": 41001,
            "settings_fingerprint": "settings0", "existing_acl_fingerprint": "acl0",
            "original_sha256": [sut.hashlib.sha256(image).hexdigest() for image in self.originals],
        }
        state.update(updates)
        sut.save_state(self.directory, state)
        return state

    def state(self):
        return json.loads((self.directory / "state.json").read_text())

    def fake_sql(self, statement, *, write=False):
        if write:
            self.writes.append(statement)
            if "CREATE ROLE" in statement:
                self.assertEqual(self.state()["phase"], "create_pending")
                self.assertIsNone(self.state()["role_oid"])
                if self.creation_outcome == "before_commit":
                    raise RuntimeError("creation failed before commit")
                self.current_oid = 41001
                self.login = False
                if self.creation_outcome == "ambiguous_commit":
                    raise RuntimeError("creation commit acknowledgement lost")
                return "41001"
            self.assertIn(f"AND oid={self.current_oid}::oid", statement)
            if "ALTER ROLE p2_backup_ro LOGIN;" in statement:
                self.login = True
            if "ALTER ROLE p2_backup_ro NOLOGIN;" in statement:
                self.login = False
            if "DROP ROLE" in statement:
                self.assertEqual(self.state()["phase"], "drop_pending")
                self.current_oid = None
                if self.drop_ack_failure:
                    raise RuntimeError("drop commit acknowledgement lost")
            return "1"
        if "SELECT NOT rolcanlogin" in statement:
            return "f" if self.login else "t"
        if "SELECT count(*) FROM pg_stat_activity" in statement:
            return "0"
        raise AssertionError("Unexpected metadata SQL in fake backend: " + statement)

    def prepare_apply(self):
        self.current_oid = None
        self.write_images(self.originals)
        objects = [
            {"name": f"{kind}_{number}", "kind": kind, "owner": "p2admin",
             "rls": False, "forced_rls": False}
            for kind, count in (("r", 37), ("S", 19), ("v", 1))
            for number in range(count)
        ]
        self.stack.enter_context(patch.object(sut, "catalog", return_value=objects))
        self.stack.enter_context(patch.object(sut, "value", return_value=True))
        self.stack.enter_context(patch.object(sut, "verify_privileges"))
        self.stack.enter_context(patch.object(sut, "check_auth_prefix"))
        self.authentication = self.stack.enter_context(
            patch.object(sut, "verify_authentication", return_value=9)
        )
        self.stack.enter_context(patch.object(sut.tempfile, "mkdtemp", return_value=str(self.directory)))

    def assert_untouched(self, before_state, before_images):
        self.assertEqual(self.state(), before_state)
        self.assertEqual(self.read_images(), before_images)
        self.assertEqual(self.writes, [])
        self.reload.assert_not_called()

    def test_stale_role_oid_is_rejected_before_any_changes(self):
        before_state, before_images = self.state(), self.read_images()
        self.current_oid = 41002
        with self.assertRaisesRegex(RuntimeError, "OID mismatch"):
            sut.rollback(self.directory)
        self.assert_untouched(before_state, before_images)
        self.guard.assert_not_called()

    def test_consumed_snapshot_cannot_touch_a_later_role(self):
        self.write_state(phase="rolled_back", consumed=True)
        self.current_oid = 41002
        before_state, before_images = self.state(), self.read_images()
        with self.assertRaisesRegex(RuntimeError, "consumed"):
            sut.rollback(self.directory)
        self.assert_untouched(before_state, before_images)
        self.target.assert_not_called()

    def test_successful_rollback_is_consumed_and_cannot_be_reused(self):
        sut.rollback(self.directory)
        self.assertIsNone(self.current_oid)
        self.assertEqual(self.read_images(), self.originals)
        self.assertTrue(self.state()["consumed"])
        self.assertEqual(self.state()["phase"], "rolled_back")
        self.assertEqual(self.state()["role_oid"], 41001)
        self.current_oid = 41002
        self.writes.clear()
        self.reload.reset_mock()
        before = self.state()
        with self.assertRaisesRegex(RuntimeError, "consumed"):
            sut.rollback(self.directory)
        self.assert_untouched(before, self.originals)

    def test_create_pending_without_committed_role_is_safely_consumed(self):
        self.write_state(phase="create_pending", role_oid=None)
        self.current_oid = None
        self.write_images(self.originals)
        sut.rollback(self.directory)
        self.assertTrue(self.state()["consumed"])
        self.assertEqual(self.writes, [])
        self.reload.assert_not_called()

    def test_ambiguous_creation_with_existing_role_requires_operator_recovery(self):
        self.write_state(phase="create_pending", role_oid=None)
        self.write_images(self.originals)
        before_state, before_images = self.state(), self.read_images()
        with self.assertRaisesRegex(RuntimeError, "ambiguous"):
            sut.rollback(self.directory)
        self.assert_untouched(before_state, before_images)

    def test_unexpected_disappearance_before_drop_is_rejected(self):
        self.current_oid = None
        before_state, before_images = self.state(), self.read_images()
        with self.assertRaisesRegex(RuntimeError, "unexpected disappearance"):
            sut.rollback(self.directory)
        self.assert_untouched(before_state, before_images)

    def test_partial_authentication_install_is_recovered(self):
        self.write_state(phase="auth_installing")
        self.write_images((self.images[0], self.originals[1]))
        sut.rollback(self.directory)
        self.assertEqual(self.read_images(), self.originals)
        self.assertTrue(self.state()["consumed"])

    def test_interrupted_drop_commit_is_reconciled_without_more_mutations(self):
        self.drop_ack_failure = True
        with self.assertRaisesRegex(RuntimeError, "drop commit acknowledgement lost"):
            sut.rollback(self.directory)
        self.assertIsNone(self.current_oid)
        self.assertEqual(self.state()["phase"], "drop_pending")
        self.assertEqual(self.read_images(), self.originals)
        self.writes.clear()
        self.reload.reset_mock()
        sut.rollback(self.directory)
        self.assertTrue(self.state()["consumed"])
        self.assertEqual(self.writes, [])
        self.reload.assert_not_called()

    def test_interrupted_drop_cannot_match_a_later_generation(self):
        self.write_state(phase="drop_pending")
        self.current_oid = 41002
        before_state, before_images = self.state(), self.read_images()
        with self.assertRaisesRegex(RuntimeError, "OID mismatch"):
            sut.rollback(self.directory)
        self.assert_untouched(before_state, before_images)

    def test_role_dropped_phase_rejects_any_new_role(self):
        self.write_state(phase="role_dropped")
        before_state, before_images = self.state(), self.read_images()
        with self.assertRaisesRegex(RuntimeError, "later role generation"):
            sut.rollback(self.directory)
        self.assert_untouched(before_state, before_images)

    def test_pending_configuration_blocks_before_state_or_file_changes(self):
        self.guard.side_effect = RuntimeError("unrelated configuration pending")
        before_state, before_images = self.state(), self.read_images()
        with patch.object(sut, "replace_preserving") as replace:
            with self.assertRaisesRegex(RuntimeError, "pending"):
                sut.rollback(self.directory)
        replace.assert_not_called()
        self.assert_untouched(before_state, before_images)

    def test_post_reload_setting_verification_is_preserved(self):
        sut.settings_fingerprint.return_value = "changed_after_reload"
        with self.assertRaisesRegex(RuntimeError, "settings differ"):
            sut.rollback(self.directory)
        self.reload.assert_called_once_with("settings0")
        self.assertFalse(self.login)
        self.assertEqual(self.current_oid, 41001)
        self.assertFalse(any("DROP ROLE" in statement for statement in self.writes))

    def test_unbound_modified_authentication_requires_explicit_recovery(self):
        self.write_state(phase="create_pending", role_oid=None)
        self.current_oid = None
        before_state, before_images = self.state(), self.read_images()
        with self.assertRaisesRegex(RuntimeError, "explicit operator recovery"):
            sut.rollback(self.directory)
        self.assert_untouched(before_state, before_images)

    def test_role_bound_sql_rejects_a_different_oid(self):
        self.current_oid = 41002
        with self.assertRaisesRegex(RuntimeError, "OID mismatch"):
            sut.bound_role_sql("ALTER ROLE p2_backup_ro NOLOGIN;", 41001)
        self.assertEqual(self.writes, [])

    def test_role_bound_sql_checks_oid_inside_mutation_transaction(self):
        sut.bound_role_sql("ALTER ROLE p2_backup_ro NOLOGIN;", 41001)
        statement = self.writes[0]
        self.assertLess(statement.index("AND oid=41001::oid"), statement.index("ALTER ROLE"))

    def test_creation_failure_before_commit_leaves_recoverable_pending_state(self):
        self.prepare_apply()
        self.creation_outcome = "before_commit"
        with self.assertRaisesRegex(RuntimeError, "before commit"):
            sut.apply()
        self.assertEqual(self.state()["phase"], "create_pending")
        self.assertIsNone(self.state()["role_oid"])
        self.assertEqual(self.read_images(), self.originals)
        self.writes.clear()
        sut.rollback(self.directory)
        self.assertTrue(self.state()["consumed"])
        self.assertEqual(self.writes, [])

    def test_creation_commit_ack_loss_never_adopts_role_by_name(self):
        self.prepare_apply()
        self.creation_outcome = "ambiguous_commit"
        with self.assertRaisesRegex(RuntimeError, "acknowledgement lost"):
            sut.apply()
        self.assertFalse(self.login)
        self.assertIsNone(self.state()["role_oid"])
        self.assertEqual(self.state()["phase"], "create_pending")
        self.writes.clear()
        with self.assertRaisesRegex(RuntimeError, "ambiguous"):
            sut.rollback(self.directory)
        self.assertEqual(self.writes, [])

    def test_acknowledged_oid_persistence_failure_does_not_guess_on_recovery(self):
        self.prepare_apply()
        original = sut.save_state

        def save(directory, state):
            if state["phase"] == "role_created":
                raise OSError("injected OID journal failure")
            return original(directory, state)

        with patch.object(sut, "save_state", side_effect=save):
            with self.assertRaisesRegex(OSError, "OID journal failure"):
                sut.apply()
        self.assertFalse(self.login)
        self.assertIsNone(self.state()["role_oid"])
        self.assertTrue(any("NOLOGIN" in statement and "oid=41001::oid" in statement
                            for statement in self.writes))
        self.writes.clear()
        with self.assertRaisesRegex(RuntimeError, "ambiguous"):
            sut.rollback(self.directory)
        self.assertEqual(self.writes, [])

    def test_successful_apply_saves_oid_and_final_nologin(self):
        self.prepare_apply()
        sut.apply()
        self.assertEqual(self.state()["role_oid"], 41001)
        self.assertEqual(self.state()["phase"], "verified")
        self.assertFalse(self.state()["consumed"])
        self.assertTrue(self.state()["final_nologin"])
        self.assertFalse(self.login)
        self.assertEqual(self.read_images(), self.images)

    def test_authentication_failure_returns_bound_role_to_nologin(self):
        self.prepare_apply()

        def fail_authentication():
            self.assertTrue(self.login)
            self.assertEqual(self.state()["phase"], "verifying")
            raise RuntimeError("injected authentication failure")

        self.authentication.side_effect = fail_authentication
        with self.assertRaisesRegex(RuntimeError, "authentication failure"):
            sut.apply()
        self.assertFalse(self.login)
        self.assertEqual(self.state()["role_oid"], 41001)
        self.assertEqual(self.state()["phase"], "verifying")

    def test_apply_refuses_an_existing_role(self):
        before_state, before_images = self.state(), self.read_images()
        with self.assertRaisesRegex(RuntimeError, "already exists"):
            sut.apply()
        self.assert_untouched(before_state, before_images)

    def test_legacy_state_is_not_migrated_or_applied(self):
        sut.save_state(self.directory, {"system_identifier": sut.SYSTEM_ID, "created": True})
        before_state, before_images = self.state(), self.read_images()
        with self.assertRaisesRegex(RuntimeError, "legacy"):
            sut.rollback(self.directory)
        self.assert_untouched(before_state, before_images)
        self.target.assert_not_called()


if __name__ == "__main__":
    unittest.main()
