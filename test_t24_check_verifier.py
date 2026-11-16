"""Offline semantic and fault-injection tests; never use a database/process."""

import copy
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import signal
import tempfile
import unittest
from unittest.mock import patch

import t24_check_verifier as v


def check(name, reverse=False):
    table, column, labels = v.TARGETS[name]
    items = sorted(labels, reverse=reverse)
    constants = ", ".join(f"'{s}'::character varying" for s in items)
    plain = f"CHECK ((({column})::text = ANY ((ARRAY[{constants}])::text[])))"
    if reverse:
        plain = f"CHECK ({column}::text = ANY (ARRAY[{constants}]::text[]))"
    return {
        "schema": "public", "table": table, "name": name, "type": "c",
        "validated": True, "enforced": True, "no_inherit": False,
        "plain": plain, "pretty": plain,
        "tree": "{SCALARARRAYOPEXPR :opno 98 :opfuncid 67 :hashfuncid 0 "
                ":negfuncid 0 :useOr true :inputcollid 100 :args (...) :location 12}",
        "columns": [{"name": column, "type_schema": "pg_catalog", "type": "varchar",
                     "typmod": 24, "not_null": True, "collation_oid": 100}],
        "operator": {"oid": 98, "namespace": "pg_catalog", "name": "=", "left": "text",
                     "right": "text", "result": "boolean", "function_oid": 67,
                     "function_schema": "pg_catalog", "function": "texteq", "strict": True,
                     "volatility": "i"},
        "input_collation_oid": 100,
        "collation": {"namespace": "pg_catalog", "name": "default", "provider": "d",
                      "deterministic": True, "database": {"provider": "c", "collate": "C.UTF-8"}},
    }


def fingerprints(rows):
    return {f"public.{r['table']}.{r['name']}": hashlib.sha256(r["pretty"].encode()).hexdigest()
            for r in rows}


# Independent column/domain fixtures from backend/db/ddl.sql, not v.TARGETS.
DOCUMENTED_CHECKS = {
    "ck_actas_reportes_tipo": ("actas_reportes", "tipo", ("ENTREGA", "CONSUMO")),
    "ck_importaciones_estado": ("historial_importaciones", "estado",
                               ("COMPLETO", "PARCIAL", "FALLIDO")),
    "ck_importaciones_formato": ("historial_importaciones", "formato", ("CSV", "XLSX", "XML")),
    "ck_movimientos_cabecera_estado": ("movimientos_cabecera", "estado",
                                     ("BORRADOR", "CONFIRMADO", "CANCELADO")),
    "ck_movimientos_cabecera_tipo": ("movimientos_cabecera", "tipo_movimiento", ("TEAMS", "DEVOL")),
    "ck_secciones_tipo": ("secciones", "tipo", ("GENERAL", "FO")),
    "ck_seguimientos_estado": ("seguimientos", "estado", ("ABIERTA", "CERRADA")),
    "ck_skus_tipo": ("skus", "tipo", ("GENERAL", "FIBRA")),
    "ck_stock_movements_type": ("stock_movements", "movement_type",
                                ("TRANSFER_OUT", "TRANSFER_IN", "ADJUSTMENT", "RECEIPT", "DISPATCH")),
    "ck_stock_transfers_status": ("stock_transfers", "status",
                                 ("PENDING_APPROVAL", "APPROVED", "IN_TRANSIT", "RECEIVED",
                                  "REJECTED", "CANCELLED")),
}


def documented_check(name, nested=False):
    table, column, labels = DOCUMENTED_CHECKS[name]
    constants = ", ".join(f"'{s}'::character varying" for s in labels)
    definition = f"CHECK ((({column})::text = ANY ((ARRAY[{constants}])::text[])))"
    if nested:
        constants = ", ".join(f"('{s}'::character varying)::text" for s in labels)
        definition = f"CHECK ((({column})::text = ANY (ARRAY[{constants}])))"
    return {
        "schema": "public", "table": table, "name": name, "type": "c",
        "validated": True, "enforced": True, "no_inherit": False,
        "plain": definition, "pretty": definition,
        "tree": "{SCALARARRAYOPEXPR :opno 98 :opfuncid 67 :hashfuncid 0 "
                ":negfuncid 0 :useOr true :inputcollid 100 :args (...) :location 12}",
        "columns": [{"name": column, "type_schema": "pg_catalog", "type": "varchar",
                     "typmod": 24, "not_null": True, "collation_oid": 100}],
        "operator": {"oid": 98, "namespace": "pg_catalog", "name": "=", "left": "text",
                     "right": "text", "result": "boolean", "function_oid": 67,
                     "function_schema": "pg_catalog", "function": "texteq", "strict": True,
                     "volatility": "i"},
        "input_collation_oid": 100,
        "collation": {"namespace": "pg_catalog", "name": "default", "provider": "d",
                      "deterministic": True, "database": {"provider": "c", "collate": "C.UTF-8"}},
    }


class DocumentedCheckRegression(unittest.TestCase):
    def test_all_ten_documented_and_nested_literal_forms_reconcile(self):
        old = [documented_check(n) for n in DOCUMENTED_CHECKS]
        new = [documented_check(n, True) for n in DOCUMENTED_CHECKS]
        results = v.reconcile(old, new, fingerprints(old), fingerprints(new))
        self.assertEqual(len(results), 10)
        for row in results:
            with self.subTest(name=row["constraint"]):
                table, column, labels = DOCUMENTED_CHECKS[row["constraint"]]
                self.assertEqual(row["table"], table)
                self.assertEqual(row["column"]["name"], column)
                self.assertEqual(row["labels"], sorted(labels))
                self.assertTrue(row["semantic_equal"])
                self.assertFalse(row["text_identical"])

    def test_grouping_varchar_alias_and_array_text_cast_preserve_literal_signature(self):
        for name, (_, column, labels) in DOCUMENTED_CHECKS.items():
            row = documented_check(name, True)
            constants = ", ".join(f"((('{s}')::varchar))::text" for s in labels)
            for definition in (row["plain"],
                    f"CHECK ((({column})::text = ANY ((ARRAY[{constants}])::text[])))"):
                with self.subTest(name=name, definition=definition):
                    row.update(plain=definition, pretty=definition)
                    result = v.validate_check(row, fingerprints([row]))
                    self.assertEqual(result["labels"], sorted(labels))

    def test_nonliteral_leaves_and_other_cast_chains_remain_rejected_for_all_ten(self):
        for name, (_, _, labels) in DOCUMENTED_CHECKS.items():
            first = labels[0]
            accepted = f"('{first}'::character varying)::text"
            invalid = [f"('{first}'::text)::varchar", f"('{first}'::text)::text",
                       f"('{first}'::varchar)::varchar", accepted + "::text",
                       f"('{first}'::varchar)::text::varchar", "(other::varchar)::text",
                       f"(('{first}' = '{first}')::varchar)::text",
                       f"('{first}'::integer)::text", f"('{first}'::bpchar)::text",
                       f"('{first}'::varchar(20))::text", f"('{first}'::varchar)::text[]",
                       f"(upper('{first}')::varchar)::text", "(NULL::varchar)::text"]
            for replacement in invalid:
                with self.subTest(name=name, replacement=replacement):
                    row = documented_check(name, True)
                    definition = row["plain"].replace(accepted, replacement)
                    row.update(plain=definition, pretty=definition)
                    with self.assertRaises(v.Blocked):
                        v.validate_check(row, fingerprints([row]))

    def test_exact_columns_domains_and_equality_any_still_required_for_all_ten(self):
        for name, (_, column, labels) in DOCUMENTED_CHECKS.items():
            row = documented_check(name, True)
            base = row["plain"]
            bad = [base.replace(f"({column})::text", "(other)::text"),
                   base.replace(f"'{labels[0]}'", "'UNEXPECTED'"),
                   base.replace(f"'{labels[1]}'", f"'{labels[0]}'"),
                   base.replace(f"('{labels[0]}'::character varying)::text, ", ""),
                   base.replace(" = ANY", " = ALL"), base.replace(" = ", " <> "),
                   base + " OR true", base.replace(f"({column})::text", f"({column})::varchar")]
            if name == "ck_secciones_tipo":
                bad.extend(base.replace("'FO'", f"'{s}'") for s in ("FO_PAQUETE", "FO_EN_USO"))
            for definition in bad:
                with self.subTest(name=name, definition=definition):
                    row.update(plain=definition, pretty=definition)
                    with self.assertRaises(v.Blocked):
                        v.validate_check(row, fingerprints([row]))

    def test_nested_literals_do_not_bypass_metadata_and_fingerprint_guards(self):
        for name in DOCUMENTED_CHECKS:
            mutations = [lambda r: r.update(validated=False), lambda r: r.update(enforced=False),
                         lambda r: r.update(no_inherit=True),
                         lambda r: r["columns"][0].update(type="bpchar"),
                         lambda r: r["operator"].update(namespace="public"),
                         lambda r: r["operator"].update(function="custom_eq"),
                         lambda r: r["collation"].update(deterministic=False)]
            for mutate in mutations:
                row = documented_check(name, True)
                mutate(row)
                with self.subTest(name=name, mutation=mutate):
                    with self.assertRaises(v.Blocked):
                        v.validate_check(row, fingerprints([row]))
            with self.subTest(name=name, fingerprint="missing"):
                with self.assertRaisesRegex(v.Blocked, "fingerprint differs"):
                    v.validate_check(documented_check(name, True), {})


class StockMovementRegression(unittest.TestCase):
    def setUp(self):
        # Independent of TARGETS: column and domain come from migration 0001.
        definition = (
            "CHECK (((movement_type)::text = ANY ((ARRAY["
            "'TRANSFER_OUT'::character varying, 'TRANSFER_IN'::character varying, "
            "'ADJUSTMENT'::character varying, 'RECEIPT'::character varying, "
            "'DISPATCH'::character varying])::text[])))")
        self.row = {
            "schema": "public", "table": "stock_movements",
            "name": "ck_stock_movements_type", "type": "c",
            "validated": True, "enforced": True, "no_inherit": False,
            "plain": definition, "pretty": definition,
            "tree": "{SCALARARRAYOPEXPR :opno 98 :opfuncid 67 :hashfuncid 0 "
                    ":negfuncid 0 :useOr true :inputcollid 100 :args (...) :location 12}",
            "columns": [{"name": "movement_type", "type_schema": "pg_catalog",
                         "type": "varchar", "typmod": 24, "not_null": True,
                         "collation_oid": 100}],
            "operator": {"oid": 98, "namespace": "pg_catalog", "name": "=",
                         "left": "text", "right": "text", "result": "boolean",
                         "function_oid": 67, "function_schema": "pg_catalog",
                         "function": "texteq", "strict": True, "volatility": "i"},
            "input_collation_oid": 100,
            "collation": {"namespace": "pg_catalog", "name": "default", "provider": "d",
                          "deterministic": True,
                          "database": {"provider": "c", "collate": "C.UTF-8"}},
        }

    def test_migration_column_and_five_literals_are_accepted(self):
        result = v.validate_check(self.row, fingerprints([self.row]))
        self.assertEqual(result["column"]["name"], "movement_type")
        self.assertEqual(result["labels"],
                         ["ADJUSTMENT", "DISPATCH", "RECEIPT", "TRANSFER_IN", "TRANSFER_OUT"])

    def test_type_column_is_rejected_even_with_matching_fingerprint(self):
        for key in ("plain", "pretty"):
            self.row[key] = self.row[key].replace("movement_type", "type")
        self.row["columns"][0]["name"] = "type"
        with self.assertRaisesRegex(v.Blocked, "CHECK column/literal domain differs"):
            v.validate_check(self.row, fingerprints([self.row]))


class Semantics(unittest.TestCase):
    def setUp(self):
        self.old = [check(n) for n in v.TARGETS]
        self.new = [check(n, True) for n in v.TARGETS]

    def reconcile(self):
        return v.reconcile(self.old, self.new, fingerprints(self.old), fingerprints(self.new))

    def test_all_ten_representations_are_proved_explicitly(self):
        rows = self.reconcile()
        self.assertEqual(len(rows), 10)
        self.assertTrue(all(r["semantic_equal"] and not r["text_identical"] for r in rows))

    def test_parser_rejects_balanced_but_semantically_different_expressions(self):
        base = check("ck_secciones_tipo")["plain"]
        bad = [base + " OR true", base.replace(" = ANY", " = ALL"),
               base.replace("tipo", "other"), base.replace(" = ", " <> "),
               base.replace("'FO'", "NULL"), base.replace("'FO'", "upper('FO')"),
               base.replace("::text[]", "::varchar[]"),
               base.replace("CHECK (", "CHECK (NOT "), base.replace("ANY (", "ANY (("),
               "CHECK (((tipo)::text = ANY ((ARRAY['FO','GENERAL'])::text[]))::text)",
               base.replace("'FO'::character varying", "('FO' = 'FO')::text"),
               base.replace("'FO'", "'FO'/*comment*/")]
        # A different valid column parses, but never matches the approved target.
        for sql in bad:
            with self.subTest(sql=sql):
                self.new[0] = check(next(iter(v.TARGETS)), True)
                try:
                    sig = v.expression(sql)
                except v.Blocked:
                    continue
                self.assertNotEqual(sig, ("tipo", frozenset({"GENERAL", "FO"})))

    def test_parser_rejects_duplicate_and_wrong_cast_literals(self):
        for text in ("CHECK (tipo::text = ANY (ARRAY['FO','FO']::text[]))",
                     "CHECK (tipo::text = ANY (ARRAY['FO'::integer]::text[]))",
                     "CHECK (tipo::integer = ANY (ARRAY['FO']::text[]))"):
            with self.assertRaises(v.Blocked):
                v.expression(text)

    def test_flags_domains_columns_and_operators_fail_even_if_text_identical(self):
        changes = [lambda r: r.update(validated=False), lambda r: r.update(enforced=False),
                   lambda r: r.update(no_inherit=True), lambda r: r.update(type="f"),
                   lambda r: r["columns"][0].update(name="other"),
                   lambda r: r["columns"][0].update(type="bpchar"),
                   lambda r: r["operator"].update(namespace="public"),
                   lambda r: r["operator"].update(function="custom_eq"),
                   lambda r: r["operator"].update(name="<>"),
                   lambda r: r["operator"].update(strict=False),
                   lambda r: r["collation"].update(deterministic=False),
                   lambda r: r.update(tree=r["tree"].replace(":useOr true", ":useOr false")),
                   lambda r: r["columns"].append(copy.deepcopy(r["columns"][0])),
                   lambda r: r.update(plain=r["plain"].replace("ENTREGA", "UNKNOWN"))]
        for mutate in changes:
            self.setUp()
            mutate(self.new[0])
            with self.assertRaises(v.Blocked):
                self.reconcile()

    def test_type_nullability_typmod_and_effective_collation_must_match(self):
        for mutate in (lambda r: r["columns"][0].update(typmod=44),
                       lambda r: r["columns"][0].update(not_null=False),
                       lambda r: r["collation"]["database"].update(collate="en_US.UTF-8")):
            self.setUp()
            mutate(self.new[0])
            with self.assertRaises(v.Blocked):
                self.reconcile()

    def test_local_object_ids_may_differ_but_resolved_identity_must_match(self):
        r = self.new[0]
        r["operator"].update(oid=998, function_oid=997)
        r["input_collation_oid"] = 999
        r["columns"][0]["collation_oid"] = 999
        r["tree"] = r["tree"].replace(":opno 98", ":opno 998").replace(
            ":opfuncid 67", ":opfuncid 997").replace(":inputcollid 100", ":inputcollid 999")
        self.assertEqual(len(self.reconcile()), 10)

    def test_baseline_drift_and_duplicate_inventory_block(self):
        with self.assertRaises(v.Blocked):
            v.reconcile(self.old, self.new, {}, fingerprints(self.new))
        self.new[1] = self.new[0]
        with self.assertRaises(v.Blocked):
            self.reconcile()


class SessionTests(unittest.TestCase):
    def test_metadata_session_uses_explicit_readonly_source_and_restore_pins(self):
        for source in (True, False):
            def fake(tool, args, payload, **kw):
                self.assertEqual(tool, "psql")
                self.assertEqual(args[args.index("-d") + 1], "p2" if source else v.rb.COPY_DB)
                sql = payload.decode()
                self.assertIn("REPEATABLE READ READ ONLY", sql)
                self.assertTrue(sql.endswith("ROLLBACK;\n"))
                self.assertIn("CASE WHEN", sql)
                for name in v.TARGETS:
                    self.assertIn(name, sql)
                self.assertNotIn("FROM public.", sql)
                identity = {"database": "p2" if source else v.rb.COPY_DB,
                    "database_oid": 21625 if source else 55,
                    "session_user": "postgres" if source else v.rb.RESTORE_ROLE,
                    "current_user": "postgres" if source else v.rb.RESTORE_ROLE,
                    "system_identifier": v.rb.SOURCE_ID if source else "1234",
                    "data_directory": "/var/lib/postgresql/18/main" if source else str(v.ROOT / "data"),
                    "socket": "/var/run/postgresql" if source else str(v.ROOT / "socket"),
                    "port": "5432" if source else v.rb.PORT, "listener": "*" if source else "",
                    "transaction_read_only": "on", "in_recovery": False, "version": 180006,
                    "socket_permissions": "0700", "logging_collector": "off"}
                return 0, json.dumps({"identity": identity, "checks": []}).encode()
            with patch.object(v.rb, "run", side_effect=fake):
                self.assertEqual(v.inspect(source, "1234"), [])

    def test_mismatched_identity_is_rejected_not_reported_as_metadata_success(self):
        with patch.object(v.rb, "run", return_value=(0, b'{"identity":{},"checks":null}')):
            with self.assertRaises(v.Blocked):
                v.inspect(True, "1234")


class EvidenceChecks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.root.chmod(0o700)
        (self.root / "data").mkdir(mode=0o700)
        (self.root / "socket").mkdir(mode=0o700)
        (self.root / "data" / "PG_VERSION").write_text("18\n")
        self.tables = [f"table_{i}" for i in range(37)]
        source = {"tables": self.tables, "rows": {t: {"count": 1, "sha256": "a" * 64} for t in self.tables},
                  "columns": [{"table_name": self.tables[i % 37], "column_name": f"c{i}",
                               "ordinal_position": i + 1, "data_type": "text"} for i in range(201)],
                  "structure": [{"kind": "constraint", "name": f"public.{t}.{n}", "hash": "b" * 64}
                                for n, (t, _, _) in v.TARGETS.items()] + [
                                    {"kind": "index", "name": f"i{i}", "hash": "c" * 64}
                                    for i in range(343)]}
        restored = copy.deepcopy(source)
        for row in restored["structure"][:10]:
            row["hash"] = "d" * 64
        evidence = {"status": "BLOCKED", "failure": v.rb.MISMATCH,
            "backup_role_oid": v.rb.BACKUP_OID, "source_system_identifier": v.rb.SOURCE_ID,
            "workspace": str(self.root), "copy_database": v.rb.COPY_DB, "restore_role": v.rb.RESTORE_ROLE,
            "source_final": {"role_nologin": True, "identity_ok": True, "backup_sessions": 0},
            "isolated_cluster_stopped": True, "archive_sha256": hashlib.sha256(b"dump").hexdigest(),
            "isolated_cluster": {"system_identifier": "1234"}}
        self.write("p2.dump", b"dump")
        self.write("postgres.log", b"original log")
        self.write("source_baseline.json", json.dumps(source).encode())
        self.write("restored_baseline.json", json.dumps(restored).encode())
        self.write("execution_evidence.json", json.dumps(evidence).encode())
        original = {n: hashlib.sha256((self.root / n).read_bytes()).hexdigest() for n in v.rb.PROTECTED}
        readback = {"status": "READBACK_COMPLETE", "anomalies": [], "cleanup_errors": [],
            "protected_unchanged": True, "identity": {"system_identifier": "1234"},
            "protected_sha256_before": original, "protected_sha256_after": original}
        self.write("readback_evidence.json", json.dumps(readback).encode())
        self.write("readback_postgres.log", b"readback log")
        seven = {n: hashlib.sha256((self.root / n).read_bytes()).hexdigest() for n in v.PROTECTED[:7]}
        inventory = {"status": "INVENTORY_COMPLETE", "cleanup_errors": [], "protected_unchanged": True,
            "identity": {"system_identifier": "1234"}, "protected_sha256_before": seven,
            "protected_sha256_after": seven}
        self.write("actor_inventory.json", json.dumps(inventory).encode())
        self.write("inventory_postgres.log", b"inventory log")
        self.tool = unittest.mock.Mock(return_value=(0,
            b"Database system identifier: 1234\nDatabase cluster state: shut down\n"))
        for p in (patch.object(v, "ROOT", self.root), patch.object(v.rb, "ROOT", self.root),
                  patch.object(v.rb, "workspace_processes", return_value=[]),
                  patch.object(v.rb, "run", self.tool)):
            p.start()
            self.addCleanup(p.stop)

    def write(self, name, value):
        (self.root / name).write_bytes(value)
        (self.root / name).chmod(0o600)

    def load(self):
        fd = os.open(self.root, os.O_RDONLY)
        try:
            return v.saved_evidence(fd)
        finally:
            os.close(fd)

    def failed_attempt(self, retry1=False):
        names = (*v.PROTECTED, v.PREVIOUS_RESULT) if (
            retry1 and (self.root / v.PREVIOUS_RESULT).exists()) else v.PROTECTED
        hashes = {n: hashlib.sha256((self.root / n).read_bytes()).hexdigest()
                  for n in names}
        name = v.RETRY1_RESULT if retry1 else v.PREVIOUS_RESULT
        failure = ("ck_actas_reportes_tipo: CHECK array contains a nonliteral" if retry1 else
                   "ck_stock_movements_type: CHECK column/literal domain differs")
        previous = {"status": "BLOCKED",
                    "failure": failure,
                    "checks": [], "cleanup_errors": [], "protected_unchanged": True,
                    "eligible_for_t24_snapshot_rehearsal": False,
                    "production_certified": False, "rollback_proven": False,
                    "protected_sha256_before": hashes, "protected_sha256_after": hashes}
        data = (json.dumps(previous, indent=3) + "\n").encode()
        self.write(name, data)
        return data

    def test_clean_retained_evidence_and_control_file_are_accepted(self):
        before = {n: (self.root / n).read_bytes() for n in v.PROTECTED}
        hashes, system, _, _ = self.load()
        self.assertEqual(len(hashes), 9)
        self.assertEqual(system, "1234")
        self.assertEqual(before, {n: (self.root / n).read_bytes() for n in v.PROTECTED})
        self.assertFalse((self.root / v.PREVIOUS_RESULT).exists())
        self.assertFalse((self.root / v.RETRY1_RESULT).exists())

    def test_existing_failed_attempt_is_hashed_and_preserved_byte_for_byte(self):
        data = self.failed_attempt()
        before = {n: (self.root / n).read_bytes() for n in (*v.PROTECTED, v.PREVIOUS_RESULT)}
        hashes, _, _, _ = self.load()
        self.assertEqual(len(hashes), 10)
        self.assertEqual(hashes[v.PREVIOUS_RESULT], hashlib.sha256(data).hexdigest())
        self.assertEqual(before, {n: (self.root / n).read_bytes() for n in hashes})

    def test_both_failed_reports_and_existing_logs_are_protected_without_rewriting(self):
        self.failed_attempt()
        self.failed_attempt(retry1=True)
        for name in v.PREVIOUS_LOGS:
            self.write(name, b"previous postgres log\n")
        names = (*v.PROTECTED, v.PREVIOUS_RESULT, v.RETRY1_RESULT, *v.PREVIOUS_LOGS)
        before = {n: (self.root / n).read_bytes() for n in names}
        hashes, _, _, _ = self.load()
        self.assertEqual(len(hashes), 13)
        self.assertEqual(hashes, {n: hashlib.sha256(data).hexdigest() for n, data in before.items()})
        self.assertEqual(before, {n: (self.root / n).read_bytes() for n in hashes})

    def test_retry1_report_without_original_is_accepted_only_with_matching_historical_inventory(self):
        self.failed_attempt(retry1=True)
        hashes, _, _, _ = self.load()
        self.assertEqual(len(hashes), 10)
        self.assertIn(v.RETRY1_RESULT, hashes)
        self.assertFalse((self.root / v.PREVIOUS_RESULT).exists())

    def test_missing_or_changed_original_breaks_retry1_hash_chain(self):
        original = self.failed_attempt()
        self.failed_attempt(retry1=True)
        self.write(v.PREVIOUS_RESULT, original + b" ")  # Same JSON, different retained bytes.
        with self.assertRaisesRegex(v.Blocked, "protected evidence chain differs"):
            self.load()
        (self.root / v.PREVIOUS_RESULT).unlink()
        with self.assertRaisesRegex(v.Blocked, "protected evidence chain differs"):
            self.load()
        self.tool.assert_not_called()

    def test_retry1_must_be_a_clean_known_failure_not_a_successful_baseline(self):
        for field, value in (("status", "CHECK_RECONCILIATION_PASS"),
                             ("failure", "other failure"), ("checks", [{"semantic_equal": True}]),
                             ("cleanup_errors", ["unconfirmed"]), ("protected_unchanged", False),
                             ("eligible_for_t24_snapshot_rehearsal", True),
                             ("protected_sha256_before", {}), ("protected_sha256_after", {})):
            with self.subTest(field=field):
                self.failed_attempt()
                previous = json.loads(self.failed_attempt(retry1=True))
                previous[field] = value
                data = json.dumps(previous).encode()
                self.write(v.RETRY1_RESULT, data)
                with self.assertRaises(v.Blocked):
                    self.load()
                self.assertEqual((self.root / v.RETRY1_RESULT).read_bytes(), data)
        self.tool.assert_not_called()

    def test_retry1_and_previous_logs_require_safe_file_metadata(self):
        self.failed_attempt()
        retry1 = self.failed_attempt(retry1=True)
        names = {v.RETRY1_RESULT: retry1, **{n: b"prior log\n" for n in v.PREVIOUS_LOGS}}
        for name, data in names.items():
            with self.subTest(name=name):
                self.write(name, data)
                path = self.root / name
                path.chmod(0o644)
                with self.assertRaises(v.Blocked):
                    self.load()
                path.unlink()
                path.symlink_to(self.root / "execution_evidence.json")
                with self.assertRaises(v.Blocked):
                    self.load()
                path.unlink()
                self.write(name, data)
        self.tool.assert_not_called()

    def test_previous_log_without_its_failed_report_blocks(self):
        for name in v.PREVIOUS_LOGS:
            with self.subTest(name=name):
                self.write(name, b"orphan log\n")
                with self.assertRaisesRegex(v.Blocked, "previous CHECK log lacks its result"):
                    self.load()
                (self.root / name).unlink()
        self.tool.assert_not_called()

    def test_failed_attempt_must_be_private_regular_file(self):
        self.failed_attempt()
        previous = self.root / v.PREVIOUS_RESULT
        previous.chmod(0o644)
        with self.assertRaises(v.Blocked):
            self.load()
        previous.unlink()
        previous.symlink_to(self.root / "execution_evidence.json")
        with self.assertRaises(v.Blocked):
            self.load()
        self.tool.assert_not_called()

    def test_wrong_failed_attempt_or_broken_hash_chain_blocks(self):
        for field, value in (("failure", "other failure"), ("cleanup_errors", ["unconfirmed"]),
                             ("protected_unchanged", False), ("protected_sha256_after", {})):
            with self.subTest(field=field):
                previous = json.loads(self.failed_attempt())
                previous[field] = value
                self.write(v.PREVIOUS_RESULT, json.dumps(previous).encode())
                with self.assertRaises(v.Blocked):
                    self.load()
        self.tool.assert_not_called()

    def test_existing_retry_destination_blocks_before_any_database_inspection(self):
        self.failed_attempt()
        self.write(v.RESULT, b"existing retry evidence\n")
        with patch.object(v.rb, "require_operator"), patch.object(v.rb, "open_workspace",
                side_effect=lambda: os.open(self.root, os.O_RDONLY)), \
                patch.object(v, "inspect") as inspect, \
                patch.object(v.signal, "signal", return_value=signal.SIG_DFL), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(v.main(), 1)
        self.assertEqual((self.root / v.RESULT).read_bytes(), b"existing retry evidence\n")
        self.assertFalse((self.root / v.LOG).exists())
        inspect.assert_not_called()
        self.tool.assert_not_called()

    def test_existing_retry2_log_is_not_reused(self):
        self.failed_attempt()
        self.failed_attempt(retry1=True)
        self.write(v.LOG, b"existing retry2 log\n")
        with self.assertRaisesRegex(v.Blocked, "workspace entries differ"):
            self.load()
        self.assertEqual((self.root / v.LOG).read_bytes(), b"existing retry2 log\n")
        self.assertFalse((self.root / v.RESULT).exists())
        self.tool.assert_not_called()

    def test_pid_socket_process_and_permissions_stop_before_controldata(self):
        pid = self.root / "data" / "postmaster.pid"
        pid.write_text("1")
        with self.assertRaises(v.Blocked):
            self.load()
        pid.unlink()
        self.root.chmod(0o755)
        with self.assertRaises(v.Blocked):
            self.load()
        self.root.chmod(0o700)
        self.tool.assert_not_called()

    def test_changed_file_or_unclean_inventory_invalidates_chain(self):
        self.write("readback_postgres.log", b"tampered")
        with self.assertRaises(v.Blocked):
            self.load()
        self.tool.assert_not_called()

    def test_extra_attempt_file_and_symlink_are_never_overwritten(self):
        self.write(v.RESULT, b"already present")
        with self.assertRaises(v.Blocked):
            self.load()
        self.assertEqual((self.root / v.RESULT).read_bytes(), b"already present")
        (self.root / v.RESULT).unlink()
        (self.root / "inventory_postgres.log").unlink()
        (self.root / "inventory_postgres.log").symlink_to(self.root / "postgres.log")
        with self.assertRaises(v.Blocked):
            self.load()

    def test_running_or_different_cluster_control_identity_blocks(self):
        for output in (b"Database system identifier: 555\nDatabase cluster state: shut down\n",
                       b"Database system identifier: 1234\nDatabase cluster state: in production\n"):
            self.tool.return_value = (0, output)
            with self.assertRaises(v.Blocked):
                self.load()


class RuntimeFaults(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "data").mkdir()
        (self.root / "socket").mkdir()
        self.old = [check(n) for n in v.TARGETS]
        self.new = [check(n, True) for n in v.TARGETS]
        self.before = {n: "a" * 64 for n in v.PROTECTED}
        self.stop = unittest.mock.Mock()
        self.start = unittest.mock.Mock(return_value=(0, b""))
        for p in (patch.object(v, "ROOT", self.root), patch.object(v.rb, "require_operator"),
                  patch.object(v.rb, "open_workspace", side_effect=lambda: os.open(self.root, os.O_RDONLY)),
                  patch.object(v, "saved_evidence", return_value=(
                      self.before, "1234", fingerprints(self.old), fingerprints(self.new))),
                  patch.object(v, "hash_all", return_value=self.before),
                  patch.object(v.rb, "run", self.start),
                  patch.object(v.rb, "verify_stopped", self.stop),
                  patch.object(v.signal, "signal", return_value=signal.SIG_DFL),
                  patch.object(v, "inspect", side_effect=[self.old, self.new])):
            p.start()
            self.addCleanup(p.stop)

    def go(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = v.main()
        return code, json.loads((self.root / v.RESULT).read_text()), out.getvalue()

    def test_success_protects_all_nine_files_and_creates_private_result(self):
        code, result, _ = self.go()
        self.assertEqual(code, 0)
        self.assertTrue(result["eligible_for_t24_snapshot_rehearsal"])
        self.assertFalse(result["production_certified"])
        self.assertFalse(result["rollback_proven"])
        self.assertEqual(len(result["protected_sha256_after"]), 9)
        self.assertEqual((self.root / v.RESULT).stat().st_mode & 0o777, 0o600)
        self.stop.assert_called_once()
        args = self.start.call_args.args[1]
        self.assertIn(str(self.root / v.LOG), args)
        self.assertIn("listen_addresses=''", args[-1])

    def include_failed_attempt(self, retry1=False):
        name = v.RETRY1_RESULT if retry1 else v.PREVIOUS_RESULT
        failure = ("ck_actas_reportes_tipo: CHECK array contains a nonliteral" if retry1 else
                   "ck_stock_movements_type: CHECK column/literal domain differs")
        previous = {"status": "BLOCKED",
                    "failure": failure,
                    "checks": [], "cleanup_errors": [], "protected_unchanged": True,
                    "eligible_for_t24_snapshot_rehearsal": False,
                    "production_certified": False, "rollback_proven": False,
                    "protected_sha256_before": dict(self.before),
                    "protected_sha256_after": dict(self.before)}
        data = (json.dumps(previous, indent=3) + "\n").encode()
        (self.root / name).write_bytes(data)
        (self.root / name).chmod(0o600)
        self.before[name] = hashlib.sha256(data).hexdigest()
        return data

    def retry_hashes(self, fd, names=v.PROTECTED):
        # Original nine are mocked; prior reports/logs are hashed from actual temp bytes.
        return {n: self.before[n] if n in v.PROTECTED else v.rb.hash_artifact(fd, n)
                for n in names}

    def test_retry_preserves_failed_attempt_and_protects_all_ten_files(self):
        data = self.include_failed_attempt()
        real_open = os.open
        with patch.object(v, "hash_all", side_effect=self.retry_hashes), \
                patch.object(v.os, "open", wraps=real_open) as opened:
            code, result, _ = self.go()
        self.assertEqual(code, 0)
        self.assertEqual(len(result["protected_sha256_before"]), 10)
        self.assertEqual(result["protected_sha256_before"], result["protected_sha256_after"])
        self.assertTrue(result["protected_unchanged"])
        self.assertEqual((self.root / v.PREVIOUS_RESULT).read_bytes(), data)
        self.assertEqual(v.RESULT, "check_verification_retry2.json")
        self.assertEqual((self.root / v.RESULT).stat().st_mode & 0o777, 0o600)
        output_call = next(c for c in opened.call_args_list if c.args[0] == v.RESULT)
        self.assertTrue(output_call.args[1] & os.O_EXCL)
        self.assertTrue(output_call.args[1] & os.O_NOFOLLOW)
        self.assertEqual(output_call.args[2], 0o600)
        self.stop.assert_called_once()

    def test_retry2_preserves_both_failed_reports_and_creates_distinct_private_outputs(self):
        original = self.include_failed_attempt()
        retry1 = self.include_failed_attempt(retry1=True)
        prior_log = "check_verification_retry1_postgres.log"
        (self.root / prior_log).write_bytes(b"prior attempt log\n")
        (self.root / prior_log).chmod(0o600)
        self.before[prior_log] = hashlib.sha256(b"prior attempt log\n").hexdigest()
        with patch.object(v, "hash_all", side_effect=self.retry_hashes):
            code, result, _ = self.go()
        self.assertEqual(code, 0)
        self.assertEqual(len(result["protected_sha256_before"]), 12)
        self.assertEqual(result["protected_sha256_before"], result["protected_sha256_after"])
        self.assertEqual((self.root / v.PREVIOUS_RESULT).read_bytes(), original)
        self.assertEqual((self.root / v.RETRY1_RESULT).read_bytes(), retry1)
        self.assertEqual((self.root / prior_log).read_bytes(), b"prior attempt log\n")
        self.assertEqual(v.LOG, "check_verification_retry2_postgres.log")
        for name in (v.RESULT, v.LOG):
            self.assertEqual((self.root / name).stat().st_mode & 0o777, 0o600)
        self.stop.assert_called_once()

    def test_retry2_hashes_both_reports_even_when_shutdown_verification_raises(self):
        original = self.include_failed_attempt()
        retry1 = self.include_failed_attempt(retry1=True)
        self.stop.side_effect = RuntimeError("stop failure")
        with patch.object(v, "hash_all", side_effect=self.retry_hashes):
            code, result, _ = self.go()
        self.assertEqual(code, 1)
        self.assertEqual(len(result["protected_sha256_after"]), 11)
        self.assertTrue(result["protected_unchanged"])
        self.assertFalse(result["eligible_for_t24_snapshot_rehearsal"])
        self.assertEqual((self.root / v.PREVIOUS_RESULT).read_bytes(), original)
        self.assertEqual((self.root / v.RETRY1_RESULT).read_bytes(), retry1)

    def test_retry1_report_tampering_during_retry2_revokes_eligibility(self):
        original = self.include_failed_attempt()
        self.include_failed_attempt(retry1=True)

        def inspect(source, system):
            if source:
                return self.old
            (self.root / v.RETRY1_RESULT).write_bytes(b"tampered")
            return self.new

        with patch.object(v, "hash_all", side_effect=self.retry_hashes), \
                patch.object(v, "inspect", side_effect=inspect):
            code, result, _ = self.go()
        self.assertEqual(code, 1)
        self.assertFalse(result["protected_unchanged"])
        self.assertFalse(result["eligible_for_t24_snapshot_rehearsal"])
        self.assertEqual((self.root / v.PREVIOUS_RESULT).read_bytes(), original)
        self.stop.assert_called_once()

    def test_failed_attempt_tampering_during_retry_revokes_eligibility(self):
        self.include_failed_attempt()

        def inspect(source, system):
            if source:
                return self.old
            (self.root / v.PREVIOUS_RESULT).write_bytes(b"tampered")
            return self.new

        with patch.object(v, "hash_all", side_effect=self.retry_hashes), \
                patch.object(v, "inspect", side_effect=inspect):
            code, result, _ = self.go()
        self.assertEqual(code, 1)
        self.assertFalse(result["protected_unchanged"])
        self.assertFalse(result["eligible_for_t24_snapshot_rehearsal"])
        self.assertIn("protected evidence byte identity unconfirmed", result["cleanup_errors"])
        self.stop.assert_called_once()

    def test_retry_destination_created_after_preflight_is_never_overwritten(self):
        def inspect(source, system):
            if source:
                return self.old
            (self.root / v.RESULT).write_bytes(b"concurrent retry evidence\n")
            return self.new

        with patch.object(v, "inspect", side_effect=inspect), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(v.main(), 1)
        result = json.loads(output.getvalue().split("\nSTOP:")[0])
        self.assertEqual(result["status"], "BLOCKED")
        self.assertFalse(result["eligible_for_t24_snapshot_rehearsal"])
        self.assertEqual(result["failure"], "one-shot result could not be written")
        self.assertEqual((self.root / v.RESULT).read_bytes(), b"concurrent retry evidence\n")
        self.stop.assert_called_once()

    def test_failure_and_each_signal_after_start_always_stop(self):
        for exc in (v.Blocked("mismatch"), RuntimeError("SECRET"),
                    *[v.Blocked(f"signal {s}") for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)]):
            with self.subTest(exc=type(exc).__name__):
                with patch.object(v, "inspect", side_effect=[self.old, exc]):
                    code, result, output = self.go()
                self.assertEqual(code, 1)
                self.assertFalse(result["eligible_for_t24_snapshot_rehearsal"])
                self.assertNotIn("SECRET", output)
                self.stop.assert_called()
                (self.root / v.RESULT).unlink()
                (self.root / v.LOG).unlink()

    def test_source_drift_stops_before_start(self):
        with patch.object(v, "inspect", side_effect=v.Blocked("source drift")):
            code, result, _ = self.go()
        self.assertEqual(code, 1)
        self.start.assert_not_called()
        self.stop.assert_not_called()

    def test_start_failure_still_attempts_stop(self):
        self.start.side_effect = v.Blocked("startup failed")
        self.assertEqual(self.go()[0], 1)
        self.stop.assert_called_once()

    def test_hash_check_still_runs_if_stop_verification_raises(self):
        self.stop.side_effect = RuntimeError("stop failure")
        code, result, _ = self.go()
        self.assertEqual(code, 1)
        self.assertTrue(result["protected_unchanged"])
        self.assertTrue(result["cleanup_errors"])

    def test_changed_protected_file_revokes_eligibility(self):
        with patch.object(v, "hash_all", return_value={**self.before, "p2.dump": "b" * 64}):
            code, result, _ = self.go()
        self.assertEqual(code, 1)
        self.assertFalse(result["eligible_for_t24_snapshot_rehearsal"])


if __name__ == "__main__":
    unittest.main()
