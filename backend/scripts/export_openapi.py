"""Export the selected backend's real OpenAPI, without HTTP, lifespan or DB I/O.

Usage: python -I -B export_openapi.py BACKEND_DIRECTORY OUTPUT_JSON
The historical backend must be extracted from its authentic Git revision.
Only settings sources and connection entry points are guarded; routes, DTOs,
responses and the application OpenAPI generator are never rewritten.
"""
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import socket
import sys

backend, output = map(Path, sys.argv[1:])
backend = backend.resolve()
sys.path.insert(0, str(backend))
for name in list(os.environ):
    if name.startswith("P2_") or name == "ALLOWED_ORIGINS":
        del os.environ[name]
os.environ.update(P2_ENV="development", ALLOWED_ORIGINS="http://127.0.0.1:5173",
                  P2_DATABASE_URL="postgresql+psycopg://offline@127.0.0.1:1/offline",
                  P2_CONTROL_DATABASE_URL="postgresql+psycopg://offline@127.0.0.1:1/offline")

def blocked(*args, **kwargs):
    raise RuntimeError("T25 export attempted a forbidden connection")

socket.socket.connect = blocked
socket.socket.connect_ex = blocked
socket.create_connection = blocked
import psycopg
psycopg.connect = blocked
psycopg.Connection.connect = blocked
psycopg.AsyncConnection.connect = blocked
from pydantic_settings import BaseSettings
original_init = BaseSettings.__init__

def no_dotenv(self, *args, **kwargs):
    kwargs["_env_file"] = None
    original_init(self, *args, **kwargs)

BaseSettings.__init__ = no_dotenv
from app import main
assert Path(main.__file__).resolve() == backend / "app/main.py"
data = (json.dumps(main.app.openapi(), ensure_ascii=False, sort_keys=True,
                   indent=2, allow_nan=False) + "\n").encode()
output.write_bytes(data)
print(output.name, hashlib.sha256(data).hexdigest(),
      {name: importlib.metadata.version(name) for name in
       ("fastapi", "pydantic", "pydantic-core", "starlette")})
