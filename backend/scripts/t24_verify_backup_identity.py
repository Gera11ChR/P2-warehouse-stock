"""Standalone, read-only final verification of the local backup prerequisite.

Manual execution only, from the owner's terminal:
  sudo -u postgres /usr/bin/env -i PATH=/usr/bin:/bin \
    /usr/bin/python3 -B - < backend/scripts/t24_verify_backup_identity.py

No prerequisite imports, role changes, login attempts as the backup role, reloads,
file writes, dumps, restores or migrations. Avoid concurrent administrative edits.
Authentication conclusions combine current metadata/identical verified file images
with the recorded successful authentication tests; NOLOGIN is never lifted.
"""

import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import stat
import subprocess
import sys


SYSTEM_ID = "7675862123398147199"
ROLE = "p2_backup_ro"
CONFIG = Path("/etc/postgresql/18/main")
CANDIDATES = (
    Path("/var/lib/postgresql/t24-backup-identity-963tlgm5"),
    Path("/var/lib/postgresql/t24-backup-identity-963slgm5"),
)
HBA_PREFIX = (
    b"# S01 local backup identity: approved role-specific restrictions\n"
    b"local p2 p2_backup_ro peer map=p2_backup_local\n"
    b"local all p2_backup_ro reject\n"
    b"host all p2_backup_ro all reject\n"
)
IDENT_PREFIX = b"p2_backup_local postgres p2_backup_ro\n"
EXPECTED_RULES = [
    ["local", ["p2"], [ROLE], None, "peer", ["map=p2_backup_local"], 1],
    ["local", ["all"], [ROLE], None, "reject", [], 0],
    ["host", ["all"], [ROLE], "all", "reject", [], 0],
]

HEADER = r"""
BEGIN READ ONLY;
SET LOCAL search_path=pg_catalog;
SET LOCAL statement_timeout='15s';
SET LOCAL lock_timeout='2s';
SELECT current_database()='p2' AND session_user='postgres' AND current_user='postgres'
  AND current_setting('server_version_num')::integer/10000=18
  AND current_setting('data_directory')='/var/lib/postgresql/18/main'
  AND current_setting('hba_file')='/etc/postgresql/18/main/pg_hba.conf'
  AND current_setting('ident_file')='/etc/postgresql/18/main/pg_ident.conf'
  AND current_setting('port')='5432'
  AND system_identifier::text='7675862123398147199'
  AND NOT pg_is_in_recovery() AS target_ok FROM pg_control_system()
\gset
\if :target_ok
\else
SELECT 1/0 AS unexpected_target;
\endif
"""

METADATA_SQL = """
WITH target_role AS (
  SELECT oid,rolcanlogin,rolsuper,rolcreatedb,rolcreaterole,rolinherit,rolreplication,rolbypassrls
  FROM pg_roles WHERE rolname='p2_backup_ro'
),
objects AS (
  SELECT c.oid,c.relkind,c.relowner,c.relrowsecurity,c.relforcerowsecurity,c.relacl
  FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
  WHERE n.nspname='public' AND c.relkind IN ('r','p','v','m','f','S')
), authentication_files AS (
  SELECT current_setting('hba_file') AS path
  UNION SELECT current_setting('ident_file')
  UNION SELECT file_name FROM pg_hba_file_rules
  UNION SELECT file_name FROM pg_ident_file_mappings
)
SELECT jsonb_build_object(
  'role_oid',(SELECT oid::bigint FROM target_role),
  'role_safe',(SELECT NOT rolcanlogin AND NOT rolsuper AND NOT rolcreatedb
    AND NOT rolcreaterole AND NOT rolinherit AND NOT rolreplication AND NOT rolbypassrls
    AND NOT EXISTS(SELECT FROM pg_auth_members WHERE member=r.oid OR roleid=r.oid)
    AND NOT EXISTS(SELECT FROM pg_shdepend
      WHERE refclassid='pg_authid'::regclass AND refobjid=r.oid AND deptype='o')
    FROM target_role r),
  'p2admin_safe',(SELECT rolcanlogin AND rolinherit AND NOT rolsuper
    AND NOT rolcreatedb AND NOT rolcreaterole AND NOT rolreplication AND NOT rolbypassrls
    AND rolconnlimit=-1
    AND NOT EXISTS(SELECT FROM pg_auth_members WHERE member=r.oid OR roleid=r.oid)
    FROM pg_roles r WHERE rolname='p2admin'),
  'database_owner_ok',(SELECT pg_get_userbyid(datdba)='p2admin'
    FROM pg_database WHERE datname='p2'),
  'counts',jsonb_build_array(
    (SELECT count(*) FROM objects WHERE relkind='r'),
    (SELECT count(*) FROM objects WHERE relkind='S'),
    (SELECT count(*) FROM objects WHERE relkind='v'),
    (SELECT count(*) FROM objects)),
  'objects_safe',(SELECT bool_and(pg_get_userbyid(relowner)='p2admin'
    AND NOT relrowsecurity AND NOT relforcerowsecurity) FROM objects),
  'other_source_objects_absent',
    NOT EXISTS(SELECT FROM pg_namespace WHERE nspname !~ '^pg_'
      AND nspname NOT IN ('public','information_schema'))
    AND NOT EXISTS(SELECT FROM pg_largeobject_metadata)
    AND NOT EXISTS(SELECT FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
      WHERE n.nspname !~ '^pg_' AND n.nspname<>'information_schema' AND p.prosecdef),
  'privileges_safe',(SELECT
    has_database_privilege(r.oid,'p2','CONNECT')
    AND has_schema_privilege(r.oid,'public','USAGE')
    AND NOT has_schema_privilege(r.oid,'public','CREATE')
    AND (SELECT bool_and(CASE WHEN c.relkind='S' THEN
      has_sequence_privilege(r.oid,c.oid,'SELECT')
      AND NOT has_sequence_privilege(r.oid,c.oid,'USAGE,UPDATE')
      WHEN c.relkind='r' THEN has_table_privilege(r.oid,c.oid,'SELECT')
      AND NOT has_table_privilege(r.oid,c.oid,
        'INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER,MAINTAIN')
      AND NOT has_any_column_privilege(r.oid,c.oid,'INSERT,UPDATE,REFERENCES')
      WHEN c.relkind='v' THEN
        NOT has_table_privilege(r.oid,c.oid,
          'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER,MAINTAIN')
        AND NOT has_any_column_privilege(r.oid,c.oid,'SELECT,INSERT,UPDATE,REFERENCES')
      ELSE false END) FROM objects c)
    FROM target_role r),
  'direct_grants_safe',(SELECT
    NOT EXISTS(SELECT FROM pg_database d CROSS JOIN LATERAL
      aclexplode(coalesce(d.datacl,acldefault('d',d.datdba))) a
      WHERE a.grantee=r.oid AND
        (d.datname<>'p2' OR a.privilege_type<>'CONNECT' OR a.is_grantable))
    AND NOT EXISTS(SELECT FROM pg_namespace n CROSS JOIN LATERAL
      aclexplode(coalesce(n.nspacl,acldefault('n',n.nspowner))) a
      WHERE a.grantee=r.oid AND
        (n.nspname<>'public' OR a.privilege_type<>'USAGE' OR a.is_grantable))
    AND NOT EXISTS(SELECT FROM objects c CROSS JOIN LATERAL
      aclexplode(coalesce(c.relacl,acldefault(
        CASE WHEN c.relkind='S' THEN 's'::"char" ELSE 'r'::"char" END,c.relowner))) a
      WHERE a.grantee=r.oid AND
        (c.relkind NOT IN ('r','S') OR a.privilege_type<>'SELECT' OR a.is_grantable))
    AND NOT EXISTS(SELECT FROM pg_proc p CROSS JOIN LATERAL
      aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a WHERE a.grantee=r.oid)
    AND NOT EXISTS(SELECT FROM pg_default_acl d CROSS JOIN LATERAL
      aclexplode(d.defaclacl) a WHERE a.grantee=r.oid)
    FROM target_role r),
  'rules',(SELECT jsonb_agg(jsonb_build_array(type,database,user_name,address,
    auth_method,ARRAY(SELECT option FROM unnest(h.options) AS option
      WHERE split_part(option,'=',1)='map'),
    cardinality(coalesce(options,ARRAY[]::text[]))) ORDER BY rule_number)
    FROM pg_hba_file_rules h WHERE rule_number<=3),
  'mapping_ok',(SELECT count(*)=1 AND bool_and(sys_name='postgres'
    AND pg_username='p2_backup_ro') FROM pg_ident_file_mappings
    WHERE map_name='p2_backup_local'),
  'authentication_files_ok',
    NOT EXISTS(SELECT FROM pg_hba_file_rules WHERE error IS NOT NULL)
    AND NOT EXISTS(SELECT FROM pg_ident_file_mappings WHERE error IS NOT NULL)
    AND (SELECT bool_and(coalesce((pg_stat_file(path,true)).modification
      <=pg_conf_load_time(),false)) FROM authentication_files),
  'configuration_clean',
    NOT EXISTS(SELECT FROM pg_file_settings WHERE error IS NOT NULL)
    AND NOT EXISTS(SELECT FROM pg_settings WHERE pending_restart)
    AND NOT EXISTS(SELECT FROM (SELECT DISTINCT sourcefile FROM pg_file_settings) files
      WHERE coalesce((pg_stat_file(sourcefile,true)).modification>pg_conf_load_time(),true)),
  'wildcard_listener',current_setting('listen_addresses')='*',
  'active_backup_sessions',(SELECT count(*) FROM pg_stat_activity WHERE usename='p2_backup_ro')
);
"""

# Identical canonical ACL expansion/order to the approved prerequisite's digest.
ACL_SQL = """
WITH entries AS (
  SELECT 'database' AS kind,d.oid,d.datdba AS owner,a.* FROM pg_database d
  CROSS JOIN LATERAL aclexplode(coalesce(d.datacl,acldefault('d',d.datdba))) a
  UNION ALL
  SELECT 'schema',n.oid,n.nspowner,a.* FROM pg_namespace n
  CROSS JOIN LATERAL aclexplode(coalesce(n.nspacl,acldefault('n',n.nspowner))) a
  WHERE n.nspname !~ '^pg_' AND n.nspname<>'information_schema'
  UNION ALL
  SELECT 'relation',c.oid,c.relowner,a.* FROM pg_class c
  JOIN pg_namespace n ON n.oid=c.relnamespace
  CROSS JOIN LATERAL aclexplode(coalesce(c.relacl,acldefault(
    CASE WHEN c.relkind='S' THEN 's'::"char" ELSE 'r'::"char" END,c.relowner))) a
  WHERE n.nspname='public' AND c.relkind IN ('r','p','v','m','f','S')
)
SELECT to_jsonb(md5(coalesce(jsonb_agg(to_jsonb(e)
  ORDER BY kind,oid,owner,grantor,grantee,privilege_type,is_grantable)::text,'[]')))
FROM entries e WHERE grantee IS DISTINCT FROM
  (SELECT oid FROM pg_roles WHERE rolname='p2_backup_ro');
"""
SETTINGS_SQL = """
SELECT to_jsonb(md5(jsonb_agg(jsonb_build_array(name,setting,pending_restart)
  ORDER BY name)::text)) FROM pg_settings;
"""


class Blocked(RuntimeError):
    """Only fixed, non-secret diagnostic messages may be raised."""


def require(condition, message):
    if not condition:
        raise Blocked(message)


def query(statement):
    environment = {
        "PATH": "/usr/lib/postgresql/18/bin:/usr/bin:/bin", "LC_ALL": "C",
        "PGCONNECT_TIMEOUT": "5", "PGOPTIONS": "-c default_transaction_read_only=on",
        "PGPASSFILE": "/nonexistent/t24-no-password-file", "PGSSLMODE": "disable",
        # Match the original session profile so its full settings digest is comparable.
        "PGAPPNAME": "p2_backup_identity_prerequisite",
    }
    result = subprocess.run(
        ["/usr/lib/postgresql/18/bin/psql", "-X", "-w", "-qAt", "-v", "ON_ERROR_STOP=1",
         "-P", "pager=off", "-h", "/var/run/postgresql", "-p", "5432", "-U", "postgres", "-d", "p2"],
        input=HEADER + statement + "\nROLLBACK;\n", text=True, capture_output=True,
        timeout=25, check=False, env=environment,
    )
    # Never echo raw SQL, output, parser messages or authentication diagnostics.
    require(result.returncode == 0, "Metadata query/target check failed; raw diagnostics suppressed.")
    try:
        return json.loads(result.stdout)
    except ValueError as error:
        raise Blocked("Metadata response was not valid JSON; raw output suppressed.") from error


def read_regular(path, *, private=False):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid(),
            "A verification file is not a regular operator-owned file.")
    require(not (stat.S_IMODE(info.st_mode) & (0o077 if private else 0o007)),
            "A verification file has unexpected access permissions.")
    return path.read_bytes()


def read_snapshots():
    snapshots, absent = [], []
    for directory in CANDIDATES:
        try:
            info = directory.lstat()
        except FileNotFoundError:
            absent.append(directory)
            continue
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid()
                and stat.S_IMODE(info.st_mode) == 0o700,
                "A candidate snapshot is not an operator-owned mode-0700 directory.")
        state = json.loads(read_regular(directory / "state.json", private=True))
        require(isinstance(state, dict) and state.get("version") == 2,
                "A candidate has unsupported recovery state; operator review required.")
        oid = state.get("role_oid")
        require(oid is None or (type(oid) is int and 0 < oid < 2**32),
                "A candidate contains an invalid recorded role OID.")
        originals = tuple(read_regular(directory / name) for name in ("pg_hba.conf", "pg_ident.conf"))
        require([hashlib.sha256(data).hexdigest() for data in originals] == state.get("original_sha256"),
                "A candidate's original authentication-file hashes do not match its state.")
        for key in ("settings_fingerprint", "existing_acl_fingerprint"):
            require(isinstance(state.get(key), str) and re.fullmatch(r"[0-9a-f]{32}", state[key]),
                    "A candidate contains an invalid baseline digest.")
        snapshots.append((directory, state, originals))
    require(snapshots, "Neither reported nor discovered snapshot could be found.")
    return snapshots, absent


def choose_snapshot(snapshots, actual_oid):
    require(type(actual_oid) is int and 0 < actual_oid < 2**32,
            "The current backup identity is absent or has an invalid OID.")
    matching = [snapshot for snapshot in snapshots
                if snapshot[1].get("system_identifier") == SYSTEM_ID
                and snapshot[1].get("role_oid") == actual_oid]
    require(len(matching) == 1,
            "Snapshot resolution is missing or ambiguous for the current cluster/role OID.")
    directory, state, originals = matching[0]
    require(state.get("phase") == "verified" and state.get("consumed") is False
            and state.get("verified") is True and state.get("final_nologin") is True
            and state.get("source_records_read") is False
            and type(state.get("rejected_connections")) is int and state["rejected_connections"] > 0,
            "The matching snapshot does not record a completed, unconsumed prerequisite verification.")
    require(b"p2_backup_ro" not in originals[0] and b"p2_backup_local" not in originals[1],
            "The snapshot originals already contain backup-identity authentication entries.")
    return directory, state, originals


def check_metadata(metadata):
    checks = (
        (metadata.get("role_safe") is True, "Backup role is not NOLOGIN/restricted/unowned/unassigned."),
        (metadata.get("p2admin_safe") is True, "p2admin attributes/memberships differ from the inspected baseline."),
        (metadata.get("database_owner_ok") is True, "p2 ownership changed."),
        (metadata.get("counts") == [37, 19, 1, 57], "Source object inventory changed."),
        (metadata.get("objects_safe") is True, "Source ownership/RLS changed."),
        (metadata.get("other_source_objects_absent") is True, "Source schema/large-object/elevated-routine conditions changed."),
        (metadata.get("privileges_safe") is True, "Required source reads or permanent-write denials are not satisfied."),
        (metadata.get("direct_grants_safe") is True, "Unexpected direct privileges or grant options exist."),
        (metadata.get("rules") == EXPECTED_RULES, "Role-specific authentication rules are not the exact first three rules."),
        (metadata.get("mapping_ok") is True, "Exact postgres-to-backup peer mapping is not confirmed."),
        (metadata.get("authentication_files_ok") is True, "Authentication file parsing/load chronology is not confirmed."),
        (metadata.get("configuration_clean") is True, "Configuration changes/errors are pending."),
        (metadata.get("wildcard_listener") is True, "listen_addresses no longer equals '*'."),
        (metadata.get("active_backup_sessions") == 0, "Backup sessions remain active despite NOLOGIN."),
    )
    for condition, message in checks:
        require(condition, message)


def verify():
    snapshots, absent = read_snapshots()
    metadata = query(METADATA_SQL)
    require(isinstance(metadata, dict), "Unexpected metadata response shape.")
    directory, state, originals = choose_snapshot(snapshots, metadata.get("role_oid"))
    check_metadata(metadata)
    expected = (HBA_PREFIX + originals[0], IDENT_PREFIX + originals[1])
    for name, image in zip(("pg_hba.conf", "pg_ident.conf"), expected):
        require(read_regular(CONFIG / name) == image,
                "Current authentication bytes differ from the verified prefix plus snapshot originals.")
    require(query(ACL_SQL) == state["existing_acl_fingerprint"],
            "Existing database/source ownership or consumer/PUBLIC ACLs differ from the snapshot.")
    require(query(SETTINGS_SQL) == state["settings_fingerprint"],
            "Effective PostgreSQL settings differ from the original session-normalized baseline.")
    # Repeat the metadata read to reject a role/configuration change during verification.
    final = query(METADATA_SQL)
    require(isinstance(final, dict) and final.get("role_oid") == metadata["role_oid"],
            "Role generation changed during verification.")
    check_metadata(final)
    require(json.loads(read_regular(directory / "state.json", private=True)) == state,
            "Recovery state changed during verification.")
    for name, image in zip(("pg_hba.conf", "pg_ident.conf"), expected):
        require(read_regular(CONFIG / name) == image, "Authentication files changed during verification.")
    print("PASS: final backup-identity prerequisite verified using read-only checks.")
    print(f"Snapshot resolved: {directory}")
    print("Reported snapshot path: " + ("absent; discovered path reconciled by cluster/OID"
          if CANDIDATES[0] in absent else "present; selected by cluster/OID"))
    print(f"Target: PostgreSQL 18/main, p2, system_identifier={SYSTEM_ID}; listen_addresses='*'.")
    print(f"Role: {ROLE}, OID={metadata['role_oid']}, NOLOGIN; no elevated attributes/memberships/ownership.")
    print("Privileges: 37 base tables SELECT, 19 sequences SELECT; CONNECT/USAGE; no permanent write grants.")
    print("Preservation: original authentication bytes, existing ownership/ACLs and settings baseline match.")
    print("Authentication: exact peer map and first-three HBA restrictions; prior peer/TCP tests corroborated, not repeated.")
    print("PUBLIC privileges (including TEMP) preserved; no files or PostgreSQL state changed.")
    print("T24 remains BLOCKED; T25 remains unauthorized.")


def main():
    try:
        require(pwd.getpwuid(os.geteuid()).pw_name == "postgres",
                "Run manually as OS postgres through the existing authorized sudo path.")
        verify()
        return 0
    except Blocked as error:
        print(f"BLOCKED: {error}")
    except Exception as error:
        print(f"BLOCKED: verification could not complete ({type(error).__name__}); raw details suppressed.")
    print("Read-only verification stopped; no corrective action was attempted. T24 BLOCKED; T25 unauthorized.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
