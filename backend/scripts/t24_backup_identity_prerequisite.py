"""Manual operator procedure for the approved local backup-role prerequisite.

Run as OS postgres through the owner's existing interactive sudo path:
  sudo -u postgres env -i PATH=/usr/lib/postgresql/18/bin:/usr/bin:/bin \
    python3 - apply < backend/scripts/t24_backup_identity_prerequisite.py

Rollback (use the protected snapshot directory printed by apply):
  sudo -u postgres env -i PATH=/usr/lib/postgresql/18/bin:/usr/bin:/bin \
    python3 - rollback SNAPSHOT_DIR < backend/scripts/t24_backup_identity_prerequisite.py

No source records, dumps, restores, password changes or T24 adoption are used.
Use an exclusive operator maintenance window: do not concurrently edit roles/configuration.
Cleanup is OID-bound. Uncertain creation commits require explicit operator recovery;
an existing role is never adopted or cleaned up merely because its name matches.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import pwd
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time


ROLE = "p2_backup_ro"
MAP = "p2_backup_local"
PSQL = "/usr/lib/postgresql/18/bin/psql"
SOCKET = "/var/run/postgresql"
CONFIG = Path("/etc/postgresql/18/main")
SYSTEM_ID = "7675862123398147199"
HBA_PREFIX = (
    b"# S01 local backup identity: approved role-specific restrictions\n"
    b"local p2 p2_backup_ro peer map=p2_backup_local\n"
    b"local all p2_backup_ro reject\n"
    b"host all p2_backup_ro all reject\n"
)
IDENT_PREFIX = b"p2_backup_local postgres p2_backup_ro\n"
STATE_VERSION = 2
PHASES = frozenset((
    "prepared", "create_pending", "role_created", "auth_installing",
    "auth_installed", "auth_reloaded", "verifying", "verified",
    "rollback_pending", "auth_restored", "drop_pending", "role_dropped", "rolled_back",
))


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def identifier(value):
    return '"' + value.replace('"', '""') + '"'


def execute(statement, *, write=False, user="postgres", database="p2",
            host=SOCKET, sslmode="disable"):
    require(host in (SOCKET, "127.0.0.1", "::1"), "Only local connection paths are allowed.")
    require("=" not in database and not database.startswith(("postgres://", "postgresql://")),
            "A database name must not be interpreted as a connection string.")
    require(not write or user == "postgres", "Backup connections must remain read-only.")
    environment = {
        "PATH": "/usr/lib/postgresql/18/bin:/usr/bin:/bin",
        "LC_ALL": "C",
        "PGCONNECT_TIMEOUT": "5",
        "PGAPPNAME": "p2_backup_identity_prerequisite",
        "PGOPTIONS": "-c default_transaction_read_only=on",
        "PGPASSFILE": "/nonexistent/t24-no-password-file",
        "PGSSLMODE": sslmode,
    }
    transaction = "READ WRITE" if write else "READ ONLY"
    script = (
        f"BEGIN {transaction}; SET LOCAL search_path=pg_catalog; "
        "SET LOCAL statement_timeout='15s'; SET LOCAL lock_timeout='2s';\n"
        + statement + ("\nCOMMIT;" if write else "\nROLLBACK;")
    )
    return subprocess.run(
        [PSQL, "-X", "-w", "-qAt", "-v", "ON_ERROR_STOP=1", "-P", "pager=off",
         "-h", host, "-p", "5432", "-U", user, "-d", database],
        input=script, text=True, capture_output=True, env=environment,
        timeout=25, check=False,
    )


def sql(statement, *, write=False):
    result = execute(statement, write=write)
    require(result.returncode == 0,
            "Administrative SQL failed; STOP. " + result.stderr.strip())
    return result.stdout.strip()


def value(statement):
    result = sql(statement)
    if result in ("t", "f"):
        return result == "t"
    return json.loads(result)


def check_target():
    require(value("""
        SELECT current_database()='p2' AND session_user='postgres'
          AND current_user='postgres'
          AND current_setting('server_version_num')::integer/10000=18
          AND current_setting('data_directory')='/var/lib/postgresql/18/main'
          AND current_setting('hba_file')='/etc/postgresql/18/main/pg_hba.conf'
          AND current_setting('ident_file')='/etc/postgresql/18/main/pg_ident.conf'
          AND current_setting('port')='5432'
          AND system_identifier::text='7675862123398147199'
          AND NOT pg_is_in_recovery()
        FROM pg_control_system();
    """), "Unexpected server identity/configuration; STOP.")


def catalog():
    return value("""
        SELECT coalesce(jsonb_agg(jsonb_build_object(
            'name',c.relname,'kind',c.relkind,'owner',pg_get_userbyid(c.relowner),
            'rls',c.relrowsecurity,'forced_rls',c.relforcerowsecurity
        ) ORDER BY c.relname),'[]'::jsonb)
        FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname='public' AND c.relkind IN ('r','p','v','m','f','S');
    """)


def existing_acl_fingerprint():
    # Expand NULL ACLs to defaults and exclude only the new identity's grants.
    return sql("""
        WITH entries AS (
          SELECT 'database' AS kind,d.oid,d.datdba AS owner,a.*
          FROM pg_database d CROSS JOIN LATERAL
            aclexplode(coalesce(d.datacl,acldefault('d',d.datdba))) a
          UNION ALL
          SELECT 'schema',n.oid,n.nspowner,a.* FROM pg_namespace n
          CROSS JOIN LATERAL aclexplode(coalesce(n.nspacl,
            acldefault('n',n.nspowner))) a
          WHERE n.nspname !~ '^pg_' AND n.nspname<>'information_schema'
          UNION ALL
          SELECT 'relation',c.oid,c.relowner,a.* FROM pg_class c
          JOIN pg_namespace n ON n.oid=c.relnamespace
          CROSS JOIN LATERAL aclexplode(coalesce(c.relacl,
            acldefault(CASE WHEN c.relkind='S' THEN 's'::"char"
                            ELSE 'r'::"char" END,c.relowner))) a
          WHERE n.nspname='public' AND c.relkind IN ('r','p','v','m','f','S')
        )
        SELECT md5(coalesce(jsonb_agg(to_jsonb(e)
          ORDER BY kind,oid,owner,grantor,grantee,privilege_type,is_grantable)::text,'[]'))
        FROM entries e WHERE grantee IS DISTINCT FROM
          (SELECT oid FROM pg_roles WHERE rolname='p2_backup_ro');
    """)


def settings_fingerprint():
    # Only a digest leaves the server; setting values are not displayed/saved.
    return sql("""
        SELECT md5(jsonb_agg(jsonb_build_array(name,setting,pending_restart)
          ORDER BY name)::text) FROM pg_settings;
    """)


def guard_configuration(expected_settings=None):
    require(value("""
        SELECT NOT EXISTS(SELECT FROM pg_file_settings WHERE error IS NOT NULL)
          AND NOT EXISTS(SELECT FROM pg_settings WHERE pending_restart)
          AND NOT EXISTS (
            SELECT FROM (SELECT DISTINCT sourcefile FROM pg_file_settings) files
            WHERE (pg_stat_file(sourcefile,true)).modification>pg_conf_load_time()
          );
    """), "Unrelated configuration changes/errors may be pending; do not reload them.")
    if expected_settings is not None:
        require(settings_fingerprint() == expected_settings,
                "Effective PostgreSQL settings differ from the snapshot; STOP before changes/reload.")


def auth_valid():
    return value("""
        SELECT NOT EXISTS(SELECT FROM pg_hba_file_rules WHERE error IS NOT NULL)
          AND NOT EXISTS(SELECT FROM pg_ident_file_mappings WHERE error IS NOT NULL);
    """)


def check_auth_prefix():
    require(auth_valid(), "Authentication files contain parse errors; STOP.")
    rules = value("""
        SELECT jsonb_agg(jsonb_build_array(type,database,user_name,address,
          auth_method,coalesce(options,ARRAY[]::text[])) ORDER BY rule_number)
        FROM pg_hba_file_rules WHERE rule_number<=3;
    """)
    require(rules == [
        ["local", ["p2"], [ROLE], None, "peer", ["map=" + MAP]],
        ["local", ["all"], [ROLE], None, "reject", []],
        ["host", ["all"], [ROLE], "all", "reject", []],
    ], "The role restrictions are not the first three HBA rules; STOP.")
    require(value("""
        SELECT count(*)=1 AND bool_and(sys_name='postgres' AND pg_username='p2_backup_ro')
        FROM pg_ident_file_mappings WHERE map_name='p2_backup_local';
    """), "Peer mapping is not the exact approved mapping; STOP.")


def reload_auth(expected_settings):
    guard_configuration(expected_settings)
    before = sql("SELECT pg_conf_load_time();")
    require(sql("SELECT pg_reload_conf();") == "t", "Reload signal failed; STOP.")
    for _ in range(30):
        if sql("SELECT pg_conf_load_time();") != before:
            return
        time.sleep(0.1)
    raise RuntimeError("Reload processing was not observed; STOP.")


def fsync_directory(directory):
    descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def atomic_write(path, content, info=None):
    fd, temporary = tempfile.mkstemp(prefix=".t24-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
            stream.flush()
            if info is not None:
                os.fchown(stream.fileno(), info.st_uid, info.st_gid)
                os.fchmod(stream.fileno(), stat.S_IMODE(info.st_mode))
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        fsync_directory(path.parent)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def replace_preserving(path, content):
    atomic_write(path, content, path.stat())


def expected_images(original_hba, original_ident):
    require(b"p2_backup_ro" not in original_hba and MAP.encode() not in original_ident,
            "Existing backup-role authentication configuration found; STOP.")
    return HBA_PREFIX + original_hba, IDENT_PREFIX + original_ident


def require_owned_image(current, original, installed):
    require(current in (original, installed),
            "Authentication file changed outside this procedure; do not overwrite it.")


def save_state(directory, state):
    content = (json.dumps(state, indent=2) + "\n").encode("utf-8")
    atomic_write(directory / "state.json", content)


def transition(directory, state, phase, **updates):
    require(phase in PHASES, "Unknown recovery phase.")
    updated = dict(state, **updates, phase=phase)
    save_state(directory, updated)
    state.clear()
    state.update(updated)


def load_state(directory):
    require(directory.is_dir() and not directory.is_symlink()
            and directory.stat().st_uid == os.geteuid()
            and stat.S_IMODE(directory.stat().st_mode) == 0o700,
            "Rollback snapshot must be an operator-owned mode-0700 directory.")
    try:
        state = json.loads((directory / "state.json").read_text())
    except (OSError, ValueError) as error:
        raise RuntimeError("Unreadable recovery state; explicit operator recovery required.") from error
    require(isinstance(state, dict) and state.get("version") == STATE_VERSION,
            "Unbound/legacy recovery state; explicit operator recovery required.")
    require(state.get("consumed") is False and state.get("phase") in PHASES
            and state["phase"] != "rolled_back",
            "Snapshot is consumed or has an invalid phase; no changes are permitted.")
    require(state.get("system_identifier") == SYSTEM_ID, "Rollback cluster mismatch.")
    oid = state.get("role_oid")
    require(oid is None or (type(oid) is int and 0 < oid < 2**32),
            "Invalid role OID in recovery state; explicit operator recovery required.")
    require(oid is not None or state["phase"] in ("prepared", "create_pending"),
            "Recovery phase lacks a role OID; explicit operator recovery required.")
    require(all(key in state for key in (
        "original_sha256", "settings_fingerprint", "existing_acl_fingerprint"
    )), "Incomplete recovery state; explicit operator recovery required.")
    return state


def current_role_oid():
    return value("""
        SELECT coalesce((SELECT to_jsonb(oid::bigint) FROM pg_roles
          WHERE rolname='p2_backup_ro'),'null'::jsonb);
    """)


def reconcile_role(state):
    actual = current_role_oid()
    expected = state["role_oid"]
    if expected is None:
        require(actual is None,
                "Creation commit is ambiguous: an unbound role exists. "
                "Explicit operator recovery required; no automatic adoption/cleanup.")
    elif state["phase"] == "role_dropped":
        require(actual is None, "A later role generation exists; stale snapshot rejected.")
    elif actual != expected:
        require(actual is None and state["phase"] == "drop_pending",
                "Role OID mismatch or unexpected disappearance; stale snapshot rejected.")
    return actual


def bound_role_sql(statement, oid):
    require(type(oid) is int and 0 < oid < 2**32, "Invalid bound role OID.")
    require(current_role_oid() == oid, "Role OID mismatch; no role changes are permitted.")
    # Repeat the identity assertion inside the same transaction as the mutation.
    guard = f"""
        SELECT 1 / CASE WHEN EXISTS(SELECT FROM pg_roles
          WHERE rolname='p2_backup_ro' AND oid={oid}::oid) THEN 1 ELSE 0 END;
    """
    sql(guard + statement, write=True)


def verify_privileges():
    require(value("""
        SELECT NOT r.rolsuper AND NOT r.rolcreatedb AND NOT r.rolcreaterole
          AND NOT r.rolinherit AND NOT r.rolreplication AND NOT r.rolbypassrls
          AND NOT EXISTS(SELECT FROM pg_auth_members WHERE member=r.oid OR roleid=r.oid)
          AND NOT EXISTS(SELECT FROM pg_database WHERE datdba=r.oid)
          AND NOT EXISTS(SELECT FROM pg_namespace WHERE nspowner=r.oid)
          AND NOT EXISTS(SELECT FROM pg_class WHERE relowner=r.oid)
          AND NOT EXISTS(SELECT FROM pg_proc WHERE proowner=r.oid)
          AND has_database_privilege(r.oid,'p2','CONNECT')
          AND has_schema_privilege(r.oid,'public','USAGE')
          AND NOT has_schema_privilege(r.oid,'public','CREATE')
          AND NOT EXISTS (
            SELECT FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname='public' AND (
              (c.relkind IN ('r','p') AND (
                NOT has_table_privilege(r.oid,c.oid,'SELECT') OR
                has_table_privilege(r.oid,c.oid,'INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER,MAINTAIN') OR
                has_any_column_privilege(r.oid,c.oid,'INSERT,UPDATE,REFERENCES'))) OR
              (c.relkind='S' AND (NOT has_sequence_privilege(r.oid,c.oid,'SELECT') OR
                has_sequence_privilege(r.oid,c.oid,'USAGE,UPDATE'))) OR
              (c.relkind IN ('v','m','f') AND
                has_table_privilege(r.oid,c.oid,'SELECT,INSERT,UPDATE,DELETE'))
            )
          )
        FROM pg_roles r WHERE r.rolname='p2_backup_ro';
    """), "Effective backup-role privileges differ from the approved set; STOP.")


def verify_authentication():
    result = execute("SELECT current_user;", user=ROLE)
    require(result.returncode == 0 and result.stdout.strip() == ROLE,
            "Approved peer login failed; STOP. " + result.stderr.strip())
    others = value("SELECT jsonb_agg(datname ORDER BY datname) FROM pg_database "
                   "WHERE datallowconn AND datname<>'p2';")
    checks = [(SOCKET, database, "disable") for database in others]
    checks += [(host, "p2", ssl) for host in ("127.0.0.1", "::1")
               for ssl in ("disable", "require")]
    for host, database, ssl in checks:
        result = execute("SELECT current_user;", user=ROLE, database=database,
                         host=host, sslmode=ssl)
        require(result.returncode != 0 and
                "pg_hba.conf rejects connection" in result.stderr,
                f"Explicit HBA rejection not demonstrated for {host}/{database}/{ssl}; STOP.")
    return len(checks)


def apply():
    check_target()
    require(os.access(CONFIG, os.W_OK) and all(
        not (CONFIG / name).is_symlink()
        and (CONFIG / name).stat().st_uid == os.geteuid()
        and os.access(CONFIG / name, os.R_OK | os.W_OK)
        for name in ('pg_hba.conf', 'pg_ident.conf')
    ), "OS postgres cannot safely replace the authentication files; do not change OS permissions.")
    require(current_role_oid() is None,
            "p2_backup_ro already exists; do not change an existing identity.")
    require(auth_valid(), "Original authentication files have parse errors; STOP.")
    guard_configuration()
    objects = catalog()
    require(len([o for o in objects if o['kind'] == 'r']) == 37 and
            len([o for o in objects if o['kind'] == 'S']) == 19 and
            len([o for o in objects if o['kind'] == 'v']) == 1 and len(objects) == 57 and
            all(o['owner'] == 'p2admin' and not o['rls'] and not o['forced_rls'] for o in objects),
            "Source object inventory/ownership changed; STOP for reconciliation.")
    require(value("""
        SELECT pg_get_userbyid(datdba)='p2admin'
          AND NOT EXISTS(SELECT FROM pg_largeobject_metadata)
          AND NOT EXISTS(SELECT FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
            WHERE n.nspname !~ '^pg_' AND n.nspname<>'information_schema' AND p.prosecdef)
          AND NOT EXISTS(SELECT FROM pg_namespace
            WHERE nspname !~ '^pg_' AND nspname NOT IN ('public','information_schema'))
        FROM pg_database WHERE datname='p2';
    """), "Source metadata no longer matches the inspected boundary; STOP.")
    originals = [(CONFIG / name).read_bytes() for name in ('pg_hba.conf','pg_ident.conf')]
    installed = expected_images(*originals)
    directory = Path(tempfile.mkdtemp(prefix="t24-backup-identity-", dir="/var/lib/postgresql"))
    for name in ('pg_hba.conf','pg_ident.conf'):
        shutil.copy2(CONFIG / name, directory / name)
        with (directory / name).open('rb') as stream:
            os.fsync(stream.fileno())
    require([(directory / name).read_bytes() for name in ('pg_hba.conf','pg_ident.conf')] == originals,
            "Authentication files changed while snapshots were captured; STOP.")
    fsync_directory(directory)
    fsync_directory(directory.parent)
    baseline = existing_acl_fingerprint()
    original_settings = settings_fingerprint()
    state = {"version": STATE_VERSION, "system_identifier": SYSTEM_ID,
             "phase": "prepared", "role_oid": None, "consumed": False,
             "existing_acl_fingerprint": baseline,
             "settings_fingerprint": original_settings,
             "original_sha256": [hashlib.sha256(data).hexdigest() for data in originals]}
    save_state(directory, state)
    print(f"Protected rollback snapshot: {directory}", flush=True)
    bound_oid = None
    try:
        tables = ','.join('public.' + identifier(o['name']) for o in objects if o['kind'] == 'r')
        sequences = ','.join('public.' + identifier(o['name']) for o in objects if o['kind'] == 'S')
        transition(directory, state, "create_pending")
        created_oid = sql(
            f"CREATE ROLE {ROLE} NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE "
            f"NOINHERIT NOREPLICATION NOBYPASSRLS; "
            f"GRANT CONNECT ON DATABASE p2 TO {ROLE}; "
            f"GRANT USAGE ON SCHEMA public TO {ROLE}; "
            f"GRANT SELECT ON TABLE {tables} TO {ROLE}; "
            f"GRANT SELECT ON SEQUENCE {sequences} TO {ROLE}; "
            f"SELECT oid::bigint FROM pg_roles WHERE rolname='{ROLE}';", write=True)
        require(created_oid.isdecimal() and 0 < int(created_oid) < 2**32,
                "Creation acknowledgement lacks a valid OID; explicit operator recovery required.")
        bound_oid = int(created_oid)
        transition(directory, state, "role_created", role_oid=bound_oid)
        verify_privileges()
        transition(directory, state, "auth_installing")
        for name, original, replacement in zip(('pg_hba.conf','pg_ident.conf'), originals, installed):
            path = CONFIG / name
            require(current_role_oid() == bound_oid, "Role generation changed; STOP before authentication edits.")
            require(path.read_bytes() == original, "Concurrent authentication edit detected; STOP.")
            replace_preserving(path, replacement)
        transition(directory, state, "auth_installed")
        check_auth_prefix()
        reload_auth(original_settings)
        require(settings_fingerprint() == original_settings,
                "Unrelated effective PostgreSQL settings changed on reload; STOP.")
        transition(directory, state, "auth_reloaded")
        # No password is assigned. Only this operator's exact peer map can authenticate.
        transition(directory, state, "verifying")
        bound_role_sql(f"ALTER ROLE {ROLE} LOGIN;", bound_oid)
        checks = verify_authentication()
        bound_role_sql(f"ALTER ROLE {ROLE} NOLOGIN;", bound_oid)
        require(sql("SELECT NOT rolcanlogin FROM pg_roles WHERE rolname='p2_backup_ro';") == 't',
                "Final NOLOGIN was not confirmed; STOP.")
        require(sql("SELECT count(*) FROM pg_stat_activity WHERE usename='p2_backup_ro';") == '0',
                "Backup sessions remain despite NOLOGIN; STOP without terminating sessions.")
        require(catalog() == objects and existing_acl_fingerprint() == baseline,
                "Existing ownership/PUBLIC/consumer ACLs changed; STOP.")
    finally:
        if bound_oid is not None:
            bound_role_sql(f"ALTER ROLE {ROLE} NOLOGIN;", bound_oid)
    transition(directory, state, "verified", verified=True, final_nologin=True,
               rejected_connections=checks, source_records_read=False,
               mutation_tests="NOT_RUN; disposable infrastructure only")
    print("PASS: peer login, explicit connection denials, metadata privileges, "
          "unchanged existing ownership/ACLs, final NOLOGIN. No dump/restore/T24 performed.")


def rollback(directory):
    state = load_state(directory)
    check_target()
    originals = [(directory / name).read_bytes() for name in ('pg_hba.conf','pg_ident.conf')]
    require([hashlib.sha256(data).hexdigest() for data in originals] == state['original_sha256'],
            "Rollback snapshots changed; STOP.")
    installed = expected_images(*originals)
    actual_oid = reconcile_role(state)
    # Both checks precede state writes, role changes and authentication edits.
    guard_configuration(state['settings_fingerprint'])
    for name, original, replacement in zip(('pg_hba.conf','pg_ident.conf'), originals, installed):
        require_owned_image((CONFIG / name).read_bytes(), original, replacement)
    if actual_oid is None:
        # Creation did not commit, or a recorded DROP committed before its acknowledgement.
        # In either case no role mutation, file replacement or reload is needed/permitted.
        require([(CONFIG / name).read_bytes() for name in ('pg_hba.conf','pg_ident.conf')] == originals,
                "Unbound/absent role with modified authentication files; explicit operator recovery required.")
    else:
        transition(directory, state, "rollback_pending")
        bound_role_sql(f"ALTER ROLE {ROLE} NOLOGIN;", state['role_oid'])
        require(sql("SELECT count(*) FROM pg_stat_activity WHERE usename='p2_backup_ro';") == '0',
                "Backup sessions remain; STOP for the operator. No sessions were terminated.")
        guard_configuration(state['settings_fingerprint'])
        for name, original, replacement in zip(('pg_hba.conf','pg_ident.conf'), originals, installed):
            require(current_role_oid() == state['role_oid'], "Role generation changed; STOP before authentication edits.")
            require_owned_image((CONFIG / name).read_bytes(), original, replacement)
            if (CONFIG / name).read_bytes() != original:
                replace_preserving(CONFIG / name, original)
        require(auth_valid(), "Restored authentication files contain parse errors; STOP.")
        reload_auth(state['settings_fingerprint'])
        require(settings_fingerprint() == state['settings_fingerprint'],
                "Effective PostgreSQL settings differ from the snapshot; STOP without changing them.")
        transition(directory, state, "auth_restored")
        transition(directory, state, "drop_pending")
        bound_role_sql(
            f"REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM {ROLE}; "
            f"REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM {ROLE}; "
            f"REVOKE ALL PRIVILEGES ON SCHEMA public FROM {ROLE}; "
            f"REVOKE ALL PRIVILEGES ON DATABASE p2 FROM {ROLE}; "
            f"DROP ROLE {ROLE};", state['role_oid'])
        transition(directory, state, "role_dropped")
    require(current_role_oid() is None, "A role appeared during rollback; refuse to consume this snapshot.")
    require(existing_acl_fingerprint() == state['existing_acl_fingerprint'],
            "Existing consumer ACLs changed since the snapshot; investigate without overwriting them.")
    transition(directory, state, "rolled_back", consumed=True)
    print("PASS: original authentication bytes restored; new role/grants removed. No data restore.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('apply', 'rollback'))
    parser.add_argument('snapshot', nargs='?', type=Path)
    args = parser.parse_args()
    require(pwd.getpwuid(os.geteuid()).pw_name == 'postgres',
            "Run manually as OS postgres via the existing authorized sudo path.")
    os.umask(0o077)
    for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(number, lambda signum, frame: sys.exit(128 + signum))
    if args.action == 'apply':
        require(args.snapshot is None, 'apply does not accept a snapshot path.')
        apply()
    else:
        require(args.snapshot is not None, 'rollback requires the printed snapshot directory.')
        rollback(args.snapshot)


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print(f"STOP: {error}", file=sys.stderr)
        print("Only an acknowledged, OID-bound creation is eligible for cleanup. "
              "Unknown commits, mismatched OIDs or unreadable state require explicit operator recovery. "
              "Confirm NOLOGIN after any cleanup error; never adopt roles by name or overwrite "
              "independently edited authentication files.", file=sys.stderr)
        sys.exit(1)
