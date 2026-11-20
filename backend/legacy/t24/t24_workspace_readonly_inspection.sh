#!/usr/bin/env bash
sudo -u postgres /usr/bin/env -i \
  PATH=/usr/lib/postgresql/18/bin:/usr/bin:/bin \
  PGPASSFILE=/nonexistent/t24-no-password-file \
  PGCONNECT_TIMEOUT=5 \
  PGAPPNAME=t24_workspace_readonly_inspection \
  PGOPTIONS='-c default_transaction_read_only=on' \
  /bin/bash --noprofile --norc -s <<'INSPECT'
set -euo pipefail

/usr/bin/python3 -B - <<'PY'
import json
import os
from pathlib import Path
import pwd
import stat

root = Path("/var/lib/postgresql/t24-actor-discovery")
uid = os.geteuid()
if pwd.getpwuid(uid).pw_name != "postgres":
    raise SystemExit("STOP: expected OS operator postgres.")

def report(kind, **fields):
    print(json.dumps({"kind": kind, **fields}, ensure_ascii=True, sort_keys=True))

def metadata(path):
    s = path.lstat()
    report("filesystem", path=str(path), uid=s.st_uid, gid=s.st_gid,
           mode=oct(stat.S_IMODE(s.st_mode)), bytes=s.st_size,
           directory=stat.S_ISDIR(s.st_mode), regular=stat.S_ISREG(s.st_mode),
           socket=stat.S_ISSOCK(s.st_mode), symlink=stat.S_ISLNK(s.st_mode))
    return s

root_info = metadata(root)
if not stat.S_ISDIR(root_info.st_mode) or root.is_symlink():
    raise SystemExit("STOP: workspace is not a regular directory; no traversal attempted.")
if root_info.st_uid != uid or stat.S_IMODE(root_info.st_mode) != 0o700:
    raise SystemExit("STOP: workspace ownership/mode differs from expected postgres/0700.")

for directory in (root, root / "data", root / "socket"):
    if directory != root:
        try:
            s = metadata(directory)
        except FileNotFoundError:
            report("directory_absent", path=str(directory))
            continue
        if not stat.S_ISDIR(s.st_mode) or directory.is_symlink():
            report("directory_not_traversed", path=str(directory))
            continue
    entries = sorted(directory.iterdir(), key=lambda p: p.name)
    for path in entries[:200]:
        metadata(path)
    if len(entries) > 200:
        report("listing_incomplete", path=str(directory), total_entries=len(entries))

def read_private(path, limit):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        s = os.fstat(stream.fileno())
        if (not stat.S_ISREG(s.st_mode) or s.st_uid != uid
                or stat.S_IMODE(s.st_mode) & 0o077 or s.st_size > limit):
            raise ValueError("Unexpected file type, ownership, permissions or size")
        return stream.read(limit + 1)

data = root / "data"
if data.is_dir() and not data.is_symlink():
    try:
        lines = read_private(data / "postmaster.pid", 4096).decode("utf-8").splitlines()
        pid = int(lines[0])
        report("postmaster_pid_file", pid=pid,
               proc_entry_exists=Path(f"/proc/{pid}").exists(),
               data_path_matches=len(lines) > 1 and lines[1] == str(data),
               port=int(lines[3]) if len(lines) > 3 and lines[3].isdigit() else None,
               socket_path_matches=len(lines) > 4 and lines[4] == str(root / "socket"),
               recorded_listener_empty=len(lines) > 5 and lines[5] == "",
               recorded_ready=len(lines) > 7 and lines[7].strip() == "ready")
    except FileNotFoundError:
        report("postmaster_pid_file_absent")
    except Exception as error:
        report("postmaster_pid_file_unreadable", error_type=type(error).__name__)

try:
    evidence = json.loads(read_private(root / "execution_evidence.json", 1048576))
    status = evidence.get("status")
    report("recorded_evidence",
           status=status if status in ("PASS", "BLOCKED", "IN_PROGRESS") else "UNRECOGNIZED",
           source_system_identifier_matches=
               evidence.get("source_system_identifier") == "7675862123398147199",
           backup_role_oid_matches=evidence.get("backup_role_oid") == 6686892,
           isolated_cluster_stopped_recorded=evidence.get("isolated_cluster_stopped") is True,
           failure_recorded="failure" in evidence,
           cleanup_errors_recorded=bool(evidence.get("cleanup_errors")),
           integrity_result_present="integrity" in evidence)
    for key in ("source_before", "source_after_backup", "source_after_restore", "source_final"):
        state = evidence.get(key)
        if isinstance(state, dict):
            report("recorded_source_state", stage=key,
                   identity_ok=state.get("identity_ok") is True,
                   role_nologin=state.get("role_nologin") is True,
                   database_oid=state.get("database_oid")
                       if type(state.get("database_oid")) is int else None,
                   backup_sessions=state.get("backup_sessions")
                       if type(state.get("backup_sessions")) is int else None)
except FileNotFoundError:
    report("execution_evidence_absent")
except Exception as error:
    report("execution_evidence_unreadable", error_type=type(error).__name__)

inaccessible = 0
postgres_processes = 0
workspace_references = 0
for proc in sorted(Path("/proc").iterdir(), key=lambda p: p.name):
    if not proc.name.isdigit():
        continue
    try:
        comm = (proc / "comm").read_text().strip()
        cmdline = (proc / "cmdline").read_bytes()
        cmd_ref = os.fsencode(str(root)) in cmdline
        try:
            cwd = os.readlink(proc / "cwd")
            cwd_ref = cwd == str(root) or cwd.startswith(str(root) + "/")
        except OSError:
            cwd_ref = False
        if comm != "postgres" and not cmd_ref and not cwd_ref:
            continue
        status = (proc / "status").read_text().splitlines()
        ppid = next(int(line.split()[1]) for line in status if line.startswith("PPid:"))
        process_uid = proc.stat().st_uid
        postgres_processes += comm == "postgres"
        workspace_references += cmd_ref or cwd_ref
        report("process", pid=int(proc.name), ppid=ppid, uid=process_uid,
               postgres=comm == "postgres",
               command_references_workspace=cmd_ref,
               cwd_references_workspace=cwd_ref)
    except (FileNotFoundError, ProcessLookupError):
        continue
    except PermissionError:
        inaccessible += 1

report("process_scan", postgres_processes=postgres_processes,
       workspace_references=workspace_references,
       inaccessible_proc_entries=inaccessible)

bound_sockets = 0
for line in Path("/proc/net/unix").read_text().splitlines()[1:]:
    fields = line.split(maxsplit=7)
    if len(fields) == 8 and (
        fields[7] == str(root) or fields[7].startswith(str(root) + "/")
    ):
        bound_sockets += 1
        report("kernel_unix_socket", path=fields[7], flags=fields[3],
               socket_type=fields[4], state=fields[5], inode=fields[6])
report("socket_scan", workspace_kernel_socket_entries=bound_sockets)
PY

/usr/lib/postgresql/18/bin/psql \
  -X -w -h /var/run/postgresql -p 5432 -U postgres -d p2 \
  -v ON_ERROR_STOP=1 -P pager=off <<'SQL'
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL statement_timeout = '15s';
SET LOCAL lock_timeout = '2s';

SELECT current_database() = 'p2'
   AND session_user = 'postgres'
   AND current_user = 'postgres'
   AND current_setting('server_version_num')::integer / 10000 = 18
   AND current_setting('data_directory') = '/var/lib/postgresql/18/main'
   AND current_setting('port') = '5432'
   AND system_identifier::text = '7675862123398147199'
   AND NOT pg_is_in_recovery() AS source_identity_ok
FROM pg_control_system()
\gset

\if :source_identity_ok
\else
  \echo 'STOP: unexpected original source identity.'
  SELECT 1 / 0 AS source_identity_mismatch;
\endif

SELECT current_database() AS source_database,
       system_identifier::text AS system_identifier,
       current_setting('server_version') AS server_version,
       current_setting('data_directory') AS data_directory,
       current_setting('listen_addresses') AS listener,
       pg_database_size(current_database()) AS source_database_bytes
FROM pg_control_system();

SELECT oid AS database_oid, datname, pg_get_userbyid(datdba) AS owner,
       pg_encoding_to_char(encoding) AS encoding, datcollate, datctype,
       datallowconn
FROM pg_database
WHERE datname = 'p2';

SELECT expected.role_name AS expected_role, r.oid AS actual_oid,
       r.oid = 6686892::oid AS oid_matches,
       NOT r.rolcanlogin AS is_nologin,
       r.rolsuper, r.rolcreatedb, r.rolcreaterole,
       r.rolreplication, r.rolbypassrls,
       (SELECT count(*) FROM pg_stat_activity
        WHERE usesysid = r.oid) AS active_sessions
FROM (VALUES ('p2_backup_ro'::name)) AS expected(role_name)
LEFT JOIN pg_roles r ON r.rolname = expected.role_name;

SELECT count(*) FILTER (WHERE c.relkind = 'r') AS public_base_tables,
       count(*) FILTER (WHERE c.relkind = 'S') AS public_sequences,
       count(*) FILTER (WHERE c.relkind = 'v') AS public_views
FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public';

SELECT version_num AS source_alembic_revision
FROM public.alembic_version;

ROLLBACK;
SELECT 'Read-only inspection complete; no cleanup, backup, restore or role change performed.'
       AS result;
SQL
INSPECT
