"""T24 — `scripts/baseline_p2.py`: comparación pura de baselines.

Sin base de datos: ejercita la lógica de comparación con baselines
sintéticos (aditivos documentados de 0031, modo estricto de rollback y la
equivalencia semántica acotada de los diez CHECK nombrados).
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
from pathlib import Path
from typing import Any

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "baseline_p2.py"
_spec = importlib.util.spec_from_file_location("baseline_p2", SCRIPT)
assert _spec and _spec.loader
b = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(b)

EMPTY = hashlib.sha256(b"").hexdigest()


def varchar_in(column: str, labels: list[str]) -> str:
    items = ", ".join(f"'{x}'::character varying" for x in labels)
    return f"CHECK (((({column})::text = ANY ((ARRAY[{items}])::text[]))))"


def baseline(revision: str = "0030") -> dict[str, Any]:
    col = lambda name, typ="integer": {  # noqa: E731
        "name": name, "type": typ, "not_null": False, "generated": "",
        "identity": "", "default_sha256": EMPTY}
    return {
        "format": 1, "database": "x", "revision": revision,
        "tables": ["equipos_integrantes", "secciones"],
        "columns": {
            "equipos_integrantes": [col("id"), col("usuario", "text")],
            "secciones": [col("almacen_id"), col("tipo", "character varying(20)")],
        },
        "constraints": [{
            "table": "secciones", "name": "ck_secciones_tipo", "type": "c",
            "validated": True, "enforced": True, "no_inherit": False,
            "definition": varchar_in("tipo", ["GENERAL", "FO"]),
            "pretty": "p"}],
        "indexes": [{"table": "secciones", "name": "ix_a", "definition": "CREATE INDEX ix_a"}],
        "triggers": [], "views": [], "functions": {"fn()": "a" * 64},
        "sequences": {"s": "5"},
        "rows": {"equipos_integrantes": {"count": 2, "sha256": "b" * 64},
                 "secciones": {"count": 1, "sha256": "c" * 64}},
        "ledger": {t: {"count": 3, "ordered_sha256": "d" * 64} for t in b.LEDGER_TABLES},
        "stock": {t: {"count": 1, "sum": "4.000", "min": "4.000", "non_negative": True}
                  for t in b.STOCK_TABLES},
        "movements": {"TEAMS/CONFIRMADO": 2},
        "additive_data": {"equipos_integrantes.account_id_non_null": 0},
    }


def after_0031() -> dict[str, Any]:
    new = baseline("0031")
    new["columns"]["equipos_integrantes"].append(
        {"name": "account_id", "type": "uuid", "not_null": False, "generated": "",
         "identity": "", "default_sha256": EMPTY})
    new["indexes"].append({
        "table": "equipos_integrantes", "name": "ix_equipos_integrantes_account_id",
        "definition": b.ADDITIVE_INDEXES["ix_equipos_integrantes_account_id"]})
    return new


def test_identical_baselines_pass_and_strict_passes() -> None:
    assert b.compare(baseline(), baseline())["passed"]
    assert b.compare(baseline(), baseline(), strict=True)["passed"]


def test_documented_0031_additions_pass_and_are_listed() -> None:
    result = b.compare(baseline(), after_0031())
    assert result["passed"], result["differences"]
    assert len(result["documented_additive_changes"]) == 2


def test_strict_mode_rejects_even_the_documented_additions() -> None:
    result = b.compare(baseline(), after_0031(), strict=True)
    assert not result["passed"]


def test_strict_mode_rejects_the_additive_column_on_its_own() -> None:
    after = after_0031()
    after["indexes"].pop()  # solo la columna difiere
    after["revision"] = "0030"
    assert b.compare(baseline(), after)["passed"]  # modo normal: permitido
    result = b.compare(baseline(), after, strict=True)
    assert not result["passed"]
    assert any("column unexpected" in d for d in result["differences"])


def test_additive_column_must_match_the_documented_shape() -> None:
    for mutate in (
        lambda c: c.update(type="text"),
        lambda c: c.update(not_null=True),
        lambda c: c.update(default_sha256="e" * 64),
    ):
        after = after_0031()
        mutate(after["columns"]["equipos_integrantes"][-1])
        assert not b.compare(baseline(), after)["passed"]
    after = after_0031()
    after["columns"]["secciones"].append(
        {"name": "extra", "type": "integer", "not_null": False, "generated": "",
         "identity": "", "default_sha256": EMPTY})
    assert not b.compare(baseline(), after)["passed"]


def test_additive_index_definition_is_checked() -> None:
    after = after_0031()
    after["indexes"][-1]["definition"] += " WHERE false"
    assert not b.compare(baseline(), after)["passed"]


@pytest.mark.parametrize("path,value", [
    (("rows", "secciones"), {"count": 1, "sha256": "0" * 64}),
    (("ledger", "auditoria_eventos"), {"count": 4, "ordered_sha256": "d" * 64}),
    (("ledger", "actas_reportes"), {"count": 3, "ordered_sha256": "e" * 64}),
    (("stock", "inventario_fibra"), {"count": 1, "sum": "5.000", "min": "5.000", "non_negative": True}),
    (("movements", "TEAMS/CONFIRMADO"), 3),
    (("sequences", "s"), "6"),
    (("functions", "fn()"), "f" * 64),
])
def test_data_and_logic_differences_fail(path: tuple[str, str], value: Any) -> None:
    after = after_0031()
    after[path[0]][path[1]] = value
    assert not b.compare(baseline(), after)["passed"]


def test_row_hash_ignores_only_the_documented_column_in_comparison_inputs() -> None:
    assert b.IGNORED_ROW_COLUMNS == {"equipos_integrantes": ("account_id",)}


def test_negative_stock_fails() -> None:
    after = after_0031()
    after["stock"]["inventario_almacen"].update(min="-1.000", non_negative=False)
    assert not b.compare(baseline(), after)["passed"]


def test_logical_column_order_and_definition_changes_fail() -> None:
    after = after_0031()
    after["columns"]["secciones"].reverse()
    assert not b.compare(baseline(), after)["passed"]
    after = after_0031()
    after["columns"]["secciones"][1]["type"] = "text"
    assert not b.compare(baseline(), after)["passed"]


def test_physical_ordinal_gaps_are_not_part_of_the_comparison() -> None:
    # El baseline guarda solo el orden lógico denso: huecos de columnas
    # eliminadas no pueden producir diferencias.
    assert all("ordinal" not in key for c in baseline()["columns"]["secciones"] for key in c)


def test_revision_difference_is_only_allowed_0030_to_0031() -> None:
    other = after_0031()
    other["revision"] = "0029"
    assert not b.compare(baseline(), other)["passed"]


# ---- equivalencia semántica acotada de los CHECK nombrados ----------------


def restored_variant() -> dict[str, Any]:
    after = after_0031()
    after["constraints"][0]["definition"] = (
        "CHECK ((tipo)::text = ANY (ARRAY['FO'::character varying, "
        "'GENERAL'::character varying]::text[]))")
    return after


def test_named_check_text_difference_is_reported_as_explicit_semantic_equivalence() -> None:
    result = b.compare(baseline(), restored_variant())
    assert result["passed"], result["differences"]
    assert result["semantic_check_equivalences"] == [{
        "table": "secciones", "constraint": "ck_secciones_tipo", "column": "tipo",
        "labels": ["FO", "GENERAL"], "text_differs": True, "semantic_equal": True}]


def test_semantic_equivalence_never_applies_to_unnamed_constraints() -> None:
    before, after = baseline(), restored_variant()
    for side in (before, after):
        side["constraints"][0]["name"] = "ck_otro"
    assert not b.compare(before, after)["passed"]


def test_semantic_equivalence_requires_the_approved_literal_domain() -> None:
    before = baseline()
    before["constraints"][0]["definition"] = varchar_in("tipo", ["GENERAL", "FO", "X"])
    after = restored_variant()
    after["constraints"][0]["definition"] = (
        "CHECK ((tipo)::text = ANY (ARRAY['FO'::character varying, 'GENERAL'::character varying, "
        "'X'::character varying]::text[]))")
    assert not b.compare(before, after)["passed"]


@pytest.mark.parametrize("definition", [
    "CHECK ((tipo)::text = ANY (ARRAY['FO'::character varying]::text[]))",
    "CHECK ((estado)::text = ANY (ARRAY['FO'::character varying, 'GENERAL'::character varying]::text[]))",
    "CHECK (((tipo)::text = 'FO'::text) OR ((tipo)::text = 'GENERAL'::text))",
    "CHECK ((tipo)::text <> ALL (ARRAY['FO'::character varying, 'GENERAL'::character varying]::text[]))",
])
def test_semantic_equivalence_rejects_other_shapes_columns_and_domains(definition: str) -> None:
    after = after_0031()
    after["constraints"][0]["definition"] = definition
    assert not b.compare(baseline(), after)["passed"]


@pytest.mark.parametrize("flag", ["validated", "enforced", "no_inherit", "type"])
def test_flag_differences_fail_even_when_text_is_semantically_equal(flag: str) -> None:
    after = restored_variant()
    after["constraints"][0][flag] = "x" if flag == "type" else not after["constraints"][0][flag]
    assert not b.compare(baseline(), after)["passed"]


def test_missing_or_extra_constraints_fail() -> None:
    after = after_0031()
    after["constraints"] = []
    assert not b.compare(baseline(), after)["passed"]
    after = after_0031()
    after["constraints"].append({**after["constraints"][0], "name": "ck_nuevo"})
    assert not b.compare(baseline(), after)["passed"]


def test_pretty_text_is_audit_data_only() -> None:
    after = after_0031()
    after["constraints"][0]["pretty"] = "different pretty text"
    assert b.compare(baseline(), after)["passed"]


def test_ten_named_checks_and_signature_shape() -> None:
    assert len(b.SEMANTIC_CHECKS) == 10
    assert b.SEMANTIC_CHECKS["ck_secciones_tipo"][1] == {"GENERAL", "FO"}
    assert b.signature(varchar_in("tipo", ["A", "B"])) == ("tipo", ("A", "B"))
    assert b.signature(varchar_in("tipo", ["A", "A"])) is None


def test_unsupported_format_fails_closed() -> None:
    other = baseline()
    other["format"] = 2
    assert not b.compare(baseline(), other)["passed"]


# ---- seguridad estática y CLI ----------------------------------------------


def test_capture_sql_is_read_only_and_never_exposes_row_values() -> None:
    source = SCRIPT.read_text()
    assert "READ ONLY" in source and "REPEATABLE READ" in source
    statements = " ".join(
        getattr(b, name) for name in dir(b) if name.endswith("_SQL") and isinstance(getattr(b, name), str))
    assert re.search(r"\b(INSERT|UPDATE|DELETE|TRUNCATE|DROP|ALTER|CREATE|GRANT|COPY)\b", statements) is None
    assert "p2_backup_ro" not in source and "5432" not in source


def test_cli_compare_exit_codes_and_files_are_private(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    left, right = tmp_path / "a.json", tmp_path / "b.json"
    left.write_text(json.dumps(baseline()))
    right.write_text(json.dumps(after_0031()))
    assert b.main(["compare", str(left), str(right)]) == 0
    assert b.main(["compare", str(left), str(right), "--strict"]) == 1
    out = tmp_path / "new.json"
    b._write_new(str(out), baseline())
    assert oct(out.stat().st_mode & 0o777) == "0o600"
    with pytest.raises(FileExistsError):
        b._write_new(str(out), baseline())
    capsys.readouterr()


def test_baseline_does_not_import_the_application() -> None:
    assert "from app" not in SCRIPT.read_text() and "import app" not in SCRIPT.read_text()


PER_ELEMENT = ("CHECK (((tipo)::text = ANY (ARRAY[('GENERAL'::character varying)::text, "
               "('FO'::character varying)::text])))")


def test_pg_restore_per_element_cast_rendering_is_an_explicit_semantic_equivalence() -> None:
    after = after_0031()
    after["constraints"][0]["definition"] = PER_ELEMENT
    result = b.compare(baseline(), after)
    assert result["passed"] and result["semantic_check_equivalences"][0]["constraint"] == "ck_secciones_tipo"
    assert not b.compare(baseline(), after, strict=True)["passed"]  # strict sigue rechazando 0031


@pytest.mark.parametrize("definition", [
    PER_ELEMENT.replace("'FO'", "'XX'"),                      # dominio no aprobado
    PER_ELEMENT.replace("(tipo)", "(estado)"),                # otra columna
    PER_ELEMENT.replace("('FO'::character varying)::text", "('FO'::character varying)"),  # forma mixta
    PER_ELEMENT.replace("= ANY", "<> ALL"),                   # semántica distinta
    PER_ELEMENT.replace("'GENERAL'::character varying)::text,", "'GENERAL'::character varying)::text, ('FO'::character varying)::text,"),
])
def test_per_element_rendering_rejects_other_domains_columns_and_operators(definition: str) -> None:
    after = after_0031()
    after["constraints"][0]["definition"] = definition
    assert not b.compare(baseline(), after)["passed"]
