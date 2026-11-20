#!/usr/bin/env bash
sudo -u postgres /usr/bin/env -i \
  PATH=/usr/lib/postgresql/18/bin:/usr/bin:/bin \
  LC_ALL=C.UTF-8 \
  PGPASSFILE=/nonexistent/t24-no-password-file \
  PGCONNECT_TIMEOUT=5 \
  PGOPTIONS='-c default_transaction_read_only=on' \
  /usr/bin/python3 -B - <<'PY'
import hashlib
import json
import os
import pwd
import re
import stat
import subprocess

ROOT = "/var/lib/postgresql/t24-actor-discovery-v2"
BIN = "/usr/lib/postgresql/18/bin/"
TARGETS = {
    "ck_actas_reportes_tipo": ("actas_reportes", "ENTREGA,CONSUMO"),
    "ck_importaciones_estado": ("historial_importaciones", "COMPLETO,PARCIAL,FALLIDO"),
    "ck_importaciones_formato": ("historial_importaciones", "CSV,XLSX,XML"),
    "ck_movimientos_cabecera_estado": ("movimientos_cabecera", "BORRADOR,CONFIRMADO,CANCELADO"),
    "ck_movimientos_cabecera_tipo": ("movimientos_cabecera", "TEAMS,DEVOL"),
    "ck_secciones_tipo": ("secciones", "GENERAL,FO"),
    "ck_seguimientos_estado": ("seguimientos", "ABIERTA,CERRADA"),
    "ck_skus_tipo": ("skus", "GENERAL,FIBRA"),
    "ck_stock_movements_type": ("stock_movements", "TRANSFER_OUT,TRANSFER_IN,ADJUSTMENT,RECEIPT,DISPATCH"),
    "ck_stock_transfers_status": ("stock_transfers", "PENDING_APPROVAL,APPROVED,IN_TRANSIT,RECEIVED,REJECTED,CANCELLED"),
}

def require(ok, message):
    if not ok:
        raise SystemExit("STOP: " + message)

def run(tool, args, payload):
    result = subprocess.run(
        [BIN + tool, *args], input=payload,
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=30
    )
    require(result.returncode == 0,
            tool + " failed; database/error details suppressed.")
    return result.stdout

def main():
    require(pwd.getpwuid(os.geteuid()).pw_name == "postgres",
            "expected OS operator postgres.")
    directory = os.open(ROOT, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(directory)
        require(info.st_uid == os.geteuid()
                and stat.S_IMODE(info.st_mode) == 0o700,
                "unexpected workspace ownership or permissions.")

        def read_private(filename, limit):
            fd = os.open(filename, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                         dir_fd=directory)
            with os.fdopen(fd, "rb") as stream:
                info = os.fstat(stream.fileno())
                require(stat.S_ISREG(info.st_mode)
                        and info.st_uid == os.geteuid()
                        and stat.S_IMODE(info.st_mode) == 0o600
                        and info.st_size <= limit,
                        "unexpected protected-artifact metadata.")
                data = stream.read(limit + 1)
                require(len(data) <= limit, "artifact exceeds inspection bound.")
                return data

        evidence = json.loads(read_private("execution_evidence.json", 1048576))
        source = json.loads(read_private("source_baseline.json", 16777216))
        restored = json.loads(read_private("restored_baseline.json", 16777216))
        archive = read_private("p2.dump", 33554432)
    finally:
        os.close(directory)

    require(hashlib.sha256(archive).hexdigest() == evidence.get("archive_sha256"),
            "archive does not match its recorded SHA-256.")

    profiles = []
    for table in ("inventario_fibra", "seguimiento_items", "skus"):
        left = sorted(
            [c for c in source["columns"] if c["table_name"] == table],
            key=lambda c: c["ordinal_position"])
        right = sorted(
            [c for c in restored["columns"] if c["table_name"] == table],
            key=lambda c: c["ordinal_position"])
        left_names = [c["column_name"] for c in left]
        right_names = [c["column_name"] for c in right]
        require(left_names == right_names,
                "visible column order differs for " + table + ".")
        right_by_name = {c["column_name"]: c for c in right}
        profiles.append({
            "table": table,
            "visible_column_order_equal": True,
            "physical_position_differences": [
                {"column": c["column_name"],
                 "source_position": c["ordinal_position"],
                 "restored_position": right_by_name[c["column_name"]]["ordinal_position"],
                 "logical_position": rank}
                for rank, c in enumerate(left, 1)
                if c["ordinal_position"] != right_by_name[c["column_name"]]["ordinal_position"]
            ],
        })

    tables = sorted({table for table, _ in TARGETS.values()})
    ddl = run("pg_restore", [
        "--file=-",
        "--schema-only", "--section=pre-data",
        "--no-owner", "--no-privileges", "--schema=public",
        *["--table=" + table for table in tables],
    ], archive).decode("utf-8")

    archived = {}
    for constraint in TARGETS:
        matches = re.findall(
            r"(?m)^[ \t]+CONSTRAINT " + re.escape(constraint)
            + r"[ \t]+(CHECK[^\r\n]*)$", ddl)
        require(len(matches) == 1,
                "target CHECK extraction is absent or ambiguous: " + constraint)
        definition = matches[0].strip().removesuffix(",")
        require(definition.count("(") == definition.count(")"),
                "target CHECK requires a different bounded extraction method.")
        archived[constraint] = definition

    names = ",".join("'" + name + "'" for name in TARGETS)
    sql = f"""
BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL search_path=pg_catalog;
SET LOCAL statement_timeout='15s';
SET LOCAL lock_timeout='2s';
SELECT json_build_object(
 'source_ok',
   current_database()='p2'
   AND (SELECT oid FROM pg_database WHERE datname=current_database())=21625
   AND current_setting('data_directory')='/var/lib/postgresql/18/main'
   AND (SELECT system_identifier::text FROM pg_control_system())='7675862123398147199',
 'checks', (
   SELECT json_agg(json_build_object(
     'table',r.relname,'name',c.conname,
     'validated',c.convalidated,'enforced',c.conenforced,
     'no_inherit',c.connoinherit,
     'pretty',pg_get_constraintdef(c.oid,true),
     'plain',pg_get_constraintdef(c.oid,false)
   ) ORDER BY c.conname)
   FROM pg_constraint c
   JOIN pg_class r ON r.oid=c.conrelid
   JOIN pg_namespace n ON n.oid=r.relnamespace
   WHERE n.nspname='public' AND c.contype='c'
     AND c.conname IN ({names})
 ));
ROLLBACK;
"""
    result = json.loads(run("psql", [
        "-X", "-w", "-qAt", "-v", "ON_ERROR_STOP=1",
        "-v", "VERBOSITY=sqlstate", "-v", "SHOW_CONTEXT=never",
        "-h", "/var/run/postgresql", "-p", "5432", "-U", "postgres", "-d", "p2",
    ], sql.encode("utf-8")))
    require(result.get("source_ok") is True, "unexpected source identity.")
    checks = result.get("checks")
    require(isinstance(checks, list) and len(checks) == len(TARGETS),
            "unexpected targeted CHECK inventory.")

    source_hashes = {x["name"]: x["hash"] for x in source["structure"]
                     if x["kind"] == "constraint"}
    restored_hashes = {x["name"]: x["hash"] for x in restored["structure"]
                       if x["kind"] == "constraint"}
    comparisons = []
    seen = set()
    for check in checks:
        name = check["name"]
        require(name in TARGETS and name not in seen,
                "unexpected or duplicated CHECK identity.")
        seen.add(name)
        table, labels = TARGETS[name]
        require(check["table"] == table, "unexpected CHECK table.")
        key = "public." + table + "." + name
        digest = hashlib.sha256(check["pretty"].encode("utf-8")).hexdigest()
        require(digest == source_hashes.get(key),
                "current source CHECK no longer matches saved evidence: " + name)

        allowed = set(labels.split(","))
        for definition in (check["pretty"], check["plain"], archived[name]):
            literals = re.findall(r"'((?:''|[^'])*)'", definition)
            require(all(value.replace("''", "'") in allowed for value in literals),
                    "unexpected CHECK literal; definition withheld: " + name)

        comparisons.append({
            "table": table, "constraint": name,
            "source_definition_matches_saved_fingerprint": True,
            "restored_fingerprint_equals_source": restored_hashes.get(key) == digest,
            "source_pretty_definition": check["pretty"],
            "archive_check_definition": archived[name],
            "archive_text_equals_source_nonpretty": archived[name] == check["plain"],
            "source_validated": check["validated"],
            "source_enforced": check["enforced"],
            "source_no_inherit": check["no_inherit"],
        })

    print(json.dumps({
        "archive_matches_recorded_sha256": True,
        "column_order_profiles": profiles,
        "generated_columns_in_saved_source_metadata": [
            {"table": c["table_name"], "column": c["column_name"]}
            for c in source["columns"] if c["is_generated"] != "NEVER"
        ],
        "targeted_checks": comparisons,
        "restored_constraint_definitions_read_back": False,
        "no_schema_sql_was_executed": True,
    }, ensure_ascii=True, indent=2))

try:
    main()
except Exception:
    raise SystemExit(
        "STOP: targeted metadata inspection could not complete; details suppressed."
    ) from None
PY
