(
  set -euo pipefail
  script="/home/gerar/P2/backend/scripts/t24_backup_identity_prerequisite.py"

  /usr/bin/python3 -B -c '
import hashlib, pathlib, sys
expected = "1f640c88bd11646e8aabab3b2461008d3486a003d871b68536ba123bba46ed66"
actual = hashlib.sha256(pathlib.Path(sys.argv[1]).read_bytes()).hexdigest()
sys.exit(0 if actual == expected else "STOP: audited script hash mismatch.")
' "$script"

  gate="$(sudo -u postgres /usr/bin/env -i \
    PATH=/usr/lib/postgresql/18/bin:/usr/bin:/bin \
    PGPASSFILE=/nonexistent/t24-no-password-file \
    PGCONNECT_TIMEOUT=5 \
    PGOPTIONS='-c default_transaction_read_only=on' \
    /usr/lib/postgresql/18/bin/psql \
    -X -w -qAt -v ON_ERROR_STOP=1 \
    -h /var/run/postgresql -p 5432 -U postgres -d p2 <<'SQL'
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL statement_timeout = '10s';

SELECT current_database() = 'p2'
   AND session_user = 'postgres'
   AND current_user = 'postgres'
   AND current_setting('server_version_num')::integer / 10000 = 18
   AND current_setting('data_directory') = '/var/lib/postgresql/18/main'
   AND system_identifier::text = '7675862123398147199'
   AND current_setting('listen_addresses') = '*'
   AND NOT pg_is_in_recovery()
   AND NOT EXISTS (
       SELECT FROM pg_stat_activity
       WHERE backend_type = 'client backend'
         AND pid <> pg_backend_pid()
   )
   AND NOT EXISTS (
       SELECT FROM pg_settings WHERE pending_restart
   )
   AND NOT EXISTS (
       SELECT FROM pg_roles WHERE rolname = 'p2_backup_ro'
   )
FROM pg_control_system();

ROLLBACK;
SQL
)"

  if [[ "$gate" != "t" ]]; then
    printf '%s\n' 'STOP: immediate preconditions were not satisfied.' >&2
    exit 1
  fi

  sudo -u postgres /usr/bin/env -i \
    PATH=/usr/lib/postgresql/18/bin:/usr/bin:/bin \
    /usr/bin/python3 - apply < "$script"
)
