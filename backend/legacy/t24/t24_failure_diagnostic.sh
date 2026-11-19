#!/usr/bin/env bash
/usr/bin/env -i \
  PATH=/usr/bin:/bin \
  /usr/bin/python3 -B - <<'PY'
import json
import os
import stat

root = "/var/lib/postgresql/t24-actor-discovery"
directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
try:
    info = os.fstat(directory)
    if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise SystemExit("STOP: unexpected workspace ownership or permissions.")
    fd = os.open("execution_evidence.json",
                 os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                 dir_fd=directory)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode)
                or info.st_uid != os.geteuid()
                or stat.S_IMODE(info.st_mode) != 0o600
                or info.st_size > 1048576):
            raise SystemExit("STOP: unexpected evidence file metadata.")
        evidence = json.load(stream)
finally:
    os.close(directory)

if not isinstance(evidence, dict):
    raise SystemExit("STOP: unexpected evidence structure.")

failure = evidence.get("failure")
cleanup = evidence.get("cleanup_errors", [])
if (not isinstance(failure, str) or len(failure) > 1024
        or not isinstance(cleanup, list)
        or not all(isinstance(item, str) and len(item) <= 1024 for item in cleanup)):
    raise SystemExit("STOP: unexpected failure/cleanup field structure.")

final = evidence.get("source_final")
print(json.dumps({
    "status": evidence.get("status"),
    "recorded_failure": failure,
    "completed_stage_markers": [
        key for key in (
            "backup_session", "snapshot_id", "source_after_backup",
            "archive_sha256", "isolated_cluster", "source_after_restore",
            "integrity", "inventory"
        ) if key in evidence
    ],
    "recorded_cleanup_errors": cleanup,
    "final_nologin_recorded": (
        final.get("role_nologin") if isinstance(final, dict) else None
    ),
    "isolated_cluster_stopped_recorded": evidence.get("isolated_cluster_stopped")
}, ensure_ascii=True, indent=2))
PY
