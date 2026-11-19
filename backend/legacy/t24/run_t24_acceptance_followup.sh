#!/usr/bin/env bash
# Owner-run only after separate approval of test accounts and copied-OA activation.
# No endpoint overrides; no sudo, Phase C execution, restore or original restart.
set -euo pipefail

exec /home/gerar/P2/backend/.venv/bin/python -B -c '
import hashlib
from pathlib import Path
import sys
from types import ModuleType

repo = Path("/home/gerar/P2")
pins = {
    "t24_phase_c_rehearsal.py": "347d5bffbf274265dae5a0d42f4093e85842491ebc1d9052f602bf38f337af02",
    "t24_acceptance_followup.py": "8cbc0a9b503542593ecbb8ff27a68ac4c66deb256e37ba0e6d4e4bbcc08a6cbe",
}
sources = {name: (repo / name).read_bytes() for name in pins}
for name, expected in pins.items():
    if hashlib.sha256(sources[name]).hexdigest() != expected:
        raise SystemExit("STOP: T24 follow-up component checksum mismatch")
module = ModuleType("t24_phase_c_rehearsal")
module.__file__ = str(repo / "t24_phase_c_rehearsal.py")
sys.modules[module.__name__] = module
exec(compile(sources["t24_phase_c_rehearsal.py"], module.__file__, "exec"), module.__dict__)
path = repo / "t24_acceptance_followup.py"
sys.argv = [str(path), *sys.argv[1:]]
exec(compile(sources[path.name], str(path), "exec"), {"__name__": "__main__", "__file__": str(path)})
' "$@"
