#!/usr/bin/env bash
# Owner-run launcher: hash-checks the read-back procedure, then runs that exact
# private copy as OS postgres from stdin. Do not run without owner authorization.
set -euo pipefail
script="/home/gerar/P2/t24_v2_check_readback.py"
copy="$(mktemp)"
trap 'rm -f -- "$copy"' EXIT
cp -- "$script" "$copy"

/usr/bin/python3 -B - "$copy" <<'PY'
import hashlib
from pathlib import Path
import sys

expected = "80368a7954cfea8bf251dc755908f92de1869664d1311ec62eacae0f9f907520"
actual = hashlib.sha256(Path(sys.argv[1]).read_bytes()).hexdigest()
if actual != expected:
    raise SystemExit("STOP: prepared read-back procedure hash mismatch.")
print("PASS: prepared read-back procedure hash matches.")
PY

sudo -u postgres /usr/bin/env -i \
  PATH=/usr/lib/postgresql/18/bin:/usr/bin:/bin \
  /usr/bin/python3 -B - < "$copy"
