"""Offline synthetic-artifact tests. Never reads a PostgreSQL workspace."""

import ast
import contextlib
import copy
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import patch


HERE = Path(__file__).parent
SPEC = importlib.util.spec_from_file_location("diagnostic", HERE / "t24_v2_integrity_diagnostic.py")
m = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(m)


def baseline():
    columns = []
    for table in ("auditoria_eventos", "equipos_integrantes"):
        columns.append({
            "table_schema": "public", "table_name": table, "column_name": "id",
            "ordinal_position": 1, "data_type": "integer", "udt_schema": "pg_catalog",
            "udt_name": "int4", "is_nullable": "NO", "character_maximum_length": None,
            "numeric_precision": 32, "numeric_scale": 0, "datetime_precision": None,
            "is_identity": "NO", "is_generated": "NEVER", "default_sha256": "a" * 64,
        })
    return {
        "tables": ["auditoria_eventos", "equipos_integrantes"], "columns": columns,
        "structure": [{"kind": "constraint", "name": "public.auditoria_eventos.pk_audit", "hash": "b" * 64},
                      {"kind": "index", "name": "public.ix_equipo", "hash": "c" * 64}],
        "rows": {"auditoria_eventos": {"count": 3, "sha256": "d" * 64},
                 "equipos_integrantes": {"count": 2, "sha256": "e" * 64}},
    }


def evidence():
    return {"status": "BLOCKED", "failure": m.MISMATCH, "backup_role_oid": 6686892,
            "source_system_identifier": "7675862123398147199", "snapshot_id": "not-printed",
            "source_final": {"role_nologin": True, "identity_ok": True, "backup_sessions": 0},
            "isolated_cluster_stopped": True, "cleanup_errors": []}


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        self.source = baseline()
        self.restored = copy.deepcopy(self.source)

    def compare(self):
        return m.compare_baselines(self.source, self.restored)

    def test_equal_baselines_do_not_claim_the_recorded_failure_is_corruption(self):
        result = self.compare()
        self.assertTrue(result["baseline_equal"])
        self.assertEqual(result["classifications"], ["baselines_equal_in_saved_artifacts"])

    def test_table_column_and_structure_order_only_is_identified(self):
        for field in ("tables", "columns", "structure"):
            self.restored[field].reverse()
        result = self.compare()
        self.assertFalse(result["baseline_equal"])
        self.assertEqual(result["classifications"], ["list_order_only_mismatch"])
        self.assertTrue(result["columns"]["list_order_only_difference"])
        self.assertTrue(result["structure"]["list_order_only_difference"])

    def test_default_difference_is_reported_without_expression_or_hash_values(self):
        self.restored["columns"][0]["default_sha256"] = "f" * 64
        result = self.compare()
        self.assertEqual(result["columns"]["changed"][0]["changed_fields"], ["default_sha256"])
        self.assertTrue(result["rows"]["all_recorded_row_hashes_equal"])
        self.assertIn("metadata_only_mismatch_with_equal_recorded_row_counts_and_hashes", result["classifications"])
        self.assertNotIn("f" * 64, json.dumps(result))

    def test_type_values_are_not_echoed_even_when_they_contain_secret_like_text(self):
        self.restored["columns"][0]["data_type"] = "PRIVATE_TYPE_OR_VALUE"
        result = self.compare()
        self.assertIn("data_type", result["columns"]["changed"][0]["changed_fields"])
        self.assertNotIn("PRIVATE_TYPE_OR_VALUE", json.dumps(result))

    def test_constraint_and_index_hash_differences_are_named_not_dumped(self):
        for item in self.restored["structure"]:
            item["hash"] = "f" * 64
        changed = self.compare()["structure"]["changed"]
        self.assertEqual({item["kind"] for item in changed}, {"constraint", "index"})
        self.assertTrue(all(item["fingerprint_equal"] is False for item in changed))
        self.assertNotIn("f" * 64, json.dumps(changed))

    def test_equal_definition_fingerprint_with_different_names_is_not_assumed_a_rename(self):
        self.restored["structure"][0]["name"] = "public.auditoria_eventos.pk_restored"
        structure = self.compare()["structure"]
        self.assertEqual(len(structure["missing_from_restored"]), 1)
        self.assertEqual(len(structure["unexpected_in_restored"]), 1)
        self.assertTrue(structure["unmatched_names_with_equal_fingerprints"][0]["fingerprint_equal"])
        self.assertNotIn("b" * 64, json.dumps(structure))

    def test_null_structural_fingerprint_is_explicit(self):
        self.source["structure"][0]["hash"] = None
        result = self.compare()["structure"]
        self.assertTrue(result["changed"][0]["source_fingerprint_is_null"])
        self.assertEqual(result["null_fingerprints"]["source"][0]["kind"], "constraint")

    def test_count_difference_reports_only_table_and_counts(self):
        self.restored["rows"]["auditoria_eventos"]["count"] = 4
        result = self.compare()
        self.assertEqual(result["rows"]["row_count_differences"], [
            {"table": "auditoria_eventos", "source_count": 3, "restored_count": 4}])
        self.assertIn("row_count_difference", result["classifications"])

    def test_hash_difference_does_not_claim_corruption_or_serialization_as_cause(self):
        self.restored["rows"]["auditoria_eventos"]["sha256"] = "f" * 64
        result = self.compare()
        self.assertEqual(result["rows"]["row_hash_differences"], [
            {"table": "auditoria_eventos", "fingerprint_equal": False, "row_counts_equal": True}])
        self.assertIn("row_fingerprint_difference_cause_not_established", result["classifications"])

    def test_missing_table_and_missing_row_entry_are_distinguished(self):
        self.restored["tables"].remove("auditoria_eventos")
        self.restored["rows"].pop("auditoria_eventos")
        result = self.compare()
        self.assertEqual(result["tables"]["source_count"], 2)
        self.assertEqual(result["tables"]["restored_count"], 1)
        self.assertEqual(result["tables"]["missing_from_restored"], ["auditoria_eventos"])
        self.assertEqual(result["rows"]["missing_from_restored"], ["auditoria_eventos"])

    def test_internal_manifest_inconsistency_is_reported(self):
        self.restored["rows"].pop("auditoria_eventos")
        result = self.compare()
        self.assertEqual(result["rows"]["manifest_consistency"]["restored"]["tables_without_row_entries"],
                         ["auditoria_eventos"])
        self.assertFalse(result["rows"]["all_recorded_row_hashes_equal"])

    def test_ownership_acl_and_snapshot_limitations_are_explicit(self):
        limits = self.compare()["interpretation_limits"]
        self.assertIn("not_recorded", limits["ownership_and_acls"])
        self.assertEqual(limits["reviewed_restore_flags"], ["--no-owner", "--no-privileges"])
        self.assertFalse(limits["json_whitespace_or_object_key_order_causes_comparison_failure"])
        self.assertIn("does not replay", limits["snapshot_logic"])


class EvidenceTests(unittest.TestCase):
    def test_recorded_state_and_inferred_comparison_stage_are_separated(self):
        result = m.evidence_summary(evidence())
        self.assertIsNone(result["snapshot_diagnostic"])
        self.assertEqual(result["stage_inferred_from_recorded_failure"], "post_restore_baseline_comparison")
        self.assertTrue(result["final_nologin_recorded"])
        self.assertTrue(result["isolated_cluster_stopped_recorded"])
        self.assertEqual(result["cleanup_error_count"], 0)
        self.assertTrue(result["state_is_recorded_not_live_verified"])

    def test_secret_fields_raw_failures_and_context_are_not_echoed(self):
        value = evidence()
        value.update({"failure": "ERROR: password=PRIVATE_PASSWORD", "actor": "PRIVATE_ACTOR",
                      "totp_secret": "PRIVATE_TOTP", "password_hash": "PRIVATE_HASH",
                      "cleanup_errors": ["PRIVATE_CLEANUP_DETAIL"],
                      "snapshot_diagnostic": {"stage": "source.privateactor", "sqlstate": "PRIVATE_STATE",
                                              "process_exit_classification": "PRIVATE_EXIT", "context": "PRIVATE_CONTEXT"}})
        result = m.evidence_summary(value)
        self.assertNotIn("PRIVATE", json.dumps(result))
        self.assertNotIn("privateactor", json.dumps(result))
        self.assertIsNone(result["snapshot_diagnostic"]["stage"])
        self.assertIsNone(result["snapshot_diagnostic"]["sqlstate"])

    def test_known_cleanup_error_is_classified(self):
        value = evidence()
        value["cleanup_errors"] = ["Isolated cluster stop unconfirmed; owner intervention required."]
        result = m.evidence_summary(value)
        self.assertEqual(result["cleanup_classifications"], ["cluster_stop_unconfirmed"])

    def test_absent_cleanup_confirmation_is_not_reported_as_success(self):
        value = evidence()
        value.pop("isolated_cluster_stopped")
        value.pop("source_final")
        result = m.evidence_summary(value)
        self.assertIsNone(result["isolated_cluster_stopped_recorded"])
        self.assertIsNone(result["final_nologin_recorded"])


class FileInspectionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir="/tmp/opencode")
        self.root = Path(self.temp.name)
        self.root.chmod(0o700)
        for filename, value in (("source_baseline.json", baseline()), ("restored_baseline.json", baseline()),
                                ("execution_evidence.json", evidence())):
            self.write(filename, value)

    def tearDown(self):
        self.temp.cleanup()

    def write(self, filename, value):
        path = self.root / filename
        path.write_text(json.dumps(value))
        path.chmod(0o600)

    def inspect(self):
        return m.inspect_workspace(self.root, os.geteuid())

    def test_only_three_json_artifacts_are_opened_and_nothing_is_modified(self):
        (self.root / "actor_inventory.json").write_text("PRIVATE_ACTOR")
        (self.root / "p2.dump").write_text("PRIVATE_OPERATIONAL_RECORD")
        before = {p.name: (p.read_bytes(), p.stat().st_mtime_ns, p.stat().st_mode) for p in self.root.iterdir()}
        with patch.object(m, "read_json", wraps=m.read_json) as reader:
            result = self.inspect()
        after = {p.name: (p.read_bytes(), p.stat().st_mtime_ns, p.stat().st_mode) for p in self.root.iterdir()}
        self.assertEqual(before, after)
        self.assertEqual([call.args[1] for call in reader.call_args_list],
                         ["execution_evidence.json", "source_baseline.json", "restored_baseline.json"])
        self.assertNotIn("PRIVATE", json.dumps(result))
        self.assertTrue(result["comparison"]["baseline_equal"])
        self.assertIn("not_reproduced", result["artifact_reconciliation"])

    def test_json_formatting_and_object_key_order_do_not_create_a_false_mismatch(self):
        path = self.root / "restored_baseline.json"
        path.write_text(json.dumps(baseline(), indent=4, sort_keys=True))
        self.assertTrue(self.inspect()["comparison"]["baseline_equal"])

    def test_missing_baseline_produces_incomplete_diagnosis(self):
        (self.root / "restored_baseline.json").unlink()
        result = self.inspect()
        self.assertEqual(result["diagnostic_status"], "INCOMPLETE")
        self.assertNotIn("comparison", result)

    def test_missing_evidence_is_not_a_verified_cleanup_state(self):
        (self.root / "execution_evidence.json").unlink()
        result = self.inspect()
        self.assertEqual(result["diagnostic_status"], "INCOMPLETE")
        self.assertNotIn("execution_evidence", result)

    def test_evidence_symlink_is_not_followed(self):
        path = self.root / "execution_evidence.json"
        path.unlink()
        secret = self.root / "private"
        secret.write_text("PRIVATE_SYMLINK_TARGET")
        path.symlink_to(secret)
        result = self.inspect()
        self.assertEqual(result["diagnostic_status"], "BLOCKED")
        self.assertNotIn("PRIVATE", json.dumps(result))

    def test_broad_file_permissions_are_rejected(self):
        (self.root / "source_baseline.json").chmod(0o644)
        self.assertEqual(self.inspect()["diagnostic_status"], "BLOCKED")

    def test_wrong_workspace_permissions_are_rejected(self):
        self.root.chmod(0o755)
        with self.assertRaises(m.InvalidArtifact):
            self.inspect()

    def test_wrong_owner_is_rejected(self):
        with self.assertRaises(m.InvalidArtifact):
            m.inspect_workspace(self.root, os.geteuid() + 1)

    def test_oversize_artifact_is_not_parsed(self):
        with (self.root / "source_baseline.json").open("r+b") as stream:
            stream.truncate(16777217)
        self.assertEqual(self.inspect()["diagnostic_status"], "BLOCKED")

    def test_invalid_json_does_not_expose_parser_error_details(self):
        (self.root / "source_baseline.json").write_text('{"PRIVATE_JSON_ERROR":')
        result = self.inspect()
        self.assertEqual(result["diagnostic_status"], "BLOCKED")
        self.assertNotIn("PRIVATE", json.dumps(result))

    def test_unexpected_baseline_payload_is_rejected_without_echoing_it(self):
        value = baseline()
        value["rows"]["auditoria_eventos"]["actor"] = "PRIVATE_ACTOR"
        self.write("source_baseline.json", value)
        result = self.inspect()
        self.assertEqual(result["diagnostic_status"], "BLOCKED")
        self.assertNotIn("PRIVATE", json.dumps(result))

    def test_main_does_not_print_raw_failure_values(self):
        output = io.StringIO()
        value = evidence()
        value["failure"] = "PRIVATE_RAW_DATABASE_ERROR"
        self.write("execution_evidence.json", value)
        with patch.object(m, "ROOT", self.root), patch.object(m.pwd, "getpwuid", return_value=types.SimpleNamespace(pw_name="postgres")):
            with contextlib.redirect_stdout(output):
                self.assertEqual(m.main(), 0)
        self.assertNotIn("PRIVATE", output.getvalue())


class StaticTests(unittest.TestCase):
    def test_diagnostic_has_no_subprocess_database_or_network_imports(self):
        tree = ast.parse((HERE / "t24_v2_integrity_diagnostic.py").read_text())
        imports = {alias.name.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
        self.assertTrue(imports <= {"json", "os", "pwd", "re", "stat"})
        self.assertNotIn("O_WRONLY", (HERE / "t24_v2_integrity_diagnostic.py").read_text())
        self.assertNotIn("O_CREAT", (HERE / "t24_v2_integrity_diagnostic.py").read_text())

    def test_launcher_hash_matches_diagnostic(self):
        digest = hashlib.sha256((HERE / "t24_v2_integrity_diagnostic.py").read_bytes()).hexdigest()
        self.assertIn('expected = "' + digest + '"', (HERE / "t24_v2_integrity_diagnostic.sh").read_text())


if __name__ == "__main__":
    unittest.main()
