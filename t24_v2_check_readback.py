"""Owner-run, bounded read-back of ten restored CHECK constraints in the v2 copy.

Run only through the matching launcher, as OS postgres. The isolated v2 cluster
is started socket-only, queried read-only as its own restore role, and always
stopped. No source database, backup role, schema change or row data is touched.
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
PROTECTED = ("p2.dump", "execution_evidence.json", "source_baseline.json",
             "restored_baseline.json", "postgres.log")
EXPECTED_ENTRIES = frozenset({"data", "socket", *PROTECTED})
READBACK_LOG = "readback_postgres.log"
READBACK_EVIDENCE = "readback_evidence.json"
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
LITERAL = re.compile(r"'((?:''|[^'])*)'")
SIGNATURE_SHAPE = re.compile(
    r"CHECK([a-z_][a-z0-9_]*)::text=ANYARRAY\["
    r"('L'::charactervarying(?:,'L'::charactervarying)*)\]::text\[\]")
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


def read_only_sql(select):
    return ("BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;\n"
            "SET LOCAL search_path=pg_catalog;\n"
            "SET LOCAL statement_timeout='15s';\n"
            "SET LOCAL lock_timeout='2s';\n" + select + "\nROLLBACK;\n")


def identity_sql():
    return read_only_sql("SELECT " + IDENTITY_SQL + ";")


def checks_sql():
    names = ",".join("'" + name + "'" for name in TARGETS)
    return read_only_sql(f"""SELECT json_build_object(
 'identity', {IDENTITY_SQL},
 'checks', (
  SELECT json_agg(json_build_object(
    'table',r.relname,'name',c.conname,
    'validated',c.convalidated,'enforced',c.conenforced,'no_inherit',c.connoinherit,
    'plain',pg_get_constraintdef(c.oid,false),
    'pretty',pg_get_constraintdef(c.oid,true)) ORDER BY c.conname)
  FROM pg_constraint c
  JOIN pg_class r ON r.oid=c.conrelid
  JOIN pg_namespace n ON n.oid=r.relnamespace
  WHERE n.nspname='public' AND c.contype='c' AND c.conname IN ({names})));""")


def environment(readonly=True):
    return {
        "PATH": f"{BIN}:/usr/bin:/bin",
        "LC_ALL": "C.UTF-8",
        "PGPASSFILE": "/nonexistent/t24-no-password-file",
        "PGCONNECT_TIMEOUT": "5",
        "PGAPPNAME": "t24_check_readback",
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
    with open_artifact(dirfd, name, strict=name != "postgres.log") as stream:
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


def constraint_hashes(baseline):
    try:
        return {item["name"]: item["hash"] for item in baseline["structure"]
                if item["kind"] == "constraint"}
    except (KeyError, TypeError):
        raise Blocked("Recorded baseline structure is malformed.") from None


def extract_archive_checks(archive):
    tables = sorted({table for table, _ in TARGETS.values()})
    _, output = run("pg_restore", [
        "--file=-", "--schema-only", "--section=pre-data", "--no-owner",
        "--no-privileges", "--schema=public", *["--table=" + t for t in tables],
    ], archive)
    ddl = output.decode("utf-8")
    archived = {}
    for name in TARGETS:
        found = re.findall(r"(?m)^[ \t]+CONSTRAINT " + re.escape(name)
                           + r"[ \t]+(CHECK[^\r\n]*)$", ddl)
        require(len(found) == 1, f"Archive CHECK extraction is absent or ambiguous: {name}")
        definition = found[0].strip().removesuffix(",")
        require(definition.count("(") == definition.count(")"),
                f"Archive CHECK needs a different bounded extraction: {name}")
        archived[name] = definition
    return archived


def preconditions(dirfd):
    """Everything here is file-only plus pg_restore/pg_controldata; no server contact."""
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
    evidence = json.loads(read_artifact(dirfd, "execution_evidence.json", 1 << 20))
    check_evidence(evidence, hashes["p2.dump"])
    source_hashes = constraint_hashes(json.loads(read_artifact(dirfd, "source_baseline.json", 1 << 24)))
    restored_hashes = constraint_hashes(json.loads(read_artifact(dirfd, "restored_baseline.json", 1 << 24)))
    for name, (table, _) in TARGETS.items():
        key = f"public.{table}.{name}"
        require(key in source_hashes and key in restored_hashes,
                f"Recorded baselines lack the target constraint {name}.")
    _, output = run("pg_controldata", ["-D", str(data)], readonly=False)
    text = output.decode("utf-8", "replace")
    state = re.search(r"(?m)^Database cluster state:\s+(.*?)\s*$", text)
    system = re.search(r"(?m)^Database system identifier:\s+(\d+)\s*$", text)
    require(state and state[1] == "shut down", "Control file does not report a clean shutdown.")
    require(system and system[1] != SOURCE_ID, "Cluster identity is missing or equals the source.")
    archived = extract_archive_checks(read_artifact(dirfd, "p2.dump", 1 << 25))
    return {"hashes": hashes, "system_identifier": system[1], "archived": archived,
            "recorded_source": source_hashes, "recorded_restored": restored_hashes}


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


def psql_json(sql):
    _, output = run("psql", [
        "-X", "-w", "-qAt", "-v", "ON_ERROR_STOP=1", "-v", "VERBOSITY=sqlstate",
        "-v", "SHOW_CONTEXT=never", "-h", str(ROOT / "socket"), "-p", PORT,
        "-U", RESTORE_ROLE, "-d", COPY_DB,
    ], sql.encode("utf-8"))
    try:
        return json.loads(output.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise Blocked("Database returned an invalid JSON result; raw output suppressed.") from None


def literals(definition):
    return [value.replace("''", "'") for value in LITERAL.findall(definition)]


def signature(definition):
    """Evidence-only semantic form for the one approved `varchar IN (...)` shape."""
    skeleton = re.sub(r"[()\s]", "", LITERAL.sub("'L'", definition))
    match = SIGNATURE_SHAPE.fullmatch(skeleton)
    values = literals(definition)
    if not match or len(values) != len(set(values)):
        return None
    return match[1], tuple(sorted(values))


def evaluate(checks, archived, recorded_restored, recorded_source):
    require(isinstance(checks, list) and len(checks) == len(TARGETS),
            "Unexpected restored targeted CHECK inventory.")
    seen, rows, anomalies = set(), [], []
    for check in checks:
        require(isinstance(check, dict), "Malformed restored CHECK row.")
        name = check.get("name")
        require(name in TARGETS and name not in seen, "Unexpected or duplicated restored CHECK.")
        seen.add(name)
        table, labels = TARGETS[name]
        require(check.get("table") == table, "Unexpected restored CHECK table.")
        plain, pretty = check.get("plain"), check.get("pretty")
        require(isinstance(plain, str) and isinstance(pretty, str)
                and all(type(check.get(f)) is bool for f in ("validated", "enforced", "no_inherit")),
                "Malformed restored CHECK fields.")
        found = []
        if (check["validated"], check["enforced"], check["no_inherit"]) != (True, True, False):
            found.append("constraint flags differ from validated/enforced/not-no-inherit")
        allowed = set(labels.split(","))
        unexpected = missing = False
        for text in (plain, pretty, archived[name]):
            values = set(literals(text))
            unexpected |= bool(values - allowed)
            missing |= bool(allowed - values)
        if unexpected:
            found.append("unexpected literal; definition withheld")
        if missing:
            found.append("approved literal missing")
        key = f"public.{table}.{name}"
        digest = hashlib.sha256(pretty.encode("utf-8")).hexdigest()
        if digest != recorded_restored[key]:
            found.append("restored pretty fingerprint differs from the recorded restored baseline")
        left, right = signature(plain), signature(archived[name])
        if plain == archived[name]:
            result = "identical_to_archive_text"
        elif left is not None and left == right:
            result = "semantic_signature_equal_text_differs"
        else:
            result = "differs_from_archive"
        rows.append({
            "table": table, "constraint": name, "result": result,
            "validated": check["validated"], "enforced": check["enforced"],
            "no_inherit": check["no_inherit"],
            "restored_pretty_fingerprint_equals_recorded_restored": digest == recorded_restored[key],
            "restored_pretty_fingerprint_equals_recorded_source": digest == recorded_source[key],
            "restored_plain_equals_archive": plain == archived[name],
            "restored_plain_definition": None if unexpected else plain,
            "restored_pretty_definition": None if unexpected else pretty,
            "archive_definition": None if unexpected else archived[name],
            "anomalies": found,
        })
        anomalies += [f"{name}: {item}" for item in found]
    results = {row["result"] for row in rows}
    if anomalies:
        verdict = "ANOMALY_BLOCKED"
    elif results == {"identical_to_archive_text"}:
        verdict = "ALL_RESTORED_TEXT_IDENTICAL_TO_ARCHIVE"
    elif results <= {"identical_to_archive_text", "semantic_signature_equal_text_differs"}:
        verdict = "SEMANTIC_SIGNATURE_EQUAL_TEXT_DIFFERS_OWNER_REVIEW"
    else:
        verdict = "DIFFERENCES_OWNER_REVIEW"
    return rows, anomalies, verdict


def pg_status():
    try:
        return run("pg_ctl", ["-D", str(ROOT / "data"), "status"], allowed=(0, 3, 4),
                   readonly=False)[0]
    except Blocked:
        return None


def verify_stopped(errors):
    status = pg_status()
    if status != 3:
        try:
            run("pg_ctl", ["-D", str(ROOT / "data"), "-m", "fast", "-w", "stop"],
                timeout=120, readonly=False)
        except Blocked:
            errors.append("Isolated cluster stop failed; owner intervention required.")
    if pg_status() != 3:
        errors.append("pg_ctl status does not confirm the cluster is stopped.")
    leftovers = False
    for _ in range(25):
        leftovers = (os.path.lexists(ROOT / "data" / "postmaster.pid")
                     or bool(os.listdir(ROOT / "socket")) or bool(workspace_processes()))
        if not leftovers:
            break
        time.sleep(0.2)
    if os.path.lexists(ROOT / "data" / "postmaster.pid"):
        errors.append("postmaster.pid remains after stop.")
    if os.listdir(ROOT / "socket"):
        errors.append("Socket directory is not empty after stop.")
    if workspace_processes():
        errors.append("A process still references the v2 workspace.")


def write_evidence(dirfd, value):
    fd = os.open(READBACK_EVIDENCE, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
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
    result = {"status": "BLOCKED", "workspace": str(ROOT), "constraints": [],
              "anomalies": [], "cleanup_errors": []}
    before, ctx, cluster_attempted, failure = None, None, False, None
    errors = result["cleanup_errors"]
    try:
        try:
            ctx = preconditions(dirfd)
            before = ctx["hashes"]
            result["protected_sha256_before"] = before
            os.close(os.open(READBACK_LOG, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                             0o600, dir_fd=dirfd))
            cluster_attempted = True
            run("pg_ctl", ["-D", str(data), "-l", str(ROOT / READBACK_LOG), "-w", "start",
                           "-o", f"-k {socket} -p {PORT} -c listen_addresses='' "
                                 "-c unix_socket_permissions=0700"],
                timeout=120, readonly=False)
            identity = validate_identity(psql_json(identity_sql()), data, socket,
                                         ctx["system_identifier"])
            result["identity"] = identity
            payload = psql_json(checks_sql())
            require(isinstance(payload, dict), "Malformed read-back payload.")
            validate_identity(payload.get("identity"), data, socket, ctx["system_identifier"])
            rows, anomalies, verdict = evaluate(payload.get("checks"), ctx["archived"],
                                                ctx["recorded_restored"], ctx["recorded_source"])
            result.update(constraints=rows, anomalies=anomalies, verdict=verdict)
            result["status"] = "BLOCKED" if anomalies else "READBACK_COMPLETE"
        except Exception as error:
            failure = str(error) if isinstance(error, Blocked) else (
                f"Operation failed ({type(error).__name__}); details suppressed.")
            result["status"] = "BLOCKED"
            result["failure"] = failure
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
                write_evidence(dirfd, result)
                result["evidence_file"] = str(ROOT / READBACK_EVIDENCE)
            except Exception:
                errors.append("One-shot readback_evidence.json could not be written.")
                result["status"] = "BLOCKED"
        os.close(dirfd)
    report(result)
    return 0 if result["status"] == "READBACK_COMPLETE" else 1


def report(result):
    print(f"STATUS: {result['status']}")
    if result.get("failure"):
        print("FAILURE: " + result["failure"])
    if "verdict" in result:
        print("VERDICT: " + result["verdict"])
    for row in result["constraints"]:
        print(f"- {row['constraint']} ({row['table']}): {row['result']}; "
              f"validated={row['validated']} enforced={row['enforced']} "
              f"no_inherit={row['no_inherit']}; "
              f"pretty_fp_eq_recorded_restored={row['restored_pretty_fingerprint_equals_recorded_restored']} "
              f"pretty_fp_eq_recorded_source={row['restored_pretty_fingerprint_equals_recorded_source']}")
        print(f"    restored_plain  : {row['restored_plain_definition']}")
        print(f"    restored_pretty : {row['restored_pretty_definition']}")
        print(f"    archive         : {row['archive_definition']}")
        for item in row["anomalies"]:
            print(f"    ANOMALY: {item}")
    if "protected_unchanged" in result:
        print(f"Protected artifacts unchanged (5 SHA-256): {result['protected_unchanged']}")
    for message in result["cleanup_errors"]:
        print("CLEANUP: " + message)
    if result.get("evidence_file"):
        print("Evidence: " + result["evidence_file"])
    if result["cleanup_errors"]:
        print("RECOVERY: sudo -u postgres /usr/lib/postgresql/18/bin/pg_ctl -D "
              f"{ROOT}/data -m fast -w stop")
    print("No operational row values were read. Source p2 and the backup role were not touched.")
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
