#!/usr/bin/env bash
# Owner-run only, after explicit Phase C execution approval. No default policy.
set -euo pipefail

exec /home/gerar/P2/backend/.venv/bin/python -B -c '
import hashlib
from pathlib import Path
import sys

path = Path("/home/gerar/P2/t24_phase_c_rehearsal.py")
expected = "347d5bffbf274265dae5a0d42f4093e85842491ebc1d9052f602bf38f337af02"
data = path.read_bytes()
if hashlib.sha256(data).hexdigest() != expected:
    raise SystemExit("STOP: Phase C orchestrator checksum mismatch")
sys.argv = [str(path), *sys.argv[1:]]
namespace = {"__name__": "__main__", "__file__": str(path), "__phase_c_source__": data}
exec(compile(data, str(path), "exec"), namespace)
' "$@"
