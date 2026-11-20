#!/usr/bin/env bash
# Owner-run Phase B only. Run from an interactive Ubuntu WSL2 terminal.
# This is the approved two-file, hash-checked staging procedure. The pinned
# verifier owns all database identity, read-only, evidence and shutdown guards.
set -euo pipefail

/usr/bin/python3 -B - <<'SEND' |
import hashlib
import json
from pathlib import Path

expected = {
    "t24_check_verifier.py":
        "fc09d6d6deb64ea1cf053e5715b4d0ed1d5a482e52d54ea28c2a43a4cf9682f5",
    "t24_v2_check_readback.py":
        "80368a7954cfea8bf251dc755908f92de1869664d1311ec62eacae0f9f907520",
}
payload = {}
for name, digest in expected.items():
    data = (Path("/home/gerar/P2") / name).read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise SystemExit("STOP: prepared code checksum mismatch")
    payload[name] = data.decode("utf-8")
print(json.dumps(payload))
SEND
sudo -u postgres /usr/bin/env -i \
  PATH=/usr/lib/postgresql/18/bin:/usr/bin:/bin \
  LC_ALL=C.UTF-8 \
  /usr/bin/python3 -B -c '
import hashlib
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile

expected = {
    "t24_check_verifier.py":
        "fc09d6d6deb64ea1cf053e5715b4d0ed1d5a482e52d54ea28c2a43a4cf9682f5",
    "t24_v2_check_readback.py":
        "80368a7954cfea8bf251dc755908f92de1869664d1311ec62eacae0f9f907520",
}
payload = json.load(sys.stdin)
if set(payload) != set(expected):
    raise SystemExit("STOP: unexpected code bundle")
os.umask(0o077)
with tempfile.TemporaryDirectory(prefix="t24-check-code-") as directory:
    stage = Path(directory)
    for name, digest in expected.items():
        data = payload[name].encode("utf-8")
        if hashlib.sha256(data).hexdigest() != digest:
            raise SystemExit("STOP: received code checksum mismatch")
        (stage / name).write_bytes(data)
    module = runpy.run_path(str(stage / "t24_check_verifier.py"))
    code = module["main"]()
    if code == 0:
        evidence = json.loads(
            (module["ROOT"] / "execution_evidence.json").read_text()
        )
        print("Verified v2 system_identifier:",
              evidence["isolated_cluster"]["system_identifier"])
    raise SystemExit(code)
'
