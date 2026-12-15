"""red-deploy T01 — servicio opcional del SPA en el mismo origen.

REQ-APP-001/002, REQ-SEC-004, REQ-OPS-001. La aplicación real se importa en
un subproceso en modo production, sin .env y con todas las conexiones de red
bloqueadas (mismo patrón que ``scripts/export_openapi.py``): ninguna prueba
de este módulo toca PostgreSQL.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from cryptography.fernet import Fernet

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO = BACKEND_DIR.parent
S06_SNAPSHOT = REPO / "hashrelation/s06/t01/openapi.snapshot.json"
LAN_ORIGIN = "https://192.0.2.10:8443"  # RFC 5737, documentación
INDEX_HTML = b"<!doctype html><html><body>DMS-TELECOM SPA</body></html>\n"
ASSET_JS = b"console.log('spa');\n"
OUTSIDE_SECRET = "contenido-fuera-del-build"

_PROBE = r"""
import json, socket, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])

def blocked(*args, **kwargs):
    raise RuntimeError("red-deploy probe attempted a network connection")

socket.socket.connect = blocked
socket.socket.connect_ex = blocked
socket.create_connection = blocked
import psycopg
psycopg.connect = blocked
psycopg.AsyncConnection.connect = blocked
from pydantic_settings import BaseSettings
_init = BaseSettings.__init__
def no_dotenv(self, *a, **k):
    k["_env_file"] = None
    _init(self, *a, **k)
BaseSettings.__init__ = no_dotenv

from starlette.testclient import TestClient
from app.main import app
from app.spa import SpaMount

client = TestClient(app, base_url="https://testserver")
paths = json.loads(sys.argv[2])
out = {"spa_mounts": sum(isinstance(r, SpaMount) for r in app.router.routes),
       "openapi": app.openapi(), "responses": {}}
for method, path in paths:
    r = client.request(method, path)
    out["responses"][f"{method} {path}"] = {
        "status": r.status_code,
        "content_type": r.headers.get("content-type", ""),
        "body": r.content.decode("utf-8", "replace"),
    }
print(json.dumps(out))
"""

_REQUESTS = [
    ("GET", "/"),
    ("HEAD", "/"),
    ("GET", "/assets/index-abc.js"),
    ("GET", "/api/v1/health"),
    ("POST", "/api/v1/health"),
    ("GET", "/api/v1/does-not-exist"),
    ("GET", "/api"),
    ("GET", "/api/"),
    ("GET", "/%2e%2e/secret.txt"),
    ("GET", "/..%2fsecret.txt"),
    ("GET", "/%2e%2e/dist-secret/x.txt"),
    ("GET", "/link.txt"),
    ("GET", "/docs"),
    ("GET", "/redoc"),
    ("GET", "/openapi.json"),
]


@pytest.fixture
def layout(tmp_path: Path) -> Path:
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_bytes(INDEX_HTML)
    (dist / "assets/index-abc.js").write_bytes(ASSET_JS)
    (tmp_path / "secret.txt").write_text(OUTSIDE_SECRET)
    (tmp_path / "dist-secret").mkdir()
    (tmp_path / "dist-secret/x.txt").write_text(OUTSIDE_SECRET)
    (dist / "link.txt").symlink_to(tmp_path / "secret.txt")
    return dist


def _probe(dist: Path | None) -> dict:
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("P2_", "PG")) and key != "ALLOWED_ORIGINS"
    }
    env.update(
        P2_ENV="production",
        P2_MFA_ENCRYPTION_KEY=Fernet.generate_key().decode(),
        ALLOWED_ORIGINS=LAN_ORIGIN,
        P2_DATABASE_URL="postgresql+psycopg://offline@127.0.0.1:1/offline",
        P2_CONTROL_DATABASE_URL="postgresql+psycopg://offline@127.0.0.1:1/offline",
    )
    if dist is not None:
        env["P2_FRONTEND_DIST"] = str(dist)
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-c", _PROBE, str(BACKEND_DIR),
         json.dumps(_REQUESTS)],
        env=env, capture_output=True, text=True, timeout=120,
    )
    assert result.returncode == 0, result.stderr[-4000:]
    return json.loads(result.stdout.strip().splitlines()[-1])


@pytest.fixture
def enabled(layout: Path) -> dict:
    return _probe(layout)


def _resp(data: dict, key: str) -> dict:
    return data["responses"][key]


def test_APP_001_1_raiz_sirve_index_html(enabled: dict) -> None:
    root = _resp(enabled, "GET /")
    assert root["status"] == 200
    assert root["content_type"].startswith("text/html")
    assert root["body"].encode() == INDEX_HTML
    assert _resp(enabled, "HEAD /")["status"] == 200
    assert enabled["spa_mounts"] == 1


def test_APP_001_2_asset_con_hash(enabled: dict) -> None:
    asset = _resp(enabled, "GET /assets/index-abc.js")
    assert asset["status"] == 200
    assert "javascript" in asset["content_type"]
    assert asset["body"].encode() == ASSET_JS


@pytest.mark.parametrize("path", ["/api/v1/does-not-exist", "/api", "/api/"])
def test_APP_001_3_ruta_api_desconocida_nunca_es_el_spa(
    enabled: dict, path: str
) -> None:
    resp = _resp(enabled, f"GET {path}")
    assert resp["status"] == 404
    assert resp["content_type"].startswith("application/json")
    assert json.loads(resp["body"]) == {"detail": "Not Found"}


def test_APP_001_3_api_conserva_200_y_405(enabled: dict) -> None:
    assert _resp(enabled, "GET /api/v1/health")["status"] == 200
    wrong_method = _resp(enabled, "POST /api/v1/health")
    assert wrong_method["status"] == 405
    assert "SPA" not in wrong_method["body"]


@pytest.mark.parametrize(
    "path",
    [
        "/%2e%2e/secret.txt",
        "/..%2fsecret.txt",
        "/%2e%2e/dist-secret/x.txt",
        "/link.txt",
    ],
)
def test_APP_001_4_sin_salida_del_build(enabled: dict, path: str) -> None:
    resp = _resp(enabled, f"GET {path}")
    assert resp["status"] == 404
    assert OUTSIDE_SECRET not in resp["body"]


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_SEC_004_1_sin_documentacion_ni_spa(enabled: dict, path: str) -> None:
    resp = _resp(enabled, f"GET {path}")
    assert resp["status"] == 404
    assert "DMS-TELECOM SPA" not in resp["body"]
    assert '"openapi"' not in resp["body"]
    assert "swagger" not in resp["body"].lower()


def test_OPS_001_1_contrato_identico_con_spa_habilitado(enabled: dict) -> None:
    snapshot = json.loads(S06_SNAPSHOT.read_bytes())
    assert enabled["openapi"] == snapshot
    assert "/" not in enabled["openapi"]["paths"]


def test_APP_002_1_sin_variable_no_hay_montaje() -> None:
    data = _probe(None)
    assert data["spa_mounts"] == 0
    root = _resp(data, "GET /")
    assert root["status"] == 404
    assert json.loads(root["body"]) == {"detail": "Not Found"}
    assert data["openapi"] == json.loads(S06_SNAPSHOT.read_bytes())
