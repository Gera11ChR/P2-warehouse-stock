"""File-only owner-run comparison of existing T24 v2 evidence. No database access."""

import json
import os
from pathlib import Path
import pwd
import re
import stat


ROOT = Path("/var/lib/postgresql/t24-actor-discovery-v2")
BASELINES = ("source_baseline.json", "restored_baseline.json")
ARTIFACTS = ("execution_evidence.json", *BASELINES, "p2.dump", "data", "socket",
             "postgres.log", "actor_inventory.json")
MISMATCH = "Restored schema/count/row-hash baseline differs from source snapshot."
COLUMN_FIELDS = {
    "table_schema", "table_name", "column_name", "ordinal_position", "data_type",
    "udt_schema", "udt_name", "is_nullable", "character_maximum_length",
    "numeric_precision", "numeric_scale", "datetime_precision", "is_identity",
    "is_generated", "default_sha256",
}
KINDS = {"constraint", "index", "trigger", "view"}
CLEANUP_CLASSES = {
    "NOLOGIN cleanup unconfirmed; owner intervention required.": "nologin_unconfirmed",
    "Snapshot connection cleanup unconfirmed.": "snapshot_cleanup_unconfirmed",
    "Isolated cluster stop unconfirmed; owner intervention required.": "cluster_stop_unconfirmed",
    "Final source identity/NOLOGIN/session verification unconfirmed.": "source_final_unconfirmed",
}
EXIT_CLASSES = {"still_running", "normal_exit", "psql_fatal_error", "connection_failure",
                "sql_error_on_error_stop", "terminated_by_signal", "unexpected_exit"}
STAGES = {side + "." + stage for side in ("source", "restored") for stage in (
    "setup", "backup_identity", "export_snapshot", "catalog_tables", "catalog_columns",
    "catalog_structure", "row_fingerprint", "copy_identity", "actor_inventory")}


class InvalidArtifact(Exception):
    pass


def require(condition):
    if not condition:
        raise InvalidArtifact()


def name(value):
    require(isinstance(value, str) and len(value) <= 191
            and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*){0,2}", value))
    return value


def fingerprint(value, *, nullable=False):
    require((nullable and value is None) or
            (isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value)))


def indexed(records, fields):
    result = {}
    for record in records:
        key = tuple(record[field] for field in fields)
        require(key not in result)
        result[key] = record
    return result


def validate_baseline(value):
    require(isinstance(value, dict) and set(value) == {"tables", "columns", "structure", "rows"})
    tables, columns, structure, rows = (value[k] for k in ("tables", "columns", "structure", "rows"))
    require(isinstance(tables, list) and len(tables) <= 2048)
    for table in tables:
        name(table)
    require(len(tables) == len(set(tables)))
    require(isinstance(columns, list) and len(columns) <= 20000)
    for column in columns:
        require(isinstance(column, dict) and set(column) == COLUMN_FIELDS)
        for field in ("table_schema", "table_name", "column_name", "udt_schema", "udt_name"):
            name(column[field])
        for field in ("ordinal_position", "character_maximum_length", "numeric_precision",
                      "numeric_scale", "datetime_precision"):
            require(column[field] is None or type(column[field]) is int)
        for field in ("data_type", "is_nullable", "is_identity", "is_generated"):
            require(isinstance(column[field], str) and len(column[field]) <= 128)
        fingerprint(column["default_sha256"], nullable=True)
    indexed(columns, ("table_schema", "table_name", "column_name"))
    require(isinstance(structure, list) and len(structure) <= 20000)
    for item in structure:
        require(isinstance(item, dict) and set(item) == {"kind", "name", "hash"}
                and item["kind"] in KINDS)
        name(item["name"])
        fingerprint(item["hash"], nullable=True)
    indexed(structure, ("kind", "name"))
    require(isinstance(rows, dict) and len(rows) <= 2048)
    for table, record in rows.items():
        name(table)
        require(isinstance(record, dict) and set(record) == {"count", "sha256"}
                and type(record["count"]) is int and record["count"] >= 0)
        fingerprint(record["sha256"])


def compare_records(source, restored, keys, *, hashed=False):
    left, right = indexed(source, keys), indexed(restored, keys)
    missing, extra = sorted(left.keys() - right.keys()), sorted(right.keys() - left.keys())
    changed = []
    for key in sorted(left.keys() & right.keys()):
        fields = sorted(field for field in left[key] if left[key][field] != right[key][field])
        if fields:
            item = dict(zip(keys, key))
            item["changed_fields"] = fields  # Field names only; never field values.
            if hashed:
                item["fingerprint_equal"] = False
                item["source_fingerprint_is_null"] = left[key]["hash"] is None
                item["restored_fingerprint_is_null"] = right[key]["hash"] is None
            changed.append(item)
    report = {
        "source_count": len(source), "restored_count": len(restored),
        "missing_from_restored": [dict(zip(keys, key)) for key in missing],
        "unexpected_in_restored": [dict(zip(keys, key)) for key in extra],
        "changed": changed,
        "list_order_only_difference": source != restored and left == right,
    }
    if hashed:
        # Equal fingerprints under different names are evidence, not proof of a rename.
        groups = {}
        for side, mapping, candidates in (("source_names", left, missing), ("restored_names", right, extra)):
            for key in candidates:
                record = mapping[key]
                if record["hash"] is not None:
                    group = groups.setdefault((record["kind"], record["hash"]),
                                              {"source_names": [], "restored_names": []})
                    group[side].append(record["name"])
        report["unmatched_names_with_equal_fingerprints"] = [
            {"kind": kind, "fingerprint_equal": True, **group}
            for (kind, _), group in sorted(groups.items())
            if group["source_names"] and group["restored_names"]
        ]
        report["null_fingerprints"] = {
            side: [{"kind": item["kind"], "name": item["name"]}
                   for item in records if item["hash"] is None]
            for side, records in (("source", source), ("restored", restored))
        }
    return report, left == right


def compare_baselines(source, restored):
    validate_baseline(source)
    validate_baseline(restored)
    left_tables, right_tables = set(source["tables"]), set(restored["tables"])
    columns, columns_equal = compare_records(source["columns"], restored["columns"],
                                             ("table_schema", "table_name", "column_name"))
    structure, structure_equal = compare_records(source["structure"], restored["structure"],
                                                 ("kind", "name"), hashed=True)
    left, right = source["rows"], restored["rows"]
    common = sorted(left.keys() & right.keys())
    counts = [{"table": table, "source_count": left[table]["count"],
               "restored_count": right[table]["count"]} for table in common
              if left[table]["count"] != right[table]["count"]]
    hashes = [{"table": table, "fingerprint_equal": False,
               "row_counts_equal": left[table]["count"] == right[table]["count"]}
              for table in common if left[table]["sha256"] != right[table]["sha256"]]
    same_row_tables = left.keys() == right.keys()
    metadata_equal = left_tables == right_tables and columns_equal and structure_equal
    ordering_only = source != restored and metadata_equal and left == right
    classifications = []
    if source == restored:
        classifications.append("baselines_equal_in_saved_artifacts")
    elif ordering_only:
        classifications.append("list_order_only_mismatch")
    else:
        if left_tables != right_tables or not same_row_tables:
            classifications.append("table_manifest_difference")
        if not columns_equal:
            classifications.append("column_metadata_difference")
        if not structure_equal:
            classifications.append("structure_metadata_difference")
        if counts:
            classifications.append("row_count_difference")
        if hashes:
            classifications.append("row_fingerprint_difference_cause_not_established")
        if left == right and not metadata_equal:
            classifications.append("metadata_only_mismatch_with_equal_recorded_row_counts_and_hashes")
    return {
        "baseline_equal": source == restored,
        "component_equality": {key: source[key] == restored[key] for key in source},
        "classifications": classifications,
        "tables": {"source_count": len(left_tables), "restored_count": len(right_tables),
                   "missing_from_restored": sorted(left_tables - right_tables),
                   "unexpected_in_restored": sorted(right_tables - left_tables),
                   "list_order_only_difference": source["tables"] != restored["tables"] and left_tables == right_tables},
        "columns": columns, "structure": structure,
        "rows": {"missing_from_restored": sorted(left.keys() - right.keys()),
                 "unexpected_in_restored": sorted(right.keys() - left.keys()),
                 "row_count_differences": counts, "row_hash_differences": hashes,
                 "all_recorded_row_counts_equal": same_row_tables and not counts,
                 "all_recorded_row_hashes_equal": same_row_tables and not hashes,
                 "manifest_consistency": {
                     side: {"tables_without_row_entries": sorted(set(value["tables"]) - value["rows"].keys()),
                            "row_entries_without_tables": sorted(value["rows"].keys() - set(value["tables"]))}
                     for side, value in (("source", source), ("restored", restored))}},
        "interpretation_limits": {
            "json_whitespace_or_object_key_order_causes_comparison_failure": False,
            "list_order_matters_in_original_comparison": True,
            "ownership_and_acls": "not_recorded_in_baselines; no direct comparison possible",
            "reviewed_restore_flags": ["--no-owner", "--no-privileges"],
            "default_and_structure_definitions": "fingerprints_only; original SQL text is not stored",
            "row_hash_difference": "cannot distinguish changed values from fingerprint serialization using hashes alone",
            "snapshot_logic": "reviewed procedure shares exported snapshot with pg_dump and rechecks source baseline; file-only inspection does not replay or independently verify that execution",
        },
    }


def boolean(value):
    return value if type(value) is bool else None


def evidence_summary(value):
    require(isinstance(value, dict))
    final = value.get("source_final")
    final = final if isinstance(final, dict) else {}
    diagnostic = value.get("snapshot_diagnostic")
    safe_diagnostic = None
    if isinstance(diagnostic, dict):
        stage, state, exit_class = (diagnostic.get(k) for k in ("stage", "sqlstate", "process_exit_classification"))
        safe_diagnostic = {
            "stage": stage if isinstance(stage, str) and stage in STAGES else None,
            "sqlstate": state if isinstance(state, str) and re.fullmatch(r"[0-9A-Z]{5}", state) else None,
            "process_exit_classification": exit_class if isinstance(exit_class, str) and exit_class in EXIT_CLASSES else None,
        }
    cleanup = value.get("cleanup_errors", [])
    cleanup = cleanup if isinstance(cleanup, list) else [None]
    mismatch = value.get("failure") == MISMATCH
    status = value.get("status")
    return {
        "status": status if isinstance(status, str) and status in {"PASS", "BLOCKED", "IN_PROGRESS"} else "unrecognized",
        "failure_classification": "restored_baseline_mismatch" if mismatch else "other_or_absent_recorded_failure",
        "snapshot_diagnostic": safe_diagnostic,
        "stage_inferred_from_recorded_failure": "post_restore_baseline_comparison" if mismatch else None,
        "backup_role_oid_matches_expected": type(value.get("backup_role_oid")) is int and value["backup_role_oid"] == 6686892,
        "source_system_identifier_matches_expected": value.get("source_system_identifier") == "7675862123398147199",
        "final_nologin_recorded": boolean(final.get("role_nologin")),
        "final_source_identity_ok_recorded": boolean(final.get("identity_ok")),
        "final_backup_sessions_recorded": final.get("backup_sessions")
            if type(final.get("backup_sessions")) is int and final["backup_sessions"] >= 0 else None,
        "isolated_cluster_stopped_recorded": boolean(value.get("isolated_cluster_stopped")),
        "cleanup_error_count": len(cleanup),
        "cleanup_classifications": [CLEANUP_CLASSES.get(item, "unrecognized_cleanup_error_redacted")
                                    if isinstance(item, str) else "unrecognized_cleanup_error_redacted" for item in cleanup],
        "completed_markers": [key for key in ("backup_session", "snapshot_id", "source_after_backup",
                              "archive_sha256", "isolated_cluster", "source_after_restore", "integrity", "inventory")
                              if key in value],
        "state_is_recorded_not_live_verified": True,
    }


def read_json(directory, filename, owner_uid, limit):
    fd = os.open(filename, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_uid == owner_uid
                and stat.S_IMODE(info.st_mode) == 0o600 and info.st_size <= limit)
        raw = stream.read(limit + 1)
        require(len(raw) <= limit)
    return json.loads(raw)


def inspect_workspace(root, owner_uid):
    directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    report = {"diagnostic_status": "COMPLETE", "artifacts": {}}
    try:
        info = os.fstat(directory)
        require(info.st_uid == owner_uid and stat.S_IMODE(info.st_mode) == 0o700)
        for filename in ARTIFACTS:
            try:
                info = os.stat(filename, dir_fd=directory, follow_symlinks=False)
                kind = "regular" if stat.S_ISREG(info.st_mode) else "directory" if stat.S_ISDIR(info.st_mode) else "other"
                report["artifacts"][filename] = {"present": True, "kind": kind,
                    "symlink": stat.S_ISLNK(info.st_mode), "mode": oct(stat.S_IMODE(info.st_mode)),
                    "owner_matches_operator": info.st_uid == owner_uid,
                    "bytes": info.st_size if stat.S_ISREG(info.st_mode) else None}
            except FileNotFoundError:
                report["artifacts"][filename] = {"present": False}
        loaded = {}
        for filename in ("execution_evidence.json", *BASELINES):
            if not report["artifacts"][filename]["present"]:
                report["diagnostic_status"] = "INCOMPLETE"
                continue
            try:
                value = read_json(directory, filename, owner_uid, 1048576 if filename == "execution_evidence.json" else 16777216)
                if filename == "execution_evidence.json":
                    report["execution_evidence"] = evidence_summary(value)
                else:
                    validate_baseline(value)
                    loaded[filename] = value
            except (OSError, ValueError, InvalidArtifact, TypeError, KeyError):
                report["diagnostic_status"] = "BLOCKED"
                report["artifacts"][filename]["read_classification"] = "unsafe_or_invalid_artifact; details_suppressed"
        if all(filename in loaded for filename in BASELINES):
            report["comparison"] = compare_baselines(*(loaded[filename] for filename in BASELINES))
        if report.get("execution_evidence", {}).get("failure_classification") == "restored_baseline_mismatch" and report.get("comparison", {}).get("baseline_equal") is True:
            report["artifact_reconciliation"] = "recorded_mismatch_not_reproduced_by_saved_baselines; origin_or_artifact_change_requires_review"
    finally:
        os.close(directory)
    return report


def main():
    try:
        require(pwd.getpwuid(os.geteuid()).pw_name == "postgres")
        report = inspect_workspace(ROOT, os.geteuid())
    except Exception:
        report = {"diagnostic_status": "BLOCKED", "classification": "workspace_access_or_validation_failed; details_suppressed"}
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0 if report["diagnostic_status"] == "COMPLETE" else 1


if __name__ == "__main__":
    raise SystemExit(main())
