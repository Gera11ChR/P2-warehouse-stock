#!/usr/bin/env bash
set -euo pipefail
script="/home/gerar/P2/t24_v2_integrity_diagnostic.py"

/usr/bin/python3 -B - "$script" <<'PY'
import hashlib
from pathlib import Path
import sys

expected = "4eee441c86232e02c5bca47a6e120a4a946091ee33e54d8ab02f7b7fd6f9591b"
actual = hashlib.sha256(Path(sys.argv[1]).read_bytes()).hexdigest()
if actual != expected:
    raise SystemExit("STOP: prepared integrity-diagnostic hash mismatch.")
print("PASS: prepared integrity-diagnostic hash matches.")
PY

sudo -u postgres /usr/bin/env -i \
  PATH=/usr/bin:/bin \
  /usr/bin/python3 -B - < "$script"
