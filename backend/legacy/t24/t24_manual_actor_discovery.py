"""Owner-run T24 discovery prerequisite only. No application imports or migrations.

Run only through the matching manual launcher, as OS postgres. All generated
artifacts remain in a new operator-owned mode-0700 workspace. Source row access
uses p2_backup_ro; the only source mutation is OID-guarded LOGIN/NOLOGIN.
"""

import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import selectors
import signal
import stat
import subprocess
import time


BIN = Path("/usr/lib/postgresql/18/bin")
ROOT = Path("/var/lib/postgresql/t24-actor-discovery-v2")
SOURCE_ID = "7675862123398147199"
BACKUP_ROLE = "p2_backup_ro"
BACKUP_OID = 6686892
RESTORE_ROLE = "t24_restore"  # Exists only in the newly initialized cluster.
COPY_DB = "p2_actor_discovery"
PORT = "65424"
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
# The final two are documented operational/activity and import audit ledgers:
# backend/app/models/actividad.py and backend/app/models/importacion.py.

SOURCE_GATE = f"""
current_database()='p2' AND session_user='postgres' AND current_user='postgres'
AND current_setting('server_version_num')::integer/10000=18
AND current_setting('data_directory')='/var/lib/postgresql/18/main'
AND current_setting('port')='5432'
AND current_setting('listen_addresses')='*'
AND (SELECT system_identifier::text FROM pg_control_system())='{SOURCE_ID}'
AND NOT pg_is_in_recovery()
AND EXISTS(SELECT FROM pg_roles WHERE rolname='{BACKUP_ROLE}'
           AND oid={BACKUP_OID}::oid AND NOT rolsuper AND NOT rolcreatedb
           AND NOT rolcreaterole AND NOT rolreplication AND NOT rolbypassrls)
"""
SETTINGS = """
SET LOCAL search_path=pg_catalog;
SET LOCAL statement_timeout='120s';
SET LOCAL lock_timeout='5s';
SET LOCAL TimeZone='UTC';
SET LOCAL DateStyle='ISO, YMD';
SET LOCAL IntervalStyle='postgres';
SET LOCAL extra_float_digits=3;
SET LOCAL bytea_output='hex';
"""
TABLES_SQL = """SELECT coalesce(json_agg(c.relname ORDER BY c.relname), '[]'::json)
FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
WHERE n.nspname='public' AND c.relkind='r';"""
COLUMNS_SQL = """SELECT coalesce(json_agg(row_to_json(x)
ORDER BY x.table_name, x.ordinal_position), '[]'::json) FROM (
 SELECT c.table_schema,c.table_name,c.column_name,c.ordinal_position,
        c.data_type,c.udt_schema,c.udt_name,c.is_nullable,
        c.character_maximum_length,c.numeric_precision,c.numeric_scale,
        c.datetime_precision,c.is_identity,c.is_generated,
        encode(sha256(convert_to(coalesce(c.column_default,''),'UTF8')),'hex')
          AS default_sha256
 FROM information_schema.columns c
 JOIN information_schema.tables t USING(table_catalog,table_schema,table_name)
 WHERE c.table_schema='public' AND t.table_type='BASE TABLE'
) x;"""
STRUCTURE_SQL = """SELECT coalesce(json_agg(row_to_json(x)
ORDER BY x.kind,x.name), '[]'::json) FROM (
 SELECT 'constraint'::text AS kind, c.conrelid::regclass::text||'.'||c.conname AS name,
        encode(sha256(convert_to(pg_get_constraintdef(c.oid,true),'UTF8')),'hex') AS hash
 FROM pg_constraint c JOIN pg_namespace n ON n.oid=c.connamespace
 WHERE n.nspname='public'
 UNION ALL
 SELECT 'index', i.indexrelid::regclass::text,
        encode(sha256(convert_to(pg_get_indexdef(i.indexrelid),'UTF8')),'hex')
 FROM pg_index i JOIN pg_class c ON c.oid=i.indrelid
 JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public'
 UNION ALL
 SELECT 'trigger', c.relname||'.'||t.tgname,
        encode(sha256(convert_to(pg_get_triggerdef(t.oid)||':'||t.tgenabled::text,'UTF8')),'hex')
 FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid
 JOIN pg_namespace n ON n.oid=c.relnamespace
 WHERE n.nspname='public' AND NOT t.tgisinternal
 UNION ALL
 SELECT 'view', c.relname,
        encode(sha256(convert_to(pg_get_viewdef(c.oid,true),'UTF8')),'hex')
 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
 WHERE n.nspname='public' AND c.relkind='v'
) x;"""


class Blocked(RuntimeError):
    pass


class SnapshotFailure(Blocked):
    def __init__(self, message, stage, sqlstate, process_exit_classification):
        super().__init__(message)
        self.diagnostic = {
            "stage": stage,
            "sqlstate": sqlstate,
            "process_exit_classification": process_exit_classification,
        }


def require(condition, message):
    if not condition:
        raise Blocked(message)


def environment(readonly=True):
    return {
        "PATH": f"{BIN}:/usr/bin:/bin",
        "LC_ALL": "C.UTF-8",
        "PGPASSFILE": "/nonexistent/t24-no-password-file",
        "PGCONNECT_TIMEOUT": "5",
        "PGAPPNAME": "t24_actor_discovery",
        "PGOPTIONS": "-c default_transaction_read_only=" + ("on" if readonly else "off"),
    }


def run(tool, args, *, sql=None, readonly=True, timeout=300):
    try:
        result = subprocess.run(
            [str(BIN / tool), *args], input=sql, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            env=environment(readonly), timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        raise Blocked(f"{tool} timed out; raw tool output suppressed.") from None
    require(result.returncode == 0,
            f"{tool} failed (exit {result.returncode}); raw tool output suppressed.")
    return result.stdout


def connection(*, source=False, backup=False):
    if source:
        return ["-h", "/var/run/postgresql", "-p", "5432", "-d", "p2",
                "-U", BACKUP_ROLE if backup else "postgres"]
    return ["-h", str(ROOT / "socket"), "-p", PORT, "-d", COPY_DB,
            "-U", RESTORE_ROLE]


def admin_query(sql, *, write=False):
    return run("psql", ["-X", "-w", "-qAt", "-v", "ON_ERROR_STOP=1",
                        *connection(source=True)], sql=sql, readonly=not write)


def source_state(expected_database_oid=None):
    value = json.loads(admin_query(f"""BEGIN READ ONLY;
    SET LOCAL search_path=pg_catalog;
    SELECT json_build_object('identity_ok',({SOURCE_GATE}),
      'database_oid',(SELECT oid::bigint FROM pg_database WHERE datname=current_database()),
      'role_nologin',(SELECT NOT rolcanlogin FROM pg_roles WHERE oid={BACKUP_OID}::oid),
      'backup_sessions',(SELECT count(*) FROM pg_stat_activity
                         WHERE usesysid={BACKUP_OID}::oid),
      'database_bytes',pg_database_size(current_database())); ROLLBACK;"""))
    require(value["identity_ok"] is True and value["role_nologin"] is True,
            "Source identity or exact backup-role NOLOGIN state differs; stop.")
    require(value["backup_sessions"] == 0, "A backup-role source session remains active.")
    require(expected_database_oid is None or value["database_oid"] == expected_database_oid,
            "Source database OID changed; stop without corrective operations.")
    return value


def toggle_login(enabled):
    # One server-side statement checks source identity and role generation before
    # changing only rolcanlogin. No recovery snapshot or ACL/HBA edits are made.
    admin_query(f"""SET statement_timeout='15s'; SET lock_timeout='5s'; DO $guard$
    BEGIN
      IF NOT coalesce(({SOURCE_GATE}),false) THEN
        RAISE EXCEPTION 'T24 identity guard';
      END IF;
      ALTER ROLE p2_backup_ro {'LOGIN' if enabled else 'NOLOGIN'};
    END $guard$;""", write=True)


class Snapshot:
    """One explicit read-only snapshot; psql emits JSON results, never raw rows."""

    def __init__(self, *, source=False):
        self.side = "source" if source else "restored"
        self.stage = self.side + ".setup"
        self.sqlstate = None
        self.stderr_pending = b""
        self.stdout_eof = False
        self.process = subprocess.Popen(
            [str(BIN / "psql"), "-X", "-w", "-qAt", "-v", "ON_ERROR_STOP=1",
             "-v", "VERBOSITY=sqlstate", "-v", "SHOW_CONTEXT=never",
             *connection(source=source, backup=source)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            env=environment(), bufsize=0,
        )
        self.pending = b""
        self.selector = selectors.DefaultSelector()
        self.selector.register(self.process.stdout, selectors.EVENT_READ)
        self.selector.register(self.process.stderr, selectors.EVENT_READ)
        try:
            # Acknowledge transaction/settings setup separately so its errors are
            # not attributed to the first identity query. No source rows are read.
            if self.query("BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;"
                          + SETTINGS + "SELECT to_json(true);", stage="setup") is not True:
                raise self.failure("Read-only snapshot setup acknowledgement failed.")
        except Exception:
            try:
                self.close()
            except Exception:
                pass
            raise

    def read_ready(self, timeout):
        events = self.selector.select(timeout)
        for key, _ in events:
            data = os.read(key.fileobj.fileno(), 65536)
            if key.fileobj is self.process.stdout:
                self.pending += data
                if not data:
                    self.stdout_eof = True
            else:
                # Keep only a bounded partial line. Never persist or print stderr.
                lines = (self.stderr_pending + data).split(b"\n")
                tail = lines.pop()
                self.stderr_pending = tail[-1024:] if data else b""
                if not data:
                    lines.append(tail)
                for line in lines:
                    match = re.fullmatch(
                        rb"(?:psql:[^\r\n]*:\s+)?(?:ERROR|FATAL|PANIC):\s+([0-9A-Z]{5})\s*", line)
                    if match:
                        self.sqlstate = match[1].decode("ascii")
            if not data:
                self.selector.unregister(key.fileobj)
        return bool(events)

    def failure(self, message, *, wait=False):
        if wait:
            try:
                self.process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                pass
        try:
            while self.read_ready(0):
                pass
        except (OSError, ValueError):
            pass
        code = self.process.poll()
        classification = {
            None: "still_running", 0: "normal_exit", 1: "psql_fatal_error",
            2: "connection_failure", 3: "sql_error_on_error_stop",
        }.get(code, "terminated_by_signal" if code is not None and code < 0 else "unexpected_exit")
        return SnapshotFailure(message, self.stage, self.sqlstate, classification)

    def send(self, sql):
        try:
            self.process.stdin.write((sql + "\n").encode("utf-8"))
            self.process.stdin.flush()
        except (BrokenPipeError, OSError):
            raise self.failure("Read-only snapshot connection failed.", wait=True) from None

    def query(self, sql, *, stage):
        self.stage = self.side + "." + stage
        self.sqlstate = None
        self.send(sql)
        deadline = time.monotonic() + 150
        while b"\n" not in self.pending:
            if self.stdout_eof:
                raise self.failure("Read-only snapshot query failed; raw database errors suppressed.", wait=True)
            remaining = deadline - time.monotonic()
            try:
                ready = remaining > 0 and self.read_ready(max(0, remaining))
            except (OSError, ValueError):
                raise self.failure("Read-only snapshot result channel failed; raw details suppressed.") from None
            if not ready:
                raise self.failure("Read-only snapshot query timed out.")
        line, self.pending = self.pending.split(b"\n", 1)
        try:
            return json.loads(line)
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise self.failure("Read-only snapshot returned an invalid JSON result; raw output suppressed.") from None

    def close(self):
        try:
            if self.process.poll() is None:
                self.send("ROLLBACK;\n\\q")
                self.process.wait(timeout=10)
        finally:
            if self.process.poll() is None:
                self.process.kill()
                self.process.wait()
            self.selector.close()
            self.process.stdin.close()
            self.process.stdout.close()
            self.process.stderr.close()


def identifier(value):
    return '"' + value.replace('"', '""') + '"'


def baseline(snapshot):
    tables = snapshot.query(TABLES_SQL, stage="catalog_tables")
    columns = snapshot.query(COLUMNS_SQL, stage="catalog_columns")
    structure = snapshot.query(STRUCTURE_SQL, stage="catalog_structure")
    require(len(tables) == 37, "Unexpected source/copy base-table inventory; stop.")
    for table, column in ACTOR_FIELDS:
        found = [c for c in columns if (c["table_name"], c["column_name"]) == (table, column)]
        require(len(found) == 1 and found[0]["data_type"] in ("text", "character varying"),
                f"Expected documented actor field missing or unsupported: public.{table}.{column}")
    rows = {}
    for table in tables:
        # Sorted fixed-length row hashes preserve multiplicity without exporting
        # operational values. Identical settings and the same snapshot are used.
        rows[table] = snapshot.query(f"""SELECT json_build_object(
          'count',count(*), 'sha256',encode(sha256(convert_to(coalesce(
            string_agg(h,'' ORDER BY h COLLATE "C"),''),'UTF8')),'hex'))
          FROM (SELECT encode(sha256(convert_to(to_jsonb(t)::text,'UTF8')),'hex') h
                FROM public.{identifier(table)} t) hashed;""", stage="row_fingerprint")
    return {"tables": tables, "columns": columns, "structure": structure, "rows": rows}


def actor_query(table, column):
    # bytea grouping avoids case/locale/whitespace normalization, including when
    # the database default collation would treat two strings as equivalent.
    return f"""SELECT coalesce(json_agg(json_build_object(
      'identifier',convert_from(raw,'UTF8'), 'identifier_utf8_hex',encode(raw,'hex'),
      'is_null',raw IS NULL, 'is_empty',coalesce(octet_length(raw)=0,false),
      'occurrences',occurrences) ORDER BY raw NULLS FIRST),'[]'::json)
    FROM (SELECT convert_to({identifier(column)}::text,'UTF8') raw, count(*) occurrences
          FROM public.{identifier(table)} GROUP BY 1) actors;"""


def save(name, value):
    with (ROOT / name).open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=True, indent=2)
        stream.write("\n")


def file_hash(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def interrupted(signum, frame):
    raise Blocked("Operator interruption; performing bounded cleanup.")


def execute():
    require(pwd.getpwuid(os.geteuid()).pw_name == "postgres", "Run manually as OS postgres.")
    os.umask(0o077)
    parent = ROOT.parent.lstat()
    require(stat.S_ISDIR(parent.st_mode) and not ROOT.parent.is_symlink(),
            "Workspace parent is not a regular directory.")
    require(not os.path.lexists(ROOT), "Workspace already exists; do not reuse or remove it.")
    before = source_state()  # Target pinning, not a repeated security review.
    storage = os.statvfs(ROOT.parent)
    # Conservative bound for archive + data + WAL + verification on this small DB.
    require(storage.f_bavail * storage.f_frsize >= 1024**3 + 8 * before["database_bytes"],
            "Insufficient free space for the bounded isolated operation.")
    ROOT.mkdir(mode=0o700)
    data, socket, archive = ROOT / "data", ROOT / "socket", ROOT / "p2.dump"
    socket.mkdir(mode=0o700)
    evidence = {"status": "IN_PROGRESS", "source_system_identifier": SOURCE_ID,
                "source_database": "p2", "backup_role_oid": BACKUP_OID,
                "source_before": before, "workspace": str(ROOT),
                "restore_role": RESTORE_ROLE, "copy_database": COPY_DB,
                "actor_fields": [list(field) for field in ACTOR_FIELDS]}
    snapshot = None
    login_uncertain = False
    cluster_attempted = False
    failure = None
    cleanup_errors = []
    try:
        login_uncertain = True  # Also covers a lost acknowledgement after COMMIT.
        try:
            toggle_login(True)
            snapshot = Snapshot(source=True)
            backup_identity = snapshot.query(f"""SELECT json_build_object(
              'database',current_database(),'session_user',session_user,
              'current_user',current_user,
              'role_oid',(SELECT oid::bigint FROM pg_roles WHERE rolname=session_user),
              'database_oid',(SELECT oid::bigint FROM pg_database WHERE datname=current_database()));""",
                stage="backup_identity")
            require(backup_identity == {"database": "p2", "session_user": BACKUP_ROLE,
                    "current_user": BACKUP_ROLE, "role_oid": BACKUP_OID,
                    "database_oid": before["database_oid"]},
                    "Actual backup session identity does not match the approved source/role.")
            evidence["backup_session"] = backup_identity
            snapshot_id = snapshot.query("SELECT to_json(pg_export_snapshot());", stage="export_snapshot")
            require(isinstance(snapshot_id, str) and re.fullmatch(r"[0-9A-Fa-f-]+", snapshot_id),
                    "Invalid exported snapshot identifier.")
            source = baseline(snapshot)
            save("source_baseline.json", source)
            run("pg_dump", ["-w", *connection(source=True, backup=True),
                            "--format=custom", "--snapshot=" + snapshot_id,
                            "--file=" + str(archive)], timeout=600)
            require(source == baseline(snapshot), "Source snapshot baseline changed during backup.")
            evidence["snapshot_id"] = snapshot_id
        except SnapshotFailure as error:
            # Preserve the primary diagnostic even if subsequent cleanup fails.
            evidence["snapshot_diagnostic"] = error.diagnostic
            raise
        finally:
            # Disable new logins immediately after backup use, before restoration.
            # This guard runs for errors, timeouts, SIGINT and SIGTERM as well.
            try:
                toggle_login(False)
                login_uncertain = False
            finally:
                if snapshot is not None:
                    snapshot.close()
                    snapshot = None
        evidence["source_after_backup"] = source_state(before["database_oid"])
        require(archive.is_file() and archive.stat().st_size > 0, "Backup archive is empty.")
        archive_hash = file_hash(archive)
        run("pg_restore", ["--list", str(archive)])  # Validate archive directory, suppress output.
        evidence["archive_sha256"] = archive_hash
        evidence["archive_bytes"] = archive.stat().st_size
        run("initdb", ["-D", str(data), "-U", RESTORE_ROLE, "--encoding=UTF8",
                       "--locale=C.UTF-8", "--auth-local=trust", "--auth-host=reject"],
            readonly=False)
        cluster_attempted = True
        run("pg_ctl", ["-D", str(data), "-l", str(ROOT / "postgres.log"), "-w", "start",
                       "-o", f"-k {socket} -p {PORT} -c listen_addresses='' "
                             "-c unix_socket_permissions=0700"], readonly=False)
        # Connect to postgres only in the explicit private socket, never the source.
        isolated_admin = ["-h", str(socket), "-p", PORT, "-U", RESTORE_ROLE, "-d", "postgres"]
        identity = json.loads(run("psql", ["-X", "-w", "-qAt", "-v", "ON_ERROR_STOP=1",
                                          *isolated_admin], sql=f"""SELECT json_build_object(
          'system_identifier',(SELECT system_identifier::text FROM pg_control_system()),
          'data_directory',current_setting('data_directory'),
          'listener',current_setting('listen_addresses'),
          'socket',current_setting('unix_socket_directories'),
          'port',current_setting('port'),'operator',current_user,
          'databases',(SELECT json_agg(datname ORDER BY datname) FROM pg_database));"""))
        require(identity["system_identifier"] != SOURCE_ID
                and identity["data_directory"] == str(data) and identity["listener"] == ""
                and identity["socket"] == str(socket) and identity["port"] == PORT
                and identity["operator"] == RESTORE_ROLE
                and identity["databases"] == ["postgres", "template0", "template1"],
                "Fresh restored-copy cluster isolation could not be established.")
        evidence["isolated_cluster"] = identity
        run("psql", ["-X", "-w", "-qAt", "-v", "ON_ERROR_STOP=1", *isolated_admin],
            sql=f'CREATE DATABASE {identifier(COPY_DB)} TEMPLATE template0;', readonly=False)
        require(file_hash(archive) == archive_hash, "Archive hash changed before restoration.")
        run("pg_restore", ["-w", *connection(), "--exit-on-error", "--single-transaction",
                           "--no-owner", "--no-privileges", str(archive)],
            readonly=False, timeout=600)
        require(file_hash(archive) == archive_hash, "Archive hash changed after restoration.")
        snapshot = Snapshot()
        restored_identity = snapshot.query(f"""SELECT json_build_object(
          'database',current_database(),'operator',current_user,
          'data_directory',current_setting('data_directory'),
          'system_identifier',(SELECT system_identifier::text FROM pg_control_system()));""",
            stage="copy_identity")
        require(restored_identity == {"database": COPY_DB, "operator": RESTORE_ROLE,
                "data_directory": str(data), "system_identifier": identity["system_identifier"]},
                "Restored database connection identity mismatch.")
        restored = baseline(snapshot)
        save("restored_baseline.json", restored)
        require(source == restored, "Restored schema/count/row-hash baseline differs from source snapshot.")
        inventory = []
        for table, column in ACTOR_FIELDS:
            entries = snapshot.query(actor_query(table, column), stage="actor_inventory")
            require(sum(entry["occurrences"] for entry in entries) == restored["rows"][table]["count"],
                    "Actor inventory occurrence count differs from the restored table count.")
            inventory.append({"schema": "public", "table": table, "column": column, "entries": entries})
        save("actor_inventory.json", {"source_archive_sha256": archive_hash,
             "copy_identity": restored_identity, "fields": inventory,
             "mappings_applied": False})
        snapshot.close()
        snapshot = None
        evidence["source_after_restore"] = source_state(before["database_oid"])
        evidence["integrity"] = "PASS: base-table columns, constraints/indexes/triggers/views, all 37 table counts and SHA-256 row multisets match the backup snapshot"
        evidence["inventory"] = str(ROOT / "actor_inventory.json")
        evidence["status"] = "PASS"
    except Exception as error:
        if isinstance(error, SnapshotFailure):
            evidence.setdefault("snapshot_diagnostic", error.diagnostic)
        failure = str(error) if isinstance(error, Blocked) else f"Operation failed ({type(error).__name__}); details suppressed."
        evidence["status"] = "BLOCKED"
        evidence["failure"] = failure
    finally:
        # Do not let a repeated handled signal interrupt the cleanup sequence.
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        if login_uncertain:
            try:
                toggle_login(False)
            except Exception:
                cleanup_errors.append("NOLOGIN cleanup unconfirmed; owner intervention required.")
        if snapshot is not None:
            try:
                snapshot.close()
            except Exception:
                cleanup_errors.append("Snapshot connection cleanup unconfirmed.")
        if cluster_attempted:
            try:
                run("pg_ctl", ["-D", str(data), "-m", "fast", "-w", "stop"], readonly=False)
                evidence["isolated_cluster_stopped"] = True
            except Exception:
                cleanup_errors.append("Isolated cluster stop unconfirmed; owner intervention required.")
        try:
            evidence["source_final"] = source_state(before["database_oid"])
        except Exception:
            cleanup_errors.append("Final source identity/NOLOGIN/session verification unconfirmed.")
        if cleanup_errors:
            evidence["status"] = "BLOCKED"
            evidence["cleanup_errors"] = cleanup_errors
        save("execution_evidence.json", evidence)
    if evidence["status"] != "PASS":
        print("BLOCKED: " + (failure or "Cleanup verification failed."))
        for message in cleanup_errors:
            print(message)
        print(f"Protected evidence: {ROOT}/execution_evidence.json")
        return 1
    print("PASS: protected backup restored in isolated cluster; historical actor inventory verified.")
    print(f"Archive: {archive}; SHA-256: {archive_hash}")
    print(f"Inventory: {ROOT}/actor_inventory.json")
    print(f"Evidence: {ROOT}/execution_evidence.json")
    print(f"Backup role: {BACKUP_ROLE}, OID {BACKUP_OID}, NOLOGIN; no active backup sessions.")
    print("Isolated cluster stopped; protected archive/data/evidence retained. No actor values printed.")
    print("STOP: owner review required. T24 remains BLOCKED; T25 unauthorized.")
    return 0


def main():
    signal.signal(signal.SIGINT, interrupted)
    signal.signal(signal.SIGTERM, interrupted)
    try:
        return execute()
    except Exception as error:
        message = str(error) if isinstance(error, Blocked) else f"Pre-operation failure ({type(error).__name__}); details suppressed."
        print("BLOCKED: " + message)
        print("STOP; do not rerun automatically or remove an existing workspace.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
