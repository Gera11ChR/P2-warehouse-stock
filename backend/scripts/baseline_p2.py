"""Baseline y comparación de integridad para el cutover de `p2` (T24).

Registra, en una transacción REPEATABLE READ READ ONLY, el estado medible de
una base operativa y lo compara contra otro registro:

* esquema: tablas, columnas (orden lógico denso, tipo, nulabilidad, default),
  constraints (definición NO pretty + banderas validated/enforced/no_inherit),
  índices, triggers, vistas y funciones;
* datos: filas y huella SHA-256 del multiconjunto de filas por tabla,
  secuencias, ledger (conteo y huella ORDENADA por id de `auditoria_eventos`,
  `actas_reportes`, `actividades_reportes`), saldos de stock (no negativos) y
  movimientos por estado.

La comparación permite únicamente los cambios aditivos documentados de la
migración 0031 (`equipos_integrantes.account_id uuid NULL` y su índice) y
la revisión de Alembic; con ``strict`` no permite ninguno (prueba de
rollback por restauración). Los CHECK de DIEZ constraints nombrados pueden
diferir en texto pero ser semánticamente idénticos (misma columna, mismas
banderas y el dominio de literales aprobado): esa equivalencia se declara
siempre de forma explícita en el resultado, nunca se aplica en silencio, y
cualquier otra diferencia sigue fallando.

El archivo contiene solo metadatos y huellas; nunca valores de filas.
No importa la aplicación ni cambia nada en la base: solo SELECT.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from typing import Any, Mapping

FORMAT_VERSION = 1
LEDGER_TABLES = ("auditoria_eventos", "actas_reportes", "actividades_reportes")
STOCK_TABLES = ("inventario_almacen", "inventario_equipos", "inventario_fibra")
EXCLUDED_TABLES = ("alembic_version",)

# Columnas aditivas documentadas (0031): se excluyen de la huella de filas.
IGNORED_ROW_COLUMNS: dict[str, tuple[str, ...]] = {
    "equipos_integrantes": ("account_id",),
}
ADDITIVE_COLUMNS = {("equipos_integrantes", "account_id")}
ADDITIVE_INDEXES = {
    "ix_equipos_integrantes_account_id": (
        "CREATE INDEX ix_equipos_integrantes_account_id "
        "ON public.equipos_integrantes USING btree (account_id)"
    )
}

# Los diez CHECK con representación distinta observada en la copia v2.
SEMANTIC_CHECKS: dict[str, tuple[str, frozenset[str]]] = {
    name: (table, frozenset(labels.split(",")))
    for name, (table, labels) in {
        "ck_actas_reportes_tipo": ("actas_reportes", "ENTREGA,CONSUMO"),
        "ck_importaciones_estado": (
            "historial_importaciones", "COMPLETO,PARCIAL,FALLIDO"),
        "ck_importaciones_formato": ("historial_importaciones", "CSV,XLSX,XML"),
        "ck_movimientos_cabecera_estado": (
            "movimientos_cabecera", "BORRADOR,CONFIRMADO,CANCELADO"),
        "ck_movimientos_cabecera_tipo": ("movimientos_cabecera", "TEAMS,DEVOL"),
        "ck_secciones_tipo": ("secciones", "GENERAL,FO"),
        "ck_seguimientos_estado": ("seguimientos", "ABIERTA,CERRADA"),
        "ck_skus_tipo": ("skus", "GENERAL,FIBRA"),
        "ck_stock_movements_type": (
            "stock_movements",
            "TRANSFER_OUT,TRANSFER_IN,ADJUSTMENT,RECEIPT,DISPATCH"),
        "ck_stock_transfers_status": (
            "stock_transfers",
            "PENDING_APPROVAL,APPROVED,IN_TRANSIT,RECEIVED,REJECTED,CANCELLED"),
    }.items()
}

_LITERAL = re.compile(r"'((?:''|[^'])*)'")
# Dos representaciones equivalentes del mismo `IN (...)`: cast único `ARRAY[..]::text[]`
# y cast por elemento `ARRAY[('L'::varchar)::text, ..]` (re-despliegue de pg_restore).
_SHAPE = re.compile(
    r"CHECK([a-z_][a-z0-9_]*)::text=ANYARRAY\["
    r"('L'::(?:charactervarying|text)(?:,'L'::(?:charactervarying|text))*)\]"
    r"::text\[\]")
_SHAPE_PER_ELEMENT = re.compile(
    r"CHECK([a-z_][a-z0-9_]*)::text=ANYARRAY\["
    r"('L'::(?:charactervarying|text)::text(?:,'L'::(?:charactervarying|text)::text)*)\]")

_SETTINGS = (
    "SET LOCAL search_path = pg_catalog",
    "SET LOCAL statement_timeout = '300s'",
    "SET LOCAL TimeZone = 'UTC'",
    "SET LOCAL DateStyle = 'ISO, YMD'",
    "SET LOCAL IntervalStyle = 'postgres'",
    "SET LOCAL extra_float_digits = 3",
    "SET LOCAL bytea_output = 'hex'",
)

_TABLES_SQL = (
    "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
    "WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p') AND c.relname <> ALL(%s) "
    "ORDER BY c.relname COLLATE \"C\"")
_COLUMNS_SQL = """
SELECT c.relname, a.attname, format_type(a.atttypid, a.atttypmod), a.attnotnull,
       a.attgenerated::text, a.attidentity::text,
       encode(sha256(convert_to(coalesce(pg_get_expr(d.adbin, d.adrelid), ''), 'UTF8')), 'hex')
FROM pg_attribute a
JOIN pg_class c ON c.oid = a.attrelid
JOIN pg_namespace n ON n.oid = c.relnamespace
LEFT JOIN pg_attrdef d ON d.adrelid = a.attrelid AND d.adnum = a.attnum
WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p') AND a.attnum > 0
  AND NOT a.attisdropped AND c.relname <> ALL(%s)
ORDER BY c.relname COLLATE "C", a.attnum"""
_CONSTRAINTS_SQL = """
SELECT r.relname, k.conname, k.contype::text, k.convalidated, k.conenforced,
       k.connoinherit, pg_get_constraintdef(k.oid, false), pg_get_constraintdef(k.oid, true)
FROM pg_constraint k
JOIN pg_class r ON r.oid = k.conrelid
JOIN pg_namespace n ON n.oid = r.relnamespace
WHERE n.nspname = 'public' AND r.relname <> ALL(%s)
ORDER BY r.relname COLLATE "C", k.conname COLLATE "C"
"""
_INDEXES_SQL = """
SELECT t.relname, i.relname, pg_get_indexdef(i.oid)
FROM pg_index x JOIN pg_class i ON i.oid = x.indexrelid
JOIN pg_class t ON t.oid = x.indrelid JOIN pg_namespace n ON n.oid = t.relnamespace
WHERE n.nspname = 'public' AND t.relname <> ALL(%s)
ORDER BY i.relname COLLATE "C"
"""
_TRIGGERS_SQL = """
SELECT c.relname, t.tgname, pg_get_triggerdef(t.oid), t.tgenabled::text
FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public' AND NOT t.tgisinternal
ORDER BY c.relname COLLATE "C", t.tgname COLLATE "C"
"""
_VIEWS_SQL = """
SELECT c.relname, pg_get_viewdef(c.oid, false)
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public' AND c.relkind IN ('v', 'm')
ORDER BY c.relname COLLATE "C"
"""
_FUNCTIONS_SQL = """
SELECT p.proname || '(' || pg_get_function_identity_arguments(p.oid) || ')',
       encode(sha256(convert_to(pg_get_functiondef(p.oid), 'UTF8')), 'hex')
FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
WHERE n.nspname = 'public' AND p.prokind IN ('f', 'p')
ORDER BY p.proname COLLATE "C", p.oid
"""
_SEQUENCES_SQL = (
    "SELECT sequencename, last_value::text FROM pg_sequences "
    "WHERE schemaname = 'public' ORDER BY sequencename COLLATE \"C\"")
_ROWS_SQL = """
SELECT count(*), encode(sha256(convert_to(coalesce(
    string_agg(h, '' ORDER BY h COLLATE "C"), ''), 'UTF8')), 'hex')
FROM (SELECT encode(sha256(convert_to((to_jsonb(t) - %s::text[])::text, 'UTF8')), 'hex') h
      FROM public.{table} t) hashed"""
_LEDGER_SQL = """
SELECT count(*), encode(sha256(convert_to(coalesce(
    string_agg(to_jsonb(t)::text, E'\\n' ORDER BY t.id), ''), 'UTF8')), 'hex')
FROM public.{table} t"""
_STOCK_SQL = (
    "SELECT count(*), coalesce(sum(stock_actual), 0)::text, "
    "coalesce(min(stock_actual), 0)::text FROM public.{table}")
_MOVEMENTS_SQL = (
    "SELECT tipo_movimiento, estado, count(*) FROM public.movimientos_cabecera "
    "GROUP BY tipo_movimiento, estado ORDER BY tipo_movimiento, estado")
_ADDITIVE_DATA_SQL = (
    "SELECT count(*) FROM public.equipos_integrantes WHERE account_id IS NOT NULL")


def _quote(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def signature(definition: str) -> tuple[str, tuple[str, ...]] | None:
    """Forma semántica del único `varchar/text IN (...)` aprobado, o None."""
    skeleton = re.sub(r"[()\s]", "", _LITERAL.sub("'L'", definition))
    match = _SHAPE.fullmatch(skeleton) or _SHAPE_PER_ELEMENT.fullmatch(skeleton)
    values = [v.replace("''", "'") for v in _LITERAL.findall(definition)]
    if match is None or len(values) != len(set(values)):
        return None
    return match[1], tuple(sorted(values))


def capture(conn: Any, *, expect_database: str) -> dict[str, Any]:
    """Captura el baseline con una conexión psycopg (solo SELECT)."""
    with conn.transaction():
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        for statement in _SETTINGS:
            conn.execute(statement)
        row = conn.execute("SELECT current_database()").fetchone()
        if row is None or str(row[0]) != expect_database:
            raise SystemExit("STOP: la base conectada no es la esperada.")
        excluded = list(EXCLUDED_TABLES)

        def fetch(query: str, *params: Any) -> list[tuple[Any, ...]]:
            return conn.execute(query, params).fetchall()

        tables = [str(r[0]) for r in fetch(_TABLES_SQL, excluded)]
        columns: dict[str, list[dict[str, Any]]] = {t: [] for t in tables}
        for table, name, typ, notnull, generated, identity, default in fetch(
                _COLUMNS_SQL, excluded):
            columns[str(table)].append({
                "name": str(name), "type": str(typ), "not_null": bool(notnull),
                "generated": str(generated), "identity": str(identity),
                "default_sha256": str(default)})
        constraints = [
            {"table": str(t), "name": str(n), "type": str(k), "validated": bool(v),
             "enforced": bool(e), "no_inherit": bool(i), "definition": str(d),
             "pretty": str(p)}
            for t, n, k, v, e, i, d, p in fetch(_CONSTRAINTS_SQL, excluded)]
        indexes = [{"table": str(t), "name": str(n), "definition": str(d)}
                   for t, n, d in fetch(_INDEXES_SQL, excluded)]
        triggers = [{"table": str(t), "name": str(n), "definition": str(d),
                     "enabled": str(e)}
                    for t, n, d, e in fetch(_TRIGGERS_SQL)]
        views = [{"name": str(n), "definition": str(d)} for n, d in fetch(_VIEWS_SQL)]
        functions = {str(n): str(h) for n, h in fetch(_FUNCTIONS_SQL)}
        sequences = {str(n): v for n, v in fetch(_SEQUENCES_SQL)}
        rows = {}
        for table in tables:
            count, digest = conn.execute(
                _ROWS_SQL.format(table=_quote(table)),
                (list(IGNORED_ROW_COLUMNS.get(table, ())),)).fetchone()
            rows[table] = {"count": int(count), "sha256": str(digest)}
        ledger = {}
        for table in LEDGER_TABLES:
            count, digest = conn.execute(_LEDGER_SQL.format(table=_quote(table))).fetchone()
            ledger[table] = {"count": int(count), "ordered_sha256": str(digest)}
        stock = {}
        for table in STOCK_TABLES:
            count, total, minimum = conn.execute(
                _STOCK_SQL.format(table=_quote(table))).fetchone()
            stock[table] = {"count": int(count), "sum": str(total),
                            "min": str(minimum), "non_negative": not str(minimum).startswith("-")}
        movements = {f"{t}/{e}": int(c) for t, e, c in fetch(_MOVEMENTS_SQL)}
        has_account = any(c["name"] == "account_id"
                          for c in columns.get("equipos_integrantes", []))
        linked = int(conn.execute(_ADDITIVE_DATA_SQL).fetchone()[0]) if has_account else 0
        revision_row = conn.execute(
            "SELECT version_num FROM public.alembic_version").fetchone()
    return {
        "format": FORMAT_VERSION, "database": expect_database,
        "revision": str(revision_row[0]) if revision_row else None,
        "tables": tables, "columns": columns, "constraints": constraints,
        "indexes": indexes, "triggers": triggers, "views": views,
        "functions": functions, "sequences": sequences, "rows": rows,
        "ledger": ledger, "stock": stock, "movements": movements,
        "additive_data": {"equipos_integrantes.account_id_non_null": linked},
    }


# ---------------------------------------------------------------------------
# Comparación pura
# ---------------------------------------------------------------------------


def _by(items: list[dict[str, Any]], *keys: str) -> dict[tuple[Any, ...], dict[str, Any]]:
    return {tuple(i[k] for k in keys): i for i in items}


def _diff_keyed(label: str, left: Mapping[Any, Any], right: Mapping[Any, Any],
                allowed_extra: set[Any], out: list[str],
                additive: list[str]) -> None:
    for key in sorted(left.keys() - right.keys(), key=str):
        out.append(f"{label} missing in after: {key}")
    for key in sorted(right.keys() - left.keys(), key=str):
        if key in allowed_extra:
            additive.append(f"{label} added (documented 0031): {key}")
        else:
            out.append(f"{label} unexpected in after: {key}")
    for key in sorted(left.keys() & right.keys(), key=str):
        if left[key] != right[key]:
            out.append(f"{label} differs: {key}")


def compare(before: Mapping[str, Any], after: Mapping[str, Any], *,
            strict: bool = False) -> dict[str, Any]:
    """Compara dos baselines. ``strict`` no admite ningún cambio aditivo."""
    differences: list[str] = []
    additive: list[str] = []
    semantic: list[dict[str, Any]] = []
    for side in (before, after):
        if side.get("format") != FORMAT_VERSION:
            differences.append("unsupported baseline format")
            return _result(differences, additive, semantic)
    allowed_cols = set() if strict else ADDITIVE_COLUMNS
    allowed_idx = set() if strict else set(ADDITIVE_INDEXES)

    if before["tables"] != after["tables"]:
        differences.append("table inventory differs")

    for table in sorted(set(before["columns"]) & set(after["columns"])):
        left = {c["name"]: c for c in before["columns"][table]}
        right_cols = after["columns"][table]
        for column in (c for c in right_cols if c["name"] not in left):
            if (table, column["name"]) in allowed_cols and (
                    column["type"] == "uuid" and not column["not_null"]
                    and column["default_sha256"] == _EMPTY_DEFAULT):
                additive.append(
                    f"column added (documented 0031): {table}.{column['name']}")
            else:
                differences.append(
                    f"column unexpected in after: {table}.{column['name']}")
        kept = [c for c in right_cols if c["name"] in left]
        if [c["name"] for c in before["columns"][table]] != [c["name"] for c in kept]:
            differences.append(f"column logical order/inventory differs: {table}")
        for column in kept:
            if left[column["name"]] != column:
                differences.append(
                    f"column definition differs: {table}.{column['name']}")

    ckeys = _by(before["constraints"], "table", "name")
    ckeys_after = _by(after["constraints"], "table", "name")
    for key in sorted(ckeys.keys() - ckeys_after.keys()):
        differences.append(f"constraint missing in after: {key}")
    for key in sorted(ckeys_after.keys() - ckeys.keys()):
        differences.append(f"constraint unexpected in after: {key}")
    for key in sorted(ckeys.keys() & ckeys_after.keys()):
        old, new = ckeys[key], ckeys_after[key]
        flags = ("type", "validated", "enforced", "no_inherit")
        if any(old[f] != new[f] for f in flags):
            differences.append(f"constraint flags differ: {key}")
        elif old["definition"] != new["definition"]:
            name = key[1]
            approved = SEMANTIC_CHECKS.get(name)
            left_sig, right_sig = signature(old["definition"]), signature(new["definition"])
            if (approved is not None and approved[0] == key[0] and old["type"] == "c"
                    and left_sig is not None and left_sig == right_sig
                    and frozenset(left_sig[1]) == approved[1]):
                semantic.append({"table": key[0], "constraint": name,
                                 "column": left_sig[0], "labels": sorted(approved[1]),
                                 "text_differs": True, "semantic_equal": True})
            else:
                differences.append(f"constraint definition differs: {key}")

    _diff_keyed("index", {i["name"]: i for i in before["indexes"]},
                {i["name"]: i for i in after["indexes"]}, allowed_idx, differences, additive)
    for name in ADDITIVE_INDEXES:
        added = {i["name"]: i for i in after["indexes"]}.get(name)
        if (not strict and name not in {i["name"] for i in before["indexes"]}
                and added is not None and added["definition"] != ADDITIVE_INDEXES[name]):
            differences.append(f"documented additive index has an unexpected definition: {name}")
    _diff_keyed("trigger", _by(before["triggers"], "table", "name"),
                _by(after["triggers"], "table", "name"), set(), differences, additive)
    _diff_keyed("view", _by(before["views"], "name"), _by(after["views"], "name"),
                set(), differences, additive)
    if before["functions"] != after["functions"]:
        differences.append("function definitions differ")
    if before["sequences"] != after["sequences"]:
        differences.append("sequence values differ")
    if before["rows"] != after["rows"]:
        differences.append("row counts or row-multiset hashes differ: " + ", ".join(
            sorted(t for t in set(before["rows"]) | set(after["rows"])
                   if before["rows"].get(t) != after["rows"].get(t))))
    if before["ledger"] != after["ledger"]:
        differences.append("ledger count or ordered hash differs")
    if before["stock"] != after["stock"]:
        differences.append("stock balances differ")
    if not all(v["non_negative"] for v in after["stock"].values()):
        differences.append("negative stock balance present")
    if before["movements"] != after["movements"]:
        differences.append("movement counts by type/state differ")
    if before.get("revision") != after.get("revision") and (
            strict or (before.get("revision"), after.get("revision")) != ("0030", "0031")):
        differences.append("alembic revision differs beyond the documented 0030->0031")
    linked_before = before["additive_data"]["equipos_integrantes.account_id_non_null"]
    linked_after = after["additive_data"]["equipos_integrantes.account_id_non_null"]
    if strict and linked_before != linked_after:
        differences.append("account_id link count differs")
    return _result(differences, additive, semantic,
                   links={"before": linked_before, "after": linked_after})


_EMPTY_DEFAULT = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


def _result(differences: list[str], additive: list[str],
            semantic: list[dict[str, Any]], **extra: Any) -> dict[str, Any]:
    return {"passed": not differences, "differences": differences,
            "documented_additive_changes": additive,
            "semantic_check_equivalences": semantic, **extra}


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _write_new(path: str, value: Mapping[str, Any]) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=True, indent=2, sort_keys=True)
        stream.write("\n")


def _load(path: str) -> dict[str, Any]:
    with open(path, "r", encoding="utf-8") as stream:
        return json.load(stream)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    cap = sub.add_parser("capture", help="registra el baseline (solo lectura)")
    cap.add_argument("--url", required=True)
    cap.add_argument("--expect-database", required=True)
    cap.add_argument("--out", required=True)
    cmp_ = sub.add_parser("compare", help="compara dos baselines")
    cmp_.add_argument("before")
    cmp_.add_argument("after")
    cmp_.add_argument("--strict", action="store_true",
                      help="sin cambios aditivos (prueba de rollback)")
    args = parser.parse_args(argv)
    if args.command == "capture":
        import psycopg
        from sqlalchemy.engine import make_url
        url = make_url(args.url).set(drivername="postgresql").render_as_string(
            hide_password=False)
        with psycopg.connect(url, autocommit=True) as conn:
            result = capture(conn, expect_database=args.expect_database)
        _write_new(args.out, result)
        print(f"Baseline written: {args.out} (tables={len(result['tables'])})")
        return 0
    outcome = compare(_load(args.before), _load(args.after), strict=args.strict)
    print(json.dumps(outcome, ensure_ascii=True, indent=2))
    return 0 if outcome["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
