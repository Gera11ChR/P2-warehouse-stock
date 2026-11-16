#!/usr/bin/env bash
# Manual PostgreSQL 18/main metadata-only security preflight.
# Run explicitly with bash as the authorized infrastructure operator.
# This script does not authorize T24, role/grant changes, dumps or restores.
set -euo pipefail

sudo -u postgres /usr/bin/env -i \
  PATH=/usr/lib/postgresql/18/bin:/usr/bin:/bin \
  PGPASSFILE=/dev/null \
  PGCONNECT_TIMEOUT=5 \
  PGAPPNAME=p2_backup_security_preflight \
  PGOPTIONS='-c default_transaction_read_only=on' \
  /usr/lib/postgresql/18/bin/psql \
  -X -w \
  -h /var/run/postgresql -p 5432 -U postgres -d p2 \
  -v ON_ERROR_STOP=1 -P pager=off <<'SQL'
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL statement_timeout = '15s';
SET LOCAL lock_timeout = '2s';

-- Stop with a nonzero exit status on an unexpected target.
SELECT current_database() = 'p2'
   AND current_user = 'postgres'
   AND current_setting('server_version_num')::integer / 10000 = 18
   AND current_setting('data_directory') = '/var/lib/postgresql/18/main'
   AS target_ok
\gset
\if :target_ok
\else
  \echo 'STOP: unexpected server/database identity.'
  -- Intentional read-only error: ON_ERROR_STOP exits psql with status 3.
  SELECT 1 / 0 AS target_identity_mismatch;
\endif

-- 1. Authenticated server identity.
SELECT current_database() AS database,
       session_user, current_user,
       current_setting('server_version') AS server_version,
       system_identifier,
       pg_postmaster_start_time() AS server_started,
       pg_conf_load_time() AS configuration_loaded
FROM pg_control_system();

-- 2. Effective settings: restricted to non-secret fields.
SELECT name, setting, source, sourcefile, sourceline, pending_restart
FROM pg_settings
WHERE name IN (
  'data_directory', 'config_file', 'hba_file', 'ident_file',
  'port', 'listen_addresses', 'unix_socket_directories',
  'ssl', 'ssl_min_protocol_version', 'password_encryption'
)
ORDER BY name;

-- 3. Authentication rules currently on disk.
-- Exclude unrestricted options and raw parser-error text.
SELECT rule_number, file_name, line_number, type,
       database, user_name, address, netmask, auth_method,
       ARRAY(
         SELECT option
         FROM unnest(h.options) AS option
         WHERE split_part(option, '=', 1)
               IN ('map', 'clientcert', 'clientname')
       ) AS nonsecret_options,
       cardinality(options) AS total_option_count,
       error IS NOT NULL AS parse_error
FROM pg_hba_file_rules AS h
ORDER BY rule_number NULLS LAST, file_name, line_number;

SELECT map_number, file_name, line_number,
       map_name, sys_name, pg_username,
       error IS NOT NULL AS parse_error
FROM pg_ident_file_mappings
ORDER BY map_number NULLS LAST, file_name, line_number;

-- Authentication-file metadata only, never file contents.
WITH files AS (
  SELECT current_setting('hba_file') AS path
  UNION SELECT current_setting('ident_file')
  UNION SELECT file_name FROM pg_hba_file_rules
  UNION SELECT file_name FROM pg_ident_file_mappings
)
SELECT path,
       (pg_stat_file(path, true)).modification AS file_modified,
       pg_conf_load_time() AS configuration_loaded
FROM files
ORDER BY path;

-- 4. Relevant role attributes; no password/hash columns.
SELECT rolname, rolcanlogin, rolsuper, rolcreatedb, rolcreaterole,
       rolinherit, rolreplication, rolbypassrls, rolconnlimit
FROM pg_roles
WHERE rolname IN (
  'postgres', 'p2admin', 'p2_backup_ro',
  'dms_p2_rt', 'dms_control_rt'
)
ORDER BY rolname;

-- Membership metadata, including inheritance and SET ROLE capability.
SELECT member.rolname AS member,
       granted.rolname AS granted_role,
       m.admin_option, m.inherit_option, m.set_option
FROM pg_auth_members AS m
JOIN pg_roles AS member ON member.oid = m.member
JOIN pg_roles AS granted ON granted.oid = m.roleid
ORDER BY member.rolname, granted.rolname;

-- 5. Database ownership and ACLs, including PUBLIC defaults.
SELECT datname, pg_get_userbyid(datdba) AS owner, datallowconn,
       coalesce(datacl, acldefault('d', datdba)) AS privileges
FROM pg_database
WHERE NOT datistemplate
ORDER BY datname;

-- 6. Source schema/object ownership and ACLs; no application rows.
SELECT nspname AS schema, pg_get_userbyid(nspowner) AS owner,
       coalesce(nspacl, acldefault('n', nspowner)) AS privileges
FROM pg_namespace
WHERE nspname !~ '^pg_' AND nspname <> 'information_schema'
ORDER BY nspname;

SELECT n.nspname AS schema, c.relname AS object, c.relkind,
       pg_get_userbyid(c.relowner) AS owner,
       c.relrowsecurity AS rls_enabled,
       c.relforcerowsecurity AS rls_forced,
       coalesce(
         c.relacl,
         acldefault(
           CASE WHEN c.relkind = 'S'
                THEN 's'::"char" ELSE 'r'::"char" END,
           c.relowner
         )
       ) AS privileges
FROM pg_class AS c
JOIN pg_namespace AS n ON n.oid = c.relnamespace
WHERE n.nspname !~ '^pg_' AND n.nspname <> 'information_schema'
  AND c.relkind IN ('r', 'p', 'v', 'm', 'f', 'S')
ORDER BY n.nspname, c.relkind, c.relname;

-- 7. Effective existing-role access to source objects.
-- An absent p2_backup_ro produces no rows for that proposed identity.
SELECT r.rolname, n.nspname AS schema, c.relname AS object,
       CASE WHEN c.relkind = 'S'
            THEN has_sequence_privilege(r.oid, c.oid, 'SELECT')
            ELSE has_table_privilege(r.oid, c.oid, 'SELECT')
       END AS can_read,
       CASE WHEN c.relkind = 'S'
            THEN has_sequence_privilege(r.oid, c.oid, 'USAGE,UPDATE')
            ELSE has_table_privilege(
              r.oid, c.oid, 'INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER'
            )
       END AS has_mutating_or_delegating_privilege
FROM pg_roles AS r
CROSS JOIN pg_class AS c
JOIN pg_namespace AS n ON n.oid = c.relnamespace
WHERE r.rolname IN ('p2admin', 'p2_backup_ro')
  AND n.nspname !~ '^pg_' AND n.nspname <> 'information_schema'
  AND c.relkind IN ('r', 'p', 'v', 'm', 'f', 'S')
ORDER BY r.rolname, n.nspname, c.relname;

-- 8. Potential elevated-function paths; no function bodies or execution.
SELECT p.oid::regprocedure AS routine,
       pg_get_userbyid(p.proowner) AS owner,
       coalesce(p.proacl, acldefault('f', p.proowner)) AS privileges
FROM pg_proc AS p
JOIN pg_namespace AS n ON n.oid = p.pronamespace
WHERE p.prosecdef
  AND n.nspname !~ '^pg_' AND n.nspname <> 'information_schema'
ORDER BY p.oid::regprocedure::text;

-- Large-object metadata count only; never read object contents.
SELECT count(*) AS large_object_count
FROM pg_largeobject_metadata;

-- Existing future-object grant policies.
SELECT pg_get_userbyid(d.defaclrole) AS creating_role,
       coalesce(n.nspname, '(global)') AS schema,
       d.defaclobjtype AS object_type,
       d.defaclacl AS privileges
FROM pg_default_acl AS d
LEFT JOIN pg_namespace AS n ON n.oid = d.defaclnamespace
ORDER BY creating_role, schema, object_type;

ROLLBACK;
SQL
