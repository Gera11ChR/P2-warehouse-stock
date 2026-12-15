"""red-deploy T02 — local CA/certificate tool and fail-closed LAN launcher.

REQ-TLS-001/002, REQ-CFG-001/002, REQ-NET-001/002, REQ-SEC-003. Every
artifact lives in pytest's tmp_path; the live test uses only the private
disposable cluster of the suite and a loopback ephemeral port.
"""

from __future__ import annotations

import importlib.util
import json
import os
import signal
import socket
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType

import psycopg
import pytest
from cryptography import x509
from cryptography.fernet import Fernet
from cryptography.x509.oid import ExtendedKeyUsageOID

from tests.helpers.suite_database import suite_environment

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO = BACKEND_DIR.parent
VENV_PYTHON = BACKEND_DIR / ".venv/bin/python"
SECRET_PASSWORD = "s3cr3t-lan-password-never-printed"


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        f"red_deploy_{name}", BACKEND_DIR / "scripts" / f"{name}.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


lan_cert = _load("lan_cert")
start_lan = _load("start_lan")
_REAL_CHECK_DOTENV = start_lan.check_dotenv


@pytest.fixture(autouse=True)
def _sin_dotenv_real(monkeypatch: pytest.MonkeyPatch) -> None:
    """The real ``<backend>/.env`` varies per worktree (main has one): the
    launcher tests must not depend on it. F1 tests use ``_REAL_CHECK_DOTENV``
    with their own tmp ``.env``."""
    monkeypatch.setattr(start_lan, "check_dotenv", lambda config, backend: None)


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


@pytest.fixture
def pki(tmp_path: Path) -> dict[str, str]:
    return lan_cert.generate(tmp_path / "pki", ["127.0.0.1"])


@pytest.fixture
def dist(tmp_path: Path) -> Path:
    path = tmp_path / "dist"
    path.mkdir()
    (path / "index.html").write_text("<!doctype html><p>LAN SPA</p>")
    return path


@pytest.fixture
def base_config(pki: dict[str, str], dist: Path) -> dict[str, str]:
    port = _free_port()
    return {
        "P2_ENV": "production",
        "P2_MFA_ENCRYPTION_KEY": Fernet.generate_key().decode(),
        "ALLOWED_ORIGINS": f"https://127.0.0.1:{port}",
        "P2_DATABASE_URL": "postgresql+psycopg://p2app@127.0.0.1:5432/p2",
        "P2_CONTROL_DATABASE_URL": "postgresql+psycopg://p2ctl@localhost/dms_control",
        "P2_FRONTEND_DIST": str(dist),
        "LAN_BIND_HOST": "127.0.0.1",
        "LAN_PORT": str(port),
        "LAN_CERT": pki["server_cert"],
        "LAN_KEY": pki["server_key"],
    }


def _write_config(path: Path, config: dict[str, str], mode: int = 0o600) -> Path:
    path.write_text(json.dumps(config))
    os.chmod(path, mode)
    return path


def _refusal(config_path: Path) -> str:
    with pytest.raises(start_lan.LaunchError) as exc:
        start_lan.prepare(config_path, BACKEND_DIR, VENV_PYTHON)
    return exc.value.code


# ── REQ-TLS-001 ────────────────────────────────────────────────────────────

def test_TLS_001_1_san_validez_y_permisos(tmp_path: Path) -> None:
    out = tmp_path / "pki"
    result = lan_cert.generate(out, ["192.0.2.10", "dms.lan", "192.0.2.10"])
    server = x509.load_pem_x509_certificate(Path(result["server_cert"]).read_bytes())
    ca = x509.load_pem_x509_certificate((out / "ca.pem").read_bytes())

    san = server.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    assert [str(ip) for ip in san.get_values_for_type(x509.IPAddress)] == ["192.0.2.10"]
    assert san.get_values_for_type(x509.DNSName) == ["dms.lan"]
    lifetime = server.not_valid_after_utc - server.not_valid_before_utc
    assert lifetime <= timedelta(days=825, minutes=5)
    eku = server.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
    assert list(eku) == [ExtendedKeyUsageOID.SERVER_AUTH]
    assert server.extensions.get_extension_for_class(x509.BasicConstraints).value.ca is False
    server.verify_directly_issued_by(ca)
    for name in ("ca.key", "server.key"):
        assert (out / name).stat().st_mode & 0o777 == 0o600
    assert out.stat().st_mode & 0o777 == 0o700
    assert ":" in result["ca_sha256"]


def test_TLS_001_1_reutiliza_ca_y_solo_force_ca_la_reemplaza(tmp_path: Path) -> None:
    out = tmp_path / "pki"
    first = lan_cert.generate(out, ["192.0.2.10"])
    second = lan_cert.generate(out, ["192.0.2.11"])
    assert second["ca_sha256"] == first["ca_sha256"]
    third = lan_cert.generate(out, ["192.0.2.11"], force_ca=True)
    assert third["ca_sha256"] != first["ca_sha256"]


@pytest.mark.parametrize("host", ["*.lan", "", "bad_host", "-x.lan"])
def test_TLS_001_hosts_invalidos(tmp_path: Path, host: str) -> None:
    with pytest.raises(lan_cert.CertError):
        lan_cert.generate(tmp_path / "pki", [host])
    assert not (tmp_path / "pki").exists()


def test_TLS_001_dias_fuera_de_rango(tmp_path: Path) -> None:
    with pytest.raises(lan_cert.CertError):
        lan_cert.generate(tmp_path / "pki", ["192.0.2.10"], days=826)


def test_TLS_001_2_rechaza_salida_dentro_del_repositorio(
    capsys: pytest.CaptureFixture[str],
) -> None:
    target = BACKEND_DIR / f"lan-cert-should-not-exist-{uuid.uuid4().hex}"
    assert lan_cert.main(["--out", str(target), "--host", "192.0.2.10"]) == 2
    assert not target.exists()
    assert "LAN_CERT_REFUSED" in capsys.readouterr().err


def test_TLS_001_2_rechaza_directorio_symlink_o_escribible(tmp_path: Path) -> None:
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real, target_is_directory=True)
    with pytest.raises(lan_cert.CertError):
        lan_cert.generate(link, ["192.0.2.10"])
    os.chmod(real, 0o777)
    with pytest.raises(lan_cert.CertError):
        lan_cert.generate(real, ["192.0.2.10"])
    assert list(real.iterdir()) == []


# ── REQ-TLS-002 ────────────────────────────────────────────────────────────

def test_TLS_002_1_san_no_cubre_origen(tmp_path: Path, base_config: dict[str, str]) -> None:
    base_config["ALLOWED_ORIGINS"] = "https://192.0.2.80:8443"
    assert _refusal(_write_config(tmp_path / "lan.json", base_config)) == "tls_san_mismatch"


def test_TLS_002_certificado_expirado(tmp_path: Path, base_config: dict[str, str]) -> None:
    past = datetime.now(UTC) - timedelta(days=30)
    old = lan_cert.generate(tmp_path / "old", ["127.0.0.1"], days=1, now=past)
    base_config.update(LAN_CERT=old["server_cert"], LAN_KEY=old["server_key"])
    assert _refusal(_write_config(tmp_path / "lan.json", base_config)) == "tls_cert_not_valid_now"


def test_TLS_002_llave_con_permisos_abiertos(
    tmp_path: Path, base_config: dict[str, str]
) -> None:
    os.chmod(base_config["LAN_KEY"], 0o644)
    assert _refusal(_write_config(tmp_path / "lan.json", base_config)) == "tls_key_permissions"


def test_TLS_002_llave_de_otro_certificado(
    tmp_path: Path, base_config: dict[str, str]
) -> None:
    other = lan_cert.generate(tmp_path / "other", ["127.0.0.1"])
    base_config["LAN_KEY"] = other["server_key"]
    assert _refusal(_write_config(tmp_path / "lan.json", base_config)) == "tls_key_mismatch"


def test_TLS_002_certificado_ausente(tmp_path: Path, base_config: dict[str, str]) -> None:
    base_config["LAN_CERT"] = str(tmp_path / "missing.pem")
    assert _refusal(_write_config(tmp_path / "lan.json", base_config)) == "tls_cert_unreadable"


# ── REQ-CFG-001 ────────────────────────────────────────────────────────────

def test_CFG_001_configuracion_valida_pasa(tmp_path: Path, base_config: dict[str, str]) -> None:
    command, env = start_lan.prepare(
        _write_config(tmp_path / "lan.json", base_config), BACKEND_DIR, VENV_PYTHON
    )
    assert command[:5] == [str(VENV_PYTHON), "-B", "-m", "uvicorn", "app.main:app"]
    for flag in ("--no-proxy-headers", "--no-server-header", "--ssl-certfile", "--ssl-keyfile"):
        assert flag in command
    assert "--proxy-headers" not in command
    assert command[command.index("--host") + 1] == "127.0.0.1"


@pytest.mark.parametrize("mode", [0o644, 0o640, 0o604])
def test_CFG_001_1_configuracion_legible_por_otros(
    tmp_path: Path, base_config: dict[str, str], mode: int
) -> None:
    assert _refusal(_write_config(tmp_path / "lan.json", base_config, mode)) == "config_permissions"


def test_CFG_001_1_configuracion_symlink(tmp_path: Path, base_config: dict[str, str]) -> None:
    real = _write_config(tmp_path / "real.json", base_config)
    link = tmp_path / "lan.json"
    link.symlink_to(real)
    assert _refusal(link) == "config_symlink"


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"P2_ENV": "development"}, "env_not_production"),
        ({"P2_MFA_ENCRYPTION_KEY": ""}, "mfa_key_missing"),
        ({"P2_MFA_ENCRYPTION_KEY": "not-a-fernet-key"}, "mfa_key_invalid"),
        ({"ALLOWED_ORIGINS": "http://127.0.0.1:8443"}, "origin_not_https"),
        ({"ALLOWED_ORIGINS": "https://*.lan"}, "origin_not_https"),
        ({"ALLOWED_ORIGINS": "https://127.0.0.1:8443/app"}, "origin_invalid"),
        ({"EXTRA_SETTING": "x"}, "config_unknown_key"),
        ({"LAN_PORT": ""}, "config_missing_lan_port"),
        ({"LAN_PORT": "443"}, "bind_port_invalid"),
        ({"LAN_BIND_HOST": "my-host.lan"}, "bind_host_not_ip"),
        ({"P2_FRONTEND_DIST": "/nonexistent/dist"}, "frontend_dist_invalid"),
    ],
)
def test_CFG_001_checks_individuales(
    tmp_path: Path, base_config: dict[str, str], change: dict[str, str], code: str
) -> None:
    base_config.update(change)
    assert _refusal(_write_config(tmp_path / "lan.json", base_config)) == code


def test_CFG_001_python_de_otro_venv(tmp_path: Path, base_config: dict[str, str]) -> None:
    path = _write_config(tmp_path / "lan.json", base_config)
    with pytest.raises(start_lan.LaunchError) as exc:
        start_lan.prepare(path, BACKEND_DIR, Path("/home/gerar/P2/backend/.venv/bin/python"))
    assert exc.value.code == "python_not_backend_venv"


def test_CFG_001_2_puerto_ocupado_no_se_toca(
    tmp_path: Path, base_config: dict[str, str]
) -> None:
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        port = busy.getsockname()[1]
        base_config.update(LAN_PORT=str(port), ALLOWED_ORIGINS=f"https://127.0.0.1:{port}")
        config_path = _write_config(tmp_path / "lan.json", base_config)
        assert start_lan.main(["--config", str(config_path)]) == 2
        with socket.create_connection(("127.0.0.1", port), timeout=2):
            pass  # the existing listener is untouched
    assert not config_path.with_suffix(".pid").exists()


def test_CFG_001_3_entorno_limpio(base_config: dict[str, str]) -> None:
    parent = {
        "PATH": "/usr/bin",
        "HOME": "/home/x",
        "P2_DATABASE_URL": "postgresql://leak@10.0.0.9/p2",
        "P2_TENANT_SECRETS_FILE": "/inherited/secrets.json",
        "PGPASSWORD": "inherited",
        "PGHOST": "10.0.0.9",
        "ALLOWED_ORIGINS": "http://inherited",
    }
    env = start_lan.build_env(base_config, parent)
    assert env["PATH"] == "/usr/bin" and env["HOME"] == "/home/x"
    assert not any(key.startswith("PG") for key in env)
    assert "P2_TENANT_SECRETS_FILE" not in env
    assert not any(key.startswith("LAN_") for key in env)
    for key in ("P2_ENV", "ALLOWED_ORIGINS", "P2_DATABASE_URL", "P2_FRONTEND_DIST"):
        assert env[key] == base_config[key]


# ── REQ-NET-002 ────────────────────────────────────────────────────────────

@pytest.mark.parametrize(
    "url",
    [
        f"postgresql+psycopg://p2app:{SECRET_PASSWORD}@192.0.2.75:5432/p2",
        f"postgresql+psycopg://p2app:{SECRET_PASSWORD}@db.lan/p2",
        f"postgresql+psycopg://p2app:{SECRET_PASSWORD}@/p2?host=10.0.0.5",
        f"postgresql+psycopg://p2app:{SECRET_PASSWORD}@/p2?host=/run/pg,10.0.0.5",
        f"postgresql+psycopg://p2app:{SECRET_PASSWORD}@localhost/p2?hostaddr=10.0.0.5",
    ],
)
def test_NET_002_1_base_de_datos_fuera_de_loopback(
    tmp_path: Path, base_config: dict[str, str], url: str
) -> None:
    base_config["P2_DATABASE_URL"] = url
    assert _refusal(_write_config(tmp_path / "lan.json", base_config)) == "database_not_loopback"


@pytest.mark.parametrize(
    "url",
    [
        "postgresql+psycopg://p2app@127.0.0.1:5432/p2",
        "postgresql+psycopg://p2app@[::1]:5432/p2",
        "postgresql+psycopg://p2app@localhost/p2",
        "postgresql+psycopg://p2app@/p2?host=/var/run/postgresql",
        "postgresql+psycopg://p2app@/p2",
    ],
)
def test_NET_002_base_de_datos_local_aceptada(
    tmp_path: Path, base_config: dict[str, str], url: str
) -> None:
    base_config["P2_DATABASE_URL"] = url
    start_lan.prepare(_write_config(tmp_path / "lan.json", base_config), BACKEND_DIR, VENV_PYTHON)


def test_CFG_001_rechazo_no_imprime_secretos(
    tmp_path: Path, base_config: dict[str, str]
) -> None:
    base_config["P2_DATABASE_URL"] = (
        f"postgresql+psycopg://p2app:{SECRET_PASSWORD}@192.0.2.75:5432/p2"
    )
    config_path = _write_config(tmp_path / "lan.json", base_config)
    result = subprocess.run(
        [str(VENV_PYTHON), "-I", "-B", str(BACKEND_DIR / "scripts/start_lan.py"),
         "--config", str(config_path)],
        capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 2
    assert result.stderr.strip() == "LAN_LAUNCH_REFUSED: database_not_loopback"
    output = result.stdout + result.stderr
    for value in base_config.values():
        assert value not in output
    assert not config_path.with_suffix(".pid").exists()


def test_CFG_001_check_no_inicia_proceso(tmp_path: Path, base_config: dict[str, str]) -> None:
    config_path = _write_config(tmp_path / "lan.json", base_config)
    assert start_lan.main(["--config", str(config_path), "--check"]) == 0
    assert not config_path.with_suffix(".pid").exists()
    assert not config_path.with_suffix(".log").exists()


# ── REQ-CFG-002 ────────────────────────────────────────────────────────────

def test_CFG_002_plantilla_solo_marcadores() -> None:
    template = REPO / "deploy/lan/lan.example.json"
    data = json.loads(template.read_text())
    assert set(data) == {*start_lan.REQUIRED_APP_KEYS, *start_lan.LAN_KEYS,
                         "P2_MFA_ENCRYPTION_KEY", "P2_TENANT_SECRETS_FILE"}
    assert data["P2_ENV"] == "production"
    assert data["P2_MFA_ENCRYPTION_KEY"].startswith("<")
    assert data["ALLOWED_ORIGINS"].startswith("https://<")
    raw = template.read_text()
    assert "BEGIN" not in raw and "192.168." not in raw
    for key in ("P2_DATABASE_URL", "P2_CONTROL_DATABASE_URL"):
        userinfo = data[key].split("//", 1)[1].split("@", 1)[0]
        assert ":" not in userinfo  # no password in the template
    ignore = (REPO / "deploy/lan/.gitignore").read_text().split()
    for pattern in ("*.pem", "*.key", "*.json", "!lan.example.json", "*.pid", "*.log"):
        assert pattern in ignore


# ── REQ-NET-001 / REQ-SEC-003 (live, loopback, disposable cluster) ─────────

def _wait_listening(port: int, timeout: float = 45.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with socket.socket() as probe:
            if probe.connect_ex(("127.0.0.1", port)) == 0:
                return
        time.sleep(0.25)
    raise AssertionError("LAN backend did not start listening")


def test_NET_001_1_y_SEC_003_1_servidor_tls_real(
    tmp_path: Path, base_config: dict[str, str], pki: dict[str, str]
) -> None:
    suite = suite_environment()
    port = int(base_config["LAN_PORT"])
    origin = f"https://127.0.0.1:{port}"
    base_config.update(
        P2_DATABASE_URL=suite["legacy_url"],
        P2_CONTROL_DATABASE_URL=suite["control_url"],
    )
    config_path = _write_config(tmp_path / "lan.json", base_config)
    assert start_lan.main(["--config", str(config_path)]) == 0
    pid = int(config_path.with_suffix(".pid").read_text())
    try:
        _wait_listening(port)
        context = ssl.create_default_context(cafile=str(Path(pki["server_cert"]).parent / "ca.pem"))

        with urllib.request.urlopen(f"{origin}/", context=context, timeout=10) as resp:
            assert resp.status == 200
            assert b"LAN SPA" in resp.read()
            assert resp.headers.get("Server") is None

        # NET-001.1: plain HTTP on the TLS port never gets an application answer.
        with socket.create_connection(("127.0.0.1", port), timeout=5) as raw:
            raw.sendall(b"GET / HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
            raw.settimeout(5)
            try:
                answer = raw.recv(4096)
            except (ConnectionResetError, TimeoutError, socket.timeout):
                answer = b""
        assert b"LAN SPA" not in answer and not answer.startswith(b"HTTP/1.1 200")

        # SEC-003.1: a spoofed forwarded header never changes the throttle source.
        login = f"red-deploy-xff-{uuid.uuid4().hex[:12]}"
        request = urllib.request.Request(
            f"{origin}/api/v1/auth/login",
            data=json.dumps({"login": login, "password": "wrong-password"}).encode(),
            headers={
                "Content-Type": "application/json",
                "Origin": origin,
                "X-Forwarded-For": "10.9.9.9",
                "Forwarded": "for=10.9.9.9",
            },
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as denied:
            urllib.request.urlopen(request, context=context, timeout=10)
        assert denied.value.code == 401
        with psycopg.connect(suite["control_native_url"]) as conn:
            sources = [
                row[0]
                for row in conn.execute(
                    "SELECT details->>'source' FROM security_audit WHERE actor = %s",
                    (login,),
                )
            ]
        assert sources == ["127.0.0.1"]
    finally:
        os.killpg(pid, signal.SIGTERM)
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            with socket.socket() as probe:
                if probe.connect_ex(("127.0.0.1", port)) != 0:
                    break
            time.sleep(0.2)
    with socket.socket() as probe:
        assert probe.connect_ex(("127.0.0.1", port)) != 0
    # Immediate restart after a stop is allowed (TIME_WAIT is not "in use").
    assert start_lan.main(["--config", str(config_path), "--check"]) == 0
    assert config_path.with_suffix(".log").stat().st_mode & 0o777 == 0o600
    assert config_path.with_suffix(".pid").stat().st_mode & 0o777 == 0o600


# ── Verifier corrections (F1, L1–L4) ───────────────────────────────────────

def test_F1_dotenv_con_clave_app_ausente_en_config(
    tmp_path: Path, base_config: dict[str, str]
) -> None:
    (tmp_path / ".env").write_text(
        "# dev\nP2_ENV=development\nexport p2_session_idle_seconds=60\nFOO=1\n"
    )
    with pytest.raises(start_lan.LaunchError) as exc:
        _REAL_CHECK_DOTENV(base_config, tmp_path)
    assert exc.value.code == "dotenv_key_not_in_config"
    base_config["P2_SESSION_IDLE_SECONDS"] = "1800"
    _REAL_CHECK_DOTENV(base_config, tmp_path)  # every app key now explicit


@pytest.mark.parametrize(
    "line",
    ["export\tP2_SOURCE_MAX_ATTEMPTS=99", "'P2_SOURCE_MAX_ATTEMPTS'=99",
     "  export   p2_source_max_attempts = 99", "ALLOWED_ORIGINS=http://x"],
)
def test_F1_dotenv_variantes_de_clave(
    tmp_path: Path, base_config: dict[str, str], line: str
) -> None:
    if line.startswith("ALLOWED_ORIGINS"):
        del base_config["ALLOWED_ORIGINS"]
    (tmp_path / ".env").write_text(line + "\n")
    with pytest.raises(start_lan.LaunchError) as exc:
        _REAL_CHECK_DOTENV(base_config, tmp_path)
    assert exc.value.code == "dotenv_key_not_in_config"


def test_F1_prepare_invoca_check_dotenv(
    tmp_path: Path, base_config: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(config: dict[str, str], backend: Path) -> None:
        assert backend == BACKEND_DIR
        raise start_lan.LaunchError("dotenv_key_not_in_config")

    monkeypatch.setattr(start_lan, "check_dotenv", refuse)
    assert _refusal(_write_config(tmp_path / "lan.json", base_config)) == "dotenv_key_not_in_config"


def test_F1_dotenv_sin_claves_app_o_ausente(tmp_path: Path, base_config: dict[str, str]) -> None:
    _REAL_CHECK_DOTENV(base_config, tmp_path)  # no .env
    (tmp_path / ".env").write_text("FOO=1\n# P2_ENV=development\n\n")
    _REAL_CHECK_DOTENV(base_config, tmp_path)


def test_L1_service_de_libpq_rechazado(tmp_path: Path, base_config: dict[str, str]) -> None:
    base_config["P2_CONTROL_DATABASE_URL"] = "postgresql+psycopg://p2ctl@/dms_control?service=lan"
    assert _refusal(_write_config(tmp_path / "lan.json", base_config)) == "database_service_not_allowed"


def test_L2_padre_symlink_hacia_el_repositorio(tmp_path: Path) -> None:
    link = tmp_path / "link"
    link.symlink_to(BACKEND_DIR / "scripts", target_is_directory=True)
    target = link / f"pki-{uuid.uuid4().hex}"
    with pytest.raises(lan_cert.CertError):
        lan_cert.generate(target, ["192.0.2.10"])
    assert not target.exists()


def test_L3_variables_uvicorn_heredadas_se_eliminan(base_config: dict[str, str]) -> None:
    env = start_lan.build_env(base_config, {"UVICORN_ENV_FILE": "/x/.env",
                                            "UVICORN_ROOT_PATH": "/x", "PATH": "/usr/bin"})
    assert not any(key.startswith("UVICORN_") for key in env)


def test_L4_archivo_existente_se_restringe_a_0600(tmp_path: Path) -> None:
    path = tmp_path / "lan.log"
    path.write_text("old\n")
    os.chmod(path, 0o644)
    os.close(start_lan._private_output(path, os.O_APPEND))
    assert path.stat().st_mode & 0o777 == 0o600
