"""Owner-run, read-only historical actor inventory against the isolated v2 copy.

Run only through the matching launcher, as OS postgres. v2 is approved ONLY as a
read-only discovery source; it is NOT certified for production cutover. The ten
restored CHECK representation differences remain an unresolved limitation. The
isolated cluster is started socket-only, queried read-only as its own restore
role, and always stopped. No source database, backup role or mapping is touched.
"""

import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import signal
import stat
import subprocess
import time


BIN = Path("/usr/lib/postgresql/18/bin")
ROOT = Path("/var/lib/postgresql/t24-actor-discovery-v2")
PROC = Path("/proc")
SOURCE_ID = "7675862123398147199"
BACKUP_OID = 6686892
RESTORE_ROLE = "t24_restore"
COPY_DB = "p2_actor_discovery"
PORT = "65424"
MISMATCH = "Restored schema/count/row-hash baseline differs from source snapshot."
ORIGINAL = ("p2.dump", "execution_evidence.json", "source_baseline.json",
            "restored_baseline.json", "postgres.log")
PROTECTED = (*ORIGINAL, "readback_evidence.json", "readback_postgres.log")
EXPECTED_ENTRIES = frozenset({"data", "socket", *PROTECTED})
INVENTORY_LOG = "inventory_postgres.log"
INVENTORY = "actor_inventory.json"
APPROVED_USE = "read-only historical actor discovery only; not certified for production cutover"
LIMITATION = {
    "constraints": ["ck_actas_reportes_tipo", "ck_importaciones_estado",
                    "ck_importaciones_formato", "ck_movimientos_cabecera_estado",
                    "ck_movimientos_cabecera_tipo", "ck_secciones_tipo",
                    "ck_seguimientos_estado", "ck_skus_tipo",
                    "ck_stock_movements_type", "ck_stock_transfers_status"],
    "note": "restored pretty-printed CHECK representation differs from source; "
            "equivalence not proven",
}
ACTOR_FIELDS = (
    ("administradores", "actor_id"),
    ("actor_almacen_scopes", "actor_id"),
    ("equipos_integrantes", "usuario"),
    ("auditoria_eventos", "usuario"),
    ("operaciones_idempotencia", "actor"),
    ("movimientos_cabecera", "usuario"),
    ("seguimientos", "usuario"),
    ("actividades_reportes", "usuario"),
    ("historial_importaciones", "usuario"),
)
IDENTITY_SQL = """json_build_object(
  'database',current_database(),'session_user',session_user,'current_user',current_user,
  'system_identifier',(SELECT system_identifier::text FROM pg_control_system()),
  'data_directory',current_setting('data_directory'),
  'listener',current_setting('listen_addresses'),
  'socket',current_setting('unix_socket_directories'),
  'port',current_setting('port'),
  'socket_permissions',current_setting('unix_socket_permissions'),
  'logging_collector',current_setting('logging_collector'),
  'in_recovery',pg_is_in_recovery(),
  'transaction_read_only',current_setting('transaction_read_only'))"""


class Blocked(RuntimeError):
    pass


def require(condition, message):
    if not condition:
        raise Blocked(message)


def identifier(value):
    return '"' + value.replace('"', '""') + '"'


def actor_query(table, column):
    # bytea grouping avoids case/locale/whitespace normalization, including when
    # the database default collation would treat two strings as equivalent.
    return f"""SELECT coalesce(json_agg(json_build_object(
      'identifier',convert_from(raw,'UTF8'), 'identifier_utf8_hex',encode(raw,'hex'),
      'is_null',raw IS NULL, 'is_empty',coalesce(octet_length(raw)=0,false),
      'occurrences',occurrences) ORDER BY raw NULLS FIRST),'[]'::json)
    FROM (SELECT convert_to({identifier(column)}::text,'UTF8') raw, count(*) occurrences
          FROM public.{identifier(table)} GROUP BY 1) actors;"""


def types_query():
    pairs = ",".join(f"('{table}','{column}')" for table, column in ACTOR_FIELDS)
    return f"""SELECT coalesce(json_agg(json_build_object('table',r.relname,'column',a.attname,
      'type',format_type(a.atttypid,a.atttypmod)) ORDER BY r.relname),'[]'::json)
    FROM pg_attribute a JOIN pg_class r ON r.oid=a.attrelid
    JOIN pg_namespace n ON n.oid=r.relnamespace
    WHERE n.nspname='public' AND r.relkind='r' AND NOT a.attisdropped AND a.attnum>0
      AND (r.relname,a.attname) IN (VALUES {pairs});"""


def session_sql():
    return ("BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;\n"
            "SET LOCAL search_path=pg_catalog;\n"
            "SET LOCAL statement_timeout='60s';\n"
            "SET LOCAL lock_timeout='2s';\n"
            "SELECT " + IDENTITY_SQL + ";\n" + types_query() + "\n"
            + "\n".join(actor_query(t, c) for t, c in ACTOR_FIELDS) + "\nROLLBACK;\n")


def environment(readonly=True):
    return {
        "PATH": f"{BIN}:/usr/bin:/bin",
        "LC_ALL": "C.UTF-8",
        "PGPASSFILE": "/nonexistent/t24-no-password-file",
        "PGCONNECT_TIMEOUT": "5",
        "PGAPPNAME": "t24_actor_inventory",
        "PGOPTIONS": "-c default_transaction_read_only=" + ("on" if readonly else "off"),
    }


def run(tool, args, payload=None, *, timeout=30, allowed=(0,), readonly=True):
    """Run one PostgreSQL client tool. Raw output and stderr are never surfaced."""
    try:
        result = subprocess.run(
            [str(BIN / tool), *args], input=payload,
            stdin=None if payload is not None else subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env=environment(readonly), timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        raise Blocked(f"{tool} timed out; raw tool output suppressed.") from None
    except OSError:
        raise Blocked(f"{tool} could not be executed.") from None
    require(result.returncode in allowed,
            f"{tool} failed (exit {result.returncode}); raw tool output suppressed.")
    return result.returncode, result.stdout


def require_operator():
    require(pwd.getpwuid(os.geteuid()).pw_name == "postgres", "Run manually as OS postgres.")


def open_workspace():
    try:
        return os.open(ROOT, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError:
        raise Blocked("Workspace is missing or is not a real directory.") from None


def private_dir(dirfd, name):
    try:
        info = os.stat(name, dir_fd=dirfd, follow_symlinks=False)
    except OSError:
        raise Blocked(f"Workspace entry {name} is missing.") from None
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid()
            and stat.S_IMODE(info.st_mode) == 0o700,
            f"Workspace entry {name} is not a postgres-owned mode-0700 directory.")


def open_artifact(dirfd, name, *, strict):
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dirfd)
    except OSError:
        raise Blocked(f"Protected artifact {name} cannot be opened safely.") from None
    stream = os.fdopen(fd, "rb")
    try:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid()
                and (not strict or stat.S_IMODE(info.st_mode) == 0o600),
                f"Protected artifact {name} has unexpected type, owner or mode.")
    except BaseException:
        stream.close()
        raise
    return stream


def hash_artifact(dirfd, name):
    with open_artifact(dirfd, name, strict=not name.endswith(".log")) as stream:
        digest = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_artifact(dirfd, name, limit):
    with open_artifact(dirfd, name, strict=True) as stream:
        data = stream.read(limit + 1)
    require(len(data) <= limit, f"Protected artifact {name} exceeds the inspection bound.")
    return data


def hash_all(dirfd):
    return {name: hash_artifact(dirfd, name) for name in PROTECTED}


def workspace_processes():
    needle = str(ROOT).encode()
    found = []
    for entry in PROC.iterdir():
        if not entry.name.isdigit() or int(entry.name) == os.getpid():
            continue
        try:
            if needle in (entry / "cmdline").read_bytes():
                found.append(int(entry.name))
        except OSError:
            continue
    return found


def check_evidence(evidence, archive_sha256):
    require(isinstance(evidence, dict), "Recorded execution evidence is not an object.")
    final = evidence.get("source_final")
    require(evidence.get("status") == "BLOCKED" and evidence.get("failure") == MISMATCH,
            "Recorded execution status is not the expected baseline-mismatch block.")
    require(evidence.get("isolated_cluster_stopped") is True
            and evidence.get("cleanup_errors", []) == [],
            "Recorded cluster-stop or cleanup state is not clean.")
    require(isinstance(final, dict) and final.get("role_nologin") is True
            and final.get("identity_ok") is True and final.get("backup_sessions") == 0,
            "Recorded final backup-role state is not NOLOGIN with zero sessions.")
    require(evidence.get("backup_role_oid") == BACKUP_OID
            and evidence.get("source_system_identifier") == SOURCE_ID
            and evidence.get("workspace") == str(ROOT)
            and evidence.get("copy_database") == COPY_DB
            and evidence.get("restore_role") == RESTORE_ROLE,
            "Recorded source/workspace identity differs from the approved values.")
    require(evidence.get("archive_sha256") == archive_sha256,
            "Archive does not match its recorded SHA-256.")


def check_readback(readback, hashes):
    require(isinstance(readback, dict) and readback.get("status") == "READBACK_COMPLETE"
            and readback.get("anomalies") == [] and readback.get("cleanup_errors") == []
            and readback.get("protected_unchanged") is True,
            "Recorded read-back is not a completed, anomaly-free, byte-identical run.")
    before = readback.get("protected_sha256_before")
    require(isinstance(before, dict)
            and all(before.get(name) == hashes[name] for name in ORIGINAL),
            "Original protected artifacts differ from those recorded by the read-back.")


def row_counts(baseline):
    try:
        counts = {t: baseline["rows"][t]["count"] for t, _ in ACTOR_FIELDS}
    except (KeyError, TypeError):
        raise Blocked("Recorded restored baseline lacks the actor-table row counts.") from None
    require(all(type(v) is int and v >= 0 for v in counts.values()),
            "Recorded restored baseline row counts are malformed.")
    return counts


def preconditions(dirfd):
    """File-only plus pg_controldata; no server contact."""
    info = os.fstat(dirfd)
    require(info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o700,
            "Workspace ownership or permissions differ from postgres/0700.")
    entries = set(os.listdir(dirfd))
    require(entries == EXPECTED_ENTRIES,
            "Workspace contents differ from the recorded state (unexpected or missing: "
            + ", ".join(sorted(entries ^ EXPECTED_ENTRIES)) + ").")
    private_dir(dirfd, "data")
    private_dir(dirfd, "socket")
    data, socket = ROOT / "data", ROOT / "socket"
    require(not os.path.lexists(data / "postmaster.pid"), "postmaster.pid already exists.")
    require(os.listdir(socket) == [], "Socket directory is not empty.")
    require(not workspace_processes(), "A running process references the v2 workspace.")
    version = data / "PG_VERSION"
    require(not version.is_symlink() and version.read_text().strip() == "18",
            "Data directory is not PostgreSQL 18.")
    hashes = hash_all(dirfd)
    check_evidence(json.loads(read_artifact(dirfd, "execution_evidence.json", 1 << 20)),
                   hashes["p2.dump"])
    readback = json.loads(read_artifact(dirfd, "readback_evidence.json", 1 << 24))
    check_readback(readback, hashes)
    counts = row_counts(json.loads(read_artifact(dirfd, "restored_baseline.json", 1 << 24)))
    _, output = run("pg_controldata", ["-D", str(data)], readonly=False)
    text = output.decode("utf-8", "replace")
    state = re.search(r"(?m)^Database cluster state:\s+(.*?)\s*$", text)
    system = re.search(r"(?m)^Database system identifier:\s+(\d+)\s*$", text)
    require(state and state[1] == "shut down", "Control file does not report a clean shutdown.")
    require(system and system[1] != SOURCE_ID, "Cluster identity is missing or equals the source.")
    return {"hashes": hashes, "system_identifier": system[1], "counts": counts,
            "archive_sha256": hashes["p2.dump"], "readback_verdict": readback.get("verdict")}


def validate_identity(identity, data, socket, expected_system_identifier):
    expected = {"database": COPY_DB, "session_user": RESTORE_ROLE,
                "current_user": RESTORE_ROLE, "data_directory": str(data), "listener": "",
                "socket": str(socket), "port": PORT, "socket_permissions": "0700",
                "logging_collector": "off", "in_recovery": False,
                "transaction_read_only": "on"}
    require(isinstance(identity, dict)
            and all(identity.get(key) == value and type(identity.get(key)) is type(value)
                    for key, value in expected.items()),
            "Isolated cluster/database identity pin failed.")
    require(identity.get("system_identifier") == expected_system_identifier
            and identity["system_identifier"] != SOURCE_ID,
            "Isolated cluster system identifier pin failed.")
    return identity


def query_session():
    """One read-only transaction: identity, actor column types, nine actor queries."""
    _, output = run("psql", [
        "-X", "-w", "-qAt", "-v", "ON_ERROR_STOP=1", "-v", "VERBOSITY=sqlstate",
        "-v", "SHOW_CONTEXT=never", "-h", str(ROOT / "socket"), "-p", PORT,
        "-U", RESTORE_ROLE, "-d", COPY_DB,
    ], session_sql().encode("utf-8"), timeout=120)
    try:
        lines = [json.loads(line) for line in output.decode("utf-8").splitlines()]
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise Blocked("Database returned an invalid JSON result; raw output suppressed.") from None
    require(len(lines) == 2 + len(ACTOR_FIELDS), "Unexpected number of query results.")
    return lines[0], lines[1], lines[2:]


def check_types(types):
    require(isinstance(types, list) and len(types) == len(ACTOR_FIELDS),
            "Documented actor field inventory is incomplete.")
    found = {(t.get("table"), t.get("column")): t.get("type") for t in types}
    require(set(found) == set(ACTOR_FIELDS)
            and all(v == "text" or str(v).startswith("character varying")
                    for v in found.values()),
            "Documented actor field is missing or has an unsupported type.")


def build_fields(results, counts):
    fields = []
    for (table, column), entries in zip(ACTOR_FIELDS, results):
        require(isinstance(entries, list), "Malformed actor inventory result.")
        for entry in entries:
            require(isinstance(entry, dict) and type(entry.get("occurrences")) is int
                    and isinstance(entry.get("identifier_utf8_hex"), str)
                    and type(entry.get("is_null")) is bool
                    and type(entry.get("is_empty")) is bool
                    and (entry.get("identifier") is None or isinstance(entry["identifier"], str)),
                    "Malformed actor inventory entry.")
        require(sum(e["occurrences"] for e in entries) == counts[table],
                f"Actor occurrence count differs from the recorded row count: {table}.{column}")
        fields.append({"schema": "public", "table": table, "column": column,
                       "total_rows": counts[table], "entries": entries})
    return fields


def pg_status():
    try:
        return run("pg_ctl", ["-D", str(ROOT / "data"), "status"], allowed=(0, 3, 4),
                   readonly=False)[0]
    except Blocked:
        return None


def verify_stopped(errors):
    if pg_status() != 3:
        try:
            run("pg_ctl", ["-D", str(ROOT / "data"), "-m", "fast", "-w", "stop"],
                timeout=120, readonly=False)
        except Blocked:
            errors.append("Isolated cluster stop failed; owner intervention required.")
    if pg_status() != 3:
        errors.append("pg_ctl status does not confirm the cluster is stopped.")
    for _ in range(25):
        if not (os.path.lexists(ROOT / "data" / "postmaster.pid")
                or os.listdir(ROOT / "socket") or workspace_processes()):
            break
        time.sleep(0.2)
    if os.path.lexists(ROOT / "data" / "postmaster.pid"):
        errors.append("postmaster.pid remains after stop.")
    if os.listdir(ROOT / "socket"):
        errors.append("Socket directory is not empty after stop.")
    if workspace_processes():
        errors.append("A process still references the v2 workspace.")


def write_inventory(dirfd, value):
    fd = os.open(INVENTORY, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                 0o600, dir_fd=dirfd)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=True, indent=2)
        stream.write("\n")


def interrupted(signum, frame):
    raise Blocked("Operator interruption; performing guaranteed cluster stop.")


def execute():
    require_operator()
    os.umask(0o077)
    dirfd = open_workspace()
    data, socket = ROOT / "data", ROOT / "socket"
    result = {"status": "BLOCKED", "workspace": str(ROOT), "approved_use": APPROVED_USE,
              "v2_certified": False, "known_unresolved_limitation": LIMITATION,
              "mappings_applied": False, "fields": [], "cleanup_errors": []}
    before, ctx, cluster_attempted = None, None, False
    errors = result["cleanup_errors"]
    try:
        try:
            ctx = preconditions(dirfd)
            before = ctx["hashes"]
            result["protected_sha256_before"] = before
            result["source_archive_sha256"] = ctx["archive_sha256"]
            result["readback_verdict"] = ctx["readback_verdict"]
            os.close(os.open(INVENTORY_LOG, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                             0o600, dir_fd=dirfd))
            cluster_attempted = True
            run("pg_ctl", ["-D", str(data), "-l", str(ROOT / INVENTORY_LOG), "-w", "start",
                           "-o", f"-k {socket} -p {PORT} -c listen_addresses='' "
                                 "-c unix_socket_permissions=0700"],
                timeout=120, readonly=False)
            identity, types, results = query_session()
            result["identity"] = validate_identity(identity, data, socket, ctx["system_identifier"])
            check_types(types)
            result["fields"] = build_fields(results, ctx["counts"])
            result["status"] = "INVENTORY_COMPLETE"
        except Exception as error:
            result["status"] = "BLOCKED"
            result["failure"] = str(error) if isinstance(error, Blocked) else (
                f"Operation failed ({type(error).__name__}); details suppressed.")
    finally:
        for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(number, signal.SIG_IGN)
        try:
            if cluster_attempted:
                verify_stopped(errors)
            if before is not None:
                try:
                    after = hash_all(dirfd)
                except Blocked:
                    after = None
                result["protected_sha256_after"] = after
                result["protected_unchanged"] = after == before
                if after != before:
                    errors.append("Protected artifact byte-identity check failed.")
        except Exception as error:
            errors.append(f"Final verification failed ({type(error).__name__}).")
        if errors:
            result["status"] = "BLOCKED"
        if cluster_attempted:
            try:
                write_inventory(dirfd, result)
                result["inventory_file"] = str(ROOT / INVENTORY)
            except Exception:
                errors.append("One-shot actor_inventory.json could not be written.")
                result["status"] = "BLOCKED"
        os.close(dirfd)
    report(result)
    return 0 if result["status"] == "INVENTORY_COMPLETE" else 1


def report(result):
    print(f"STATUS: {result['status']}")
    print("USE: v2 is approved only for read-only historical actor discovery; "
          "NOT certified for production cutover.")
    if result.get("failure"):
        print("FAILURE: " + result["failure"])
    if result["status"] == "INVENTORY_COMPLETE":
        for field in result["fields"]:
            entries = field["entries"]
            print(f"\n{field['table']}.{field['column']}: distinct={len(entries)} "
                  f"rows={field['total_rows']} "
                  f"null={sum(e['occurrences'] for e in entries if e['is_null'])} "
                  f"empty={sum(e['occurrences'] for e in entries if e['is_empty'])}")
            for entry in entries:
                label = ("<NULL>" if entry["is_null"]
                         else json.dumps(entry["identifier"], ensure_ascii=True))
                print(f"  {label}  occurrences={entry['occurrences']}")
    if "protected_unchanged" in result:
        print(f"\nProtected artifacts unchanged (7 SHA-256): {result['protected_unchanged']}")
    for message in result["cleanup_errors"]:
        print("CLEANUP: " + message)
    if result.get("inventory_file"):
        print("Inventory: " + result["inventory_file"])
    if result["cleanup_errors"]:
        print("RECOVERY: sudo -u postgres /usr/lib/postgresql/18/bin/pg_ctl -D "
              f"{ROOT}/data -m fast -w stop")
    print("Known unresolved limitation: ten restored CHECK representations differ from source.")
    print("No mappings, accounts or roles were created. Source p2 and the backup role were not touched.")
    print("STOP: owner review required. T24 remains BLOCKED; T25 unauthorized.")


def main():
    for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(number, interrupted)
    try:
        return execute()
    except Exception as error:
        message = str(error) if isinstance(error, Blocked) else (
            f"Pre-operation failure ({type(error).__name__}); details suppressed.")
        print("BLOCKED: " + message)
        print("STOP; no cluster was started by this step. Do not rerun automatically.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
