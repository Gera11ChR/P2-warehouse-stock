#!/usr/bin/env bash
# Owner-run launcher: hash-checks the actor-inventory procedure, then runs that exact
# private copy as OS postgres from stdin. Do not run without owner authorization.
set -euo pipefail
script="/home/gerar/P2/t24_v2_actor_inventory.py"
copy="$(mktemp)"
trap 'rm -f -- "$copy"' EXIT
cp -- "$script" "$copy"

/usr/bin/python3 -B - "$copy" <<'PY'
import hashlib
from pathlib import Path
import sys

expected = "d97715a51437bb8a1b73b50f457b8d3097509aa933fafb79b89b72176059a486"
actual = hashlib.sha256(Path(sys.argv[1]).read_bytes()).hexdigest()
if actual != expected:
    raise SystemExit("STOP: prepared actor-inventory procedure hash mismatch.")
print("PASS: prepared actor-inventory procedure hash matches.")
PY

sudo -u postgres /usr/bin/env -i \
  PATH=/usr/lib/postgresql/18/bin:/usr/bin:/bin \
  /usr/bin/python3 -B - < "$copy"
