"""Owner-run metadata-only reconciliation of the ten v2 CHECK differences.

No import executes PostgreSQL. main() is for separately authorized owner use.
The original read-back helper is SHA-256 pinned and never modified. Results
qualify only the retained snapshot for T24 rehearsal, not production recovery,
cutover, or rollback proof. Unknown expression shapes fail closed.
"""

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import signal


HELPER = Path(__file__).resolve().with_name("t24_v2_check_readback.py")
HELPER_SHA256 = "80368a7954cfea8bf251dc755908f92de1869664d1311ec62eacae0f9f907520"
if hashlib.sha256(HELPER.read_bytes()).hexdigest() != HELPER_SHA256:
    raise RuntimeError("STOP: original read-back helper hash mismatch")
_spec = importlib.util.spec_from_file_location("t24_pinned_readback", HELPER)
rb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rb)

ROOT = rb.ROOT
PROTECTED = (*rb.PROTECTED, "readback_evidence.json", "readback_postgres.log",
             "actor_inventory.json", "inventory_postgres.log")
PREVIOUS_RESULT = "check_verification.json"
RETRY1_RESULT = "check_verification_retry1.json"
FAILED_RESULTS = {
    PREVIOUS_RESULT: "ck_stock_movements_type: CHECK column/literal domain differs",
    RETRY1_RESULT: "ck_actas_reportes_tipo: CHECK array contains a nonliteral",
}
PREVIOUS_LOGS = {
    "check_verification_postgres.log": PREVIOUS_RESULT,
    "check_verification_retry1_postgres.log": RETRY1_RESULT,
}
LOG = "check_verification_retry2_postgres.log"
RESULT = "check_verification_retry2.json"
TARGETS = {
    name: (table, {
        "ck_importaciones_formato": "formato",
        "ck_importaciones_estado": "estado",
        "ck_movimientos_cabecera_tipo": "tipo_movimiento",
        "ck_movimientos_cabecera_estado": "estado",
        "ck_seguimientos_estado": "estado",
        "ck_stock_movements_type": "movement_type",
        "ck_stock_transfers_status": "status",
    }.get(name, "tipo"), frozenset(labels.split(",")))
    for name, (table, labels) in rb.TARGETS.items()
}
require = rb.require
Blocked = rb.Blocked

# Parse the complete deparse, preserving grouping and cast placement. No SQL
# evaluation, broad normalization, or deletion of parentheses is involved.
TOKEN = re.compile(r"\s*(::|'(?:''|[^'])*'|\"(?:\"\"|[^\"])*\"|[A-Za-z_][A-Za-z_0-9]*|[=(),\[\]])")


def expression(text):
    require(isinstance(text, str) and len(text) < 16384, "invalid CHECK expression")
    tokens, pos = [], 0
    while pos < len(text.rstrip()):
        match = TOKEN.match(text, pos)
        require(match is not None, "unsupported CHECK token")
        tokens.append(match[1])
        pos = match.end()
    at = 0

    def take(expected=None):
        nonlocal at
        require(at < len(tokens), "truncated CHECK expression")
        value = tokens[at]
        at += 1
        require(expected is None or value.upper() == expected, "unexpected CHECK grammar")
        return value

    def peek(value):
        return at < len(tokens) and tokens[at].upper() == value

    def expr(depth=0):
        require(depth < 40, "CHECK nesting exceeds bound")
        if peek("("):
            take("(")
            node = expr(depth + 1)
            take(")")
        elif peek("ARRAY"):
            take("ARRAY")
            take("[")
            values = [expr(depth + 1)]
            while peek(","):
                take(",")
                values.append(expr(depth + 1))
            take("]")
            node = ("array", tuple(values))
        elif peek("ANY"):
            take("ANY")
            take("(")
            node = ("any", expr(depth + 1))
            take(")")
        else:
            value = take()
            if value.startswith("'"):
                node = ("literal", value[1:-1].replace("''", "'"))
            else:
                require(bool(re.fullmatch(r'[a-z_][a-z_0-9]*|"[a-z_][a-z_0-9]*"', value)),
                        "unsupported CHECK reference")
                node = ("column", value.strip('"'))
        while peek("::"):
            take("::")
            typ = take().lower()
            if typ == "character":
                take("VARYING")
                typ = "varchar"
            if peek("["):
                take("[")
                take("]")
                typ += "[]"
            require(typ in {"text", "varchar", "text[]", "varchar[]"},
                    "unapproved CHECK cast")
            node = ("cast", node, typ)
        if peek("="):
            take("=")
            node = ("equal", node, expr(depth + 1))
        return node

    take("CHECK")
    take("(")
    node = expr()
    take(")")
    require(at == len(tokens), "trailing CHECK expression")
    require(node[0] == "equal" and node[2][0] == "any", "CHECK must be equality ANY")
    left, right = node[1], node[2][1]
    if left[0] == "cast":
        require(left[2] == "text", "column cast is not text")
        left = left[1]
    require(left[0] == "column", "CHECK does not reference a single column")
    if right[0] == "cast":
        require(right[2] == "text[]", "array cast is not text[]")
        right = right[1]
    require(right[0] == "array", "CHECK RHS is not a constant array")
    labels = []
    for value in right[1]:
        # The only additional scalar chain approved is text(varchar(literal)).
        if (value[0] == "cast" and value[2] == "text" and value[1][0] == "cast"
                and value[1][2] == "varchar" and value[1][1][0] == "literal"):
            value = value[1]
        if value[0] == "cast":
            require(value[2] in {"varchar", "text"}, "literal cast is not text/varchar")
            value = value[1]
        require(value[0] == "literal", "CHECK array contains a nonliteral")
        labels.append(value[1])
    require(len(labels) == len(set(labels)), "duplicate CHECK literal")
    return left[1], frozenset(labels)


# Only the stored ScalarArrayOpExpr (= ANY) root is allowed. Resolve its actual
# operator/function and input collation from the catalogs, not from its name.
ROOT_NODE = re.compile(
    r"^\{SCALARARRAYOPEXPR :opno ([0-9]+) :opfuncid ([0-9]+) "
    r":hashfuncid 0 :negfuncid 0 :useOr true :inputcollid ([0-9]+) :args ")
COLLATION = """json_build_object(
 'namespace',cn.nspname,'name',co.collname,'provider',co.collprovider,
 'deterministic',co.collisdeterministic,'encoding',co.collencoding,
 'collate',co.collcollate,'ctype',co.collctype,'locale',co.colllocale,
 'rules',co.collicurules,'version',co.collversion,
 'actual_version',pg_collation_actual_version(co.oid),
 'database',CASE WHEN co.collprovider='d' THEN (
  SELECT json_build_object('provider',d.datlocprovider,'encoding',d.encoding,
   'collate',d.datcollate,'ctype',d.datctype,'locale',d.datlocale,
   'version',d.datcollversion,'actual_version',pg_database_collation_actual_version(d.oid))
  FROM pg_database d WHERE d.datname=current_database()) ELSE NULL END)"""
CHECKS_SQL = r"""SELECT json_agg(json_build_object(
 'schema',n.nspname,'table',r.relname,'name',c.conname,'type',c.contype,
 'validated',c.convalidated,'enforced',c.conenforced,'no_inherit',c.connoinherit,
 'plain',pg_get_constraintdef(c.oid,false),'pretty',pg_get_constraintdef(c.oid,true),
 'tree',c.conbin::text,
 'columns',(SELECT json_agg(json_build_object('name',a.attname,
   'type_schema',tn.nspname,'type',ty.typname,'typmod',a.atttypmod,
   'not_null',a.attnotnull,'collation_oid',a.attcollation::bigint)
   ORDER BY a.attnum)
   FROM pg_attribute a JOIN pg_type ty ON ty.oid=a.atttypid
   JOIN pg_namespace tn ON tn.oid=ty.typnamespace
   WHERE a.attrelid=c.conrelid AND a.attnum=ANY(c.conkey) AND NOT a.attisdropped),
 'operator',json_build_object('oid',o.oid::bigint,'namespace',onsp.nspname,
   'name',o.oprname,'left',o.oprleft::regtype::text,'right',o.oprright::regtype::text,
   'result',o.oprresult::regtype::text,'function_oid',p.oid::bigint,
   'function_schema',pn.nspname,'function',p.proname,'strict',p.proisstrict,
   'volatility',p.provolatile),
 'input_collation_oid',co.oid::bigint,'collation',__COLLATION__
 ) ORDER BY c.conname)
 FROM pg_constraint c JOIN pg_class r ON r.oid=c.conrelid
 JOIN pg_namespace n ON n.oid=r.relnamespace
 LEFT JOIN pg_operator o ON o.oid=substring(c.conbin::text
   FROM '^\{SCALARARRAYOPEXPR :opno ([0-9]+) ')::oid
 LEFT JOIN pg_namespace onsp ON onsp.oid=o.oprnamespace
 LEFT JOIN pg_proc p ON p.oid=o.oprcode
 LEFT JOIN pg_namespace pn ON pn.oid=p.pronamespace
 LEFT JOIN pg_collation co ON co.oid=substring(c.conbin::text
   FROM ' :inputcollid ([0-9]+) :args ')::oid
 LEFT JOIN pg_namespace cn ON cn.oid=co.collnamespace
 WHERE n.nspname='public' AND c.conname IN (__NAMES__)""".replace(
    "__COLLATION__", COLLATION).replace("__NAMES__", ",".join("'" + n + "'" for n in TARGETS))


def inspect(source, system_id):
    expected = {
        "database": "p2" if source else rb.COPY_DB,
        "session_user": "postgres" if source else rb.RESTORE_ROLE,
        "current_user": "postgres" if source else rb.RESTORE_ROLE,
        "system_identifier": rb.SOURCE_ID if source else system_id,
        "data_directory": "/var/lib/postgresql/18/main" if source else str(ROOT / "data"),
        "socket": "/var/run/postgresql" if source else str(ROOT / "socket"),
        "port": "5432" if source else rb.PORT,
        "listener": "*" if source else "",
        "in_recovery": False, "transaction_read_only": "on",
    }
    if source:
        expected["database_oid"] = 21625
    else:
        expected.update(socket_permissions="0700", logging_collector="off")
    ident = rb.IDENTITY_SQL.replace("json_build_object(", "json_build_object("
        "'database_oid',(SELECT oid::bigint FROM pg_database WHERE datname=current_database()),"
        "'version',current_setting('server_version_num')::int,", 1)
    # Server-side guard: the catalog subquery runs only on the pinned identity.
    gate = " AND ".join(
        f"(i.identity->>{json.dumps(k)})={json.dumps(str(v).lower() if isinstance(v, bool) else str(v))}"
        for k, v in expected.items())
    # Values and keys are fixed program constants; JSON double quotes are SQL literals here.
    gate = gate.replace('"', "'")
    statement = rb.read_only_sql(f"""SELECT json_build_object('identity',i.identity,
 'checks',CASE WHEN {gate} AND (i.identity->>'version')::int/10000=18
 THEN ({CHECKS_SQL}) ELSE NULL END) FROM (SELECT {ident} AS identity) i;""")
    host, port, role, database = (expected[k] for k in ("socket", "port", "session_user", "database"))
    _, output = rb.run("psql", ["-X", "-w", "-qAt", "-v", "ON_ERROR_STOP=1",
        "-v", "VERBOSITY=sqlstate", "-v", "SHOW_CONTEXT=never",
        "-h", host, "-p", port, "-U", role, "-d", database], statement.encode())
    value = json.loads(output)
    require(all(value["identity"].get(k) == v for k, v in expected.items()),
            "metadata session identity mismatch")
    require(value["identity"].get("version", 0) // 10000 == 18, "server is not PostgreSQL 18")
    return value["checks"]


def validate_check(check, baseline):
    name = check["name"]
    table, column, labels = TARGETS[name]
    require((check["schema"], check["table"], check["type"]) == ("public", table, "c"),
            "CHECK identity/type differs")
    require(check["validated"] is True and check["enforced"] is True
            and check["no_inherit"] is False, "CHECK enforcement flags differ")
    require(expression(check["plain"]) == (column, labels), "CHECK column/literal domain differs")
    require(expression(check["pretty"]) == (column, labels), "pretty CHECK disagrees")
    require(len(check["columns"]) == 1, "CHECK has multiple/missing referenced columns")
    attr = check["columns"][0]
    require(attr["name"] == column and attr["type_schema"] == "pg_catalog"
            and attr["type"] in {"varchar", "text"}, "CHECK column type differs")
    root = ROOT_NODE.match(check["tree"])
    op = check["operator"]
    require(root and tuple(map(int, root.groups())) == (
        op["oid"], op["function_oid"], check["input_collation_oid"]),
        "stored CHECK operator does not match resolved catalogs")
    require({k: v for k, v in op.items() if k not in {"oid", "function_oid"}} == {
        "namespace": "pg_catalog", "name": "=", "left": "text", "right": "text",
        "result": "boolean", "function_schema": "pg_catalog", "function": "texteq",
        "strict": True, "volatility": "i"}, "CHECK operator is not pg_catalog text equality")
    require(attr["collation_oid"] == check["input_collation_oid"]
            and check["collation"].get("deterministic") is True, "CHECK collation is not approved")
    key = f"public.{table}.{name}"
    require(hashlib.sha256(check["pretty"].encode()).hexdigest() == baseline.get(key),
            "CHECK fingerprint differs from saved evidence")
    return {"column": {k: v for k, v in attr.items() if k != "collation_oid"},
            "operator": {k: v for k, v in op.items() if k not in {"oid", "function_oid"}},
            "collation": check["collation"], "labels": sorted(labels)}


def reconcile(source, restored, source_hashes, restored_hashes):
    def index(rows):
        require(isinstance(rows, list) and len(rows) == 10, "expected exactly ten CHECKs")
        result = {r["name"]: r for r in rows}
        require(len(result) == 10 and set(result) == set(TARGETS), "CHECK inventory differs")
        return result
    left, right = index(source), index(restored)
    results = []
    for name in TARGETS:
        try:
            old = validate_check(left[name], source_hashes)
            new = validate_check(right[name], restored_hashes)
        except Blocked as error:
            raise Blocked(f"{name}: {error}") from None
        require(old == new, f"{name}: type/operator/collation semantics differ")
        results.append({"constraint": name, "table": TARGETS[name][0], "type": "c",
                        "validated": True, "enforced": True, "no_inherit": False,
                        "text_identical": left[name]["plain"] == right[name]["plain"],
                        "semantic_equal": True, **old,
                        "source_definition": left[name]["plain"],
                        "restored_definition": right[name]["plain"]})
    return results


def hash_all(fd, names=PROTECTED):
    return {name: rb.hash_artifact(fd, name) for name in names}


def saved_evidence(fd):
    info = os.fstat(fd)
    require(info.st_uid == os.geteuid() and info.st_mode & 0o777 == 0o700,
            "workspace owner/mode differs")
    entries = set(os.listdir(fd))
    # Preserve only explicitly named prior artifacts that actually exist.
    protected = (*PROTECTED, *(name for name in (*FAILED_RESULTS, *PREVIOUS_LOGS)
                              if name in entries))
    require(entries == {*protected, "data", "socket"},
             "workspace entries differ; never overwrite a previous attempt")
    require(all(log not in entries or result in entries
                for log, result in PREVIOUS_LOGS.items()), "previous CHECK log lacks its result")
    rb.private_dir(fd, "data")
    rb.private_dir(fd, "socket")
    require(not os.path.lexists(ROOT / "data" / "postmaster.pid")
            and not os.listdir(ROOT / "socket") and not rb.workspace_processes(),
            "v2 is not stopped/isolated")
    version = ROOT / "data" / "PG_VERSION"
    require(not version.is_symlink() and version.read_text().strip() == "18", "v2 is not PostgreSQL 18")
    hashes = hash_all(fd, protected)
    def load(name):
        return json.loads(rb.read_artifact(fd, name, 1 << 24))
    # Failed reports are integrity-chain evidence, never certification baselines.
    # Their historical hash inventories exclude their own outputs/logs.
    chain = {name: hashes[name] for name in PROTECTED}
    for name, failure in FAILED_RESULTS.items():
        if name not in hashes:
            continue
        previous = load(name)
        require(isinstance(previous, dict) and previous.get("status") == "BLOCKED"
                and previous.get("failure") == failure
                and previous.get("checks") == [] and previous.get("cleanup_errors") == []
                and previous.get("protected_unchanged") is True
                and previous.get("eligible_for_t24_snapshot_rehearsal") is False
                and previous.get("production_certified") is False
                and previous.get("rollback_proven") is False,
                "previous CHECK attempt is not the known clean failure")
        require(previous.get("protected_sha256_before")
                == previous.get("protected_sha256_after") == chain,
                "previous CHECK attempt protected evidence chain differs")
        chain[name] = hashes[name]
    evidence, readback, inventory = (load(n) for n in (
        "execution_evidence.json", "readback_evidence.json", "actor_inventory.json"))
    rb.check_evidence(evidence, hashes["p2.dump"])
    require(readback.get("status") == "READBACK_COMPLETE" and readback.get("anomalies") == []
            and readback.get("cleanup_errors") == [] and readback.get("protected_unchanged") is True,
            "read-back evidence is not clean")
    require(inventory.get("status") == "INVENTORY_COMPLETE"
            and inventory.get("cleanup_errors") == [] and inventory.get("protected_unchanged") is True,
            "inventory evidence is not clean")
    for previous in (readback, inventory):
        before, after = previous["protected_sha256_before"], previous["protected_sha256_after"]
        require(before == after and all(hashes.get(n) == h for n, h in before.items()),
                "protected evidence chain differs")
    source, restored = load("source_baseline.json"), load("restored_baseline.json")
    require(source["tables"] == restored["tables"] and len(source["tables"]) == 37
            and source["rows"] == restored["rows"], "saved table/row evidence differs")
    for side in (source, restored):
        require(len(side["columns"]) == 201 and len(side["structure"]) == 353,
                "saved schema counts differ")
    columns = lambda side: [{k: v for k, v in c.items() if k != "ordinal_position"}
                            for c in sorted(side["columns"], key=lambda c: (c["table_name"], c["ordinal_position"]))]
    require(columns(source) == columns(restored), "logical column evidence differs")
    old, new = ({(r["kind"], r["name"]): r["hash"] for r in side["structure"]}
                for side in (source, restored))
    allowed = {("constraint", f"public.{t}.{n}") for n, (t, _, _) in TARGETS.items()}
    require(old.keys() == new.keys() and all(old[k] == new[k] for k in old.keys() - allowed),
            "unresolved structure changes outside ten CHECKs")
    _, data = rb.run("pg_controldata", ["-D", str(ROOT / "data")], readonly=False)
    text = data.decode()
    system = re.search(r"(?m)^Database system identifier:\s+(\d+)\s*$", text)
    require(re.search(r"(?m)^Database cluster state:\s+shut down\s*$", text)
            and system and system[1] != rb.SOURCE_ID, "v2 control identity/state differs")
    require(system[1] == evidence["isolated_cluster"]["system_identifier"]
            == readback["identity"]["system_identifier"] == inventory["identity"]["system_identifier"],
            "v2 control/evidence identity differs")
    return hashes, system[1], rb.constraint_hashes(source), rb.constraint_hashes(restored)


def execute():
    rb.require_operator()
    os.umask(0o077)
    fd = rb.open_workspace()
    attempted, before = False, None
    result = {"status": "BLOCKED", "eligible_for_t24_snapshot_rehearsal": False,
              "production_certified": False, "rollback_proven": False,
              "checks": [], "cleanup_errors": []}
    try:
        before, system, source_hashes, restored_hashes = saved_evidence(fd)
        result["protected_sha256_before"] = before
        source = inspect(True, system)
        # Validate source before v2 startup, so drift/unsupported forms stop early.
        reconcile(source, source, source_hashes, source_hashes)
        os.close(os.open(LOG, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd))
        attempted = True
        rb.run("pg_ctl", ["-D", str(ROOT / "data"), "-l", str(ROOT / LOG), "-w", "start",
            "-o", f"-k {ROOT / 'socket'} -p {rb.PORT} -c listen_addresses='' "
            "-c unix_socket_permissions=0700 -c logging_collector=off"], timeout=120, readonly=False)
        result["checks"] = reconcile(source, inspect(False, system), source_hashes, restored_hashes)
        result["status"] = "CHECK_RECONCILIATION_PASS"
    except Exception as error:
        result["failure"] = str(error) if isinstance(error, Blocked) else (
            f"verification failed ({type(error).__name__}); details withheld")
    finally:
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(sig, signal.SIG_IGN)
        # Hash verification must still run if shutdown verification itself raises.
        try:
            if attempted:
                rb.verify_stopped(result["cleanup_errors"])
        except Exception:
            result["cleanup_errors"].append("v2 shutdown verification unconfirmed")
        try:
            if before is not None:
                after = hash_all(fd, before)
                result.update(protected_sha256_after=after, protected_unchanged=before == after)
                require(before == after, "protected artifacts changed")
        except Exception:
            result["cleanup_errors"].append("protected evidence byte identity unconfirmed")
        if result["cleanup_errors"]:
            result["status"] = "BLOCKED"
        result["eligible_for_t24_snapshot_rehearsal"] = result["status"] == "CHECK_RECONCILIATION_PASS"
        if before is not None:
            try:
                out = os.open(RESULT, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
                with os.fdopen(out, "w") as stream:
                    json.dump(result, stream, ensure_ascii=True, indent=2)
                    stream.write("\n")
            except Exception:
                result.update(status="BLOCKED", eligible_for_t24_snapshot_rehearsal=False,
                              failure="one-shot result could not be written")
        os.close(fd)
    print(json.dumps(result, ensure_ascii=True, indent=2))
    print("STOP: owner approval required; no adoption executed. T24 pending; T25 unauthorized.")
    return 0 if result["eligible_for_t24_snapshot_rehearsal"] else 1


def main():
    previous = {sig: signal.signal(sig, rb.interrupted)
                for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
    try:
        return execute()
    except Exception:
        print("BLOCKED: verifier precondition failed; details withheld. STOP.")
        return 1
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)


if __name__ == "__main__":
    raise SystemExit(main())
