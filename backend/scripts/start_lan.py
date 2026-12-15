"""Fail-closed launcher for DMS-TELECOM LAN mode (red-deploy).

REQ-CFG-001, REQ-TLS-002, REQ-NET-001/002, REQ-SEC-003. Usage:

    backend/.venv/bin/python -B backend/scripts/start_lan.py --config PATH [--check]

PATH is a private JSON object of strings (mode 0600, owned by you, not a
symlink, outside Git); template: ``deploy/lan/lan.example.json``. Keys:

- ``P2_*`` and ``ALLOWED_ORIGINS``: passed to the application (and only them);
- ``LAN_BIND_HOST``, ``LAN_PORT``, ``LAN_CERT``, ``LAN_KEY``: launcher only.

Every check must pass before any process starts; a refusal prints only the
check code (``LAN_LAUNCH_REFUSED: <code>``), never a configured value. The
application runs under uvicorn with TLS, without proxy-header processing
(``request.client.host`` is always the TCP peer), without a Server header and
without access log. ``<config stem>.pid``/``.log`` are written next to PATH.
``--check`` runs the checks and starts nothing. Because ``app.config`` also
reads ``<backend>/.env``, every ``P2_*``/``ALLOWED_ORIGINS`` key defined there
must be set explicitly in PATH (``dotenv_key_not_in_config`` otherwise).
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import os
import re
import socket
import stat
import subprocess
import sys
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from cryptography import x509
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import serialization
from sqlalchemy.engine import make_url

BACKEND_DIR = Path(__file__).resolve().parents[1]
LAN_KEYS = ("LAN_BIND_HOST", "LAN_PORT", "LAN_CERT", "LAN_KEY")
REQUIRED_APP_KEYS = (
    "P2_ENV",
    "ALLOWED_ORIGINS",
    "P2_DATABASE_URL",
    "P2_CONTROL_DATABASE_URL",
    "P2_FRONTEND_DIST",
)
DB_KEYS = ("P2_DATABASE_URL", "P2_CONTROL_DATABASE_URL", "P2_ADMIN_DATABASE_URL")
SCRUBBED_PREFIXES = ("P2_", "PG", "UVICORN_")


class LaunchError(Exception):
    """Refusal; ``code`` is the only thing ever printed."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _is_app_key(key: str) -> bool:
    return key.startswith("P2_") or key == "ALLOWED_ORIGINS"


def _private_file(path: Path, code: str) -> os.stat_result:
    try:
        info = path.lstat()
    except OSError:
        raise LaunchError(f"{code}_missing") from None
    if stat.S_ISLNK(info.st_mode):
        raise LaunchError(f"{code}_symlink")
    if not stat.S_ISREG(info.st_mode):
        raise LaunchError(f"{code}_not_regular")
    if info.st_uid != os.geteuid():
        raise LaunchError(f"{code}_owner")
    if info.st_mode & 0o077:
        raise LaunchError(f"{code}_permissions")
    return info


def load_config(path: Path) -> dict[str, str]:
    _private_file(path, "config")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise LaunchError("config_unreadable") from None
    if not isinstance(data, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in data.items()
    ):
        raise LaunchError("config_not_string_object")
    for key in data:
        if not (_is_app_key(key) or key in LAN_KEYS):
            raise LaunchError("config_unknown_key")
    for key in (*REQUIRED_APP_KEYS, *LAN_KEYS):
        if not data.get(key, "").strip():
            raise LaunchError(f"config_missing_{key.lower()}")
    return data


def check_env(config: Mapping[str, str]) -> None:
    if config["P2_ENV"] != "production":
        raise LaunchError("env_not_production")
    raw = config.get("P2_MFA_ENCRYPTION_KEYS") or config.get("P2_MFA_ENCRYPTION_KEY") or ""
    keys = [item.strip() for item in raw.split(",") if item.strip()]
    if not keys:
        raise LaunchError("mfa_key_missing")
    for key in keys:
        try:
            Fernet(key.encode())
        except (TypeError, ValueError):
            raise LaunchError("mfa_key_invalid") from None


def origin_hosts(config: Mapping[str, str]) -> list[str]:
    hosts: list[str] = []
    for origin in config["ALLOWED_ORIGINS"].split(","):
        origin = origin.strip()
        if not origin:
            continue
        parts = urlsplit(origin)
        if "*" in origin or parts.scheme != "https" or not parts.hostname:
            raise LaunchError("origin_not_https")
        if parts.path not in ("", "/") or parts.query or parts.fragment or parts.username:
            raise LaunchError("origin_invalid")
        hosts.append(parts.hostname.lower())
    if not hosts:
        raise LaunchError("origin_missing")
    return hosts


def _local_db_host(host: str | None) -> bool:
    if not host:
        return True  # default Unix socket
    if host.startswith("/"):
        return True  # Unix socket directory
    if host.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host.strip("[]")).is_loopback
    except ValueError:
        return False


def check_databases(config: Mapping[str, str]) -> None:
    for key in DB_KEYS:
        if key not in config:
            continue
        try:
            url = make_url(config[key])
        except Exception:
            raise LaunchError("database_url_invalid") from None
        if "service" in url.query:
            # libpq would take host/port from ~/.pg_service.conf (unverifiable).
            raise LaunchError("database_service_not_allowed")
        hosts: list[str | None] = [url.host]
        for param in ("host", "hostaddr"):
            value = url.query.get(param)
            values = value if isinstance(value, tuple) else (value,)
            for item in values:
                if item is not None:
                    hosts.extend(part.strip() for part in str(item).split(","))
        if not all(_local_db_host(host) for host in hosts):
            raise LaunchError("database_not_loopback")


def check_dist(config: Mapping[str, str]) -> None:
    dist = Path(config["P2_FRONTEND_DIST"])
    index = dist / "index.html"
    if not (dist.is_dir() and index.is_file() and not index.is_symlink()):
        raise LaunchError("frontend_dist_invalid")


def _san_covers(cert: x509.Certificate, host: str) -> bool:
    try:
        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    except x509.ExtensionNotFound:
        return False
    try:
        address = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        return host in {name.lower().rstrip(".") for name in san.get_values_for_type(x509.DNSName)}
    return address in san.get_values_for_type(x509.IPAddress)


def check_tls(config: Mapping[str, str], hosts: list[str], now: datetime | None = None) -> None:
    cert_path, key_path = Path(config["LAN_CERT"]), Path(config["LAN_KEY"])
    _private_file(key_path, "tls_key")
    try:
        cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
    except (OSError, ValueError):
        raise LaunchError("tls_cert_unreadable") from None
    try:
        key = serialization.load_pem_private_key(key_path.read_bytes(), password=None)
    except (OSError, ValueError, TypeError):
        raise LaunchError("tls_key_unreadable") from None
    public = serialization.PublicFormat.SubjectPublicKeyInfo
    if key.public_key().public_bytes(serialization.Encoding.DER, public) != (
        cert.public_key().public_bytes(serialization.Encoding.DER, public)
    ):
        raise LaunchError("tls_key_mismatch")
    now = now or datetime.now(UTC)
    if not cert.not_valid_before_utc <= now < cert.not_valid_after_utc:
        raise LaunchError("tls_cert_not_valid_now")
    if not all(_san_covers(cert, host) for host in hosts):
        raise LaunchError("tls_san_mismatch")


def check_bind(config: Mapping[str, str]) -> tuple[str, int]:
    host = config["LAN_BIND_HOST"].strip()
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        raise LaunchError("bind_host_not_ip") from None
    try:
        port = int(config["LAN_PORT"])
    except ValueError:
        raise LaunchError("bind_port_invalid") from None
    if not 1024 <= port <= 65535:
        raise LaunchError("bind_port_invalid")
    family = socket.AF_INET6 if address.version == 6 else socket.AF_INET
    with socket.socket(family, socket.SOCK_STREAM) as probe:
        # Same option uvicorn uses: TIME_WAIT leftovers of a just-stopped
        # instance are not "in use", but an active listener still is.
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind((host, port))
        except OSError:
            raise LaunchError("bind_port_in_use") from None
    return host, port


def check_backend(backend: Path, python: Path) -> None:
    if not (backend / "app/main.py").is_file():
        raise LaunchError("backend_dir_invalid")
    # Never another worktree's venv (AGENTS.md): only <backend>/.venv/bin/python.
    if python.absolute() != (backend / ".venv/bin/python").absolute():
        raise LaunchError("python_not_backend_venv")
    if not python.exists():
        raise LaunchError("python_missing")


# python-dotenv's key grammar: optional ``export``, then 'quoted' or bare key.
_DOTENV_KEY = re.compile(r"^\s*(?:export\s+)?(?:'([^']*)'|([^=#\s'\"]+))\s*=")


def _dotenv_keys(path: Path) -> set[str]:
    """Key names only (never values) of a dotenv file, upper-cased.

    Over-matching (e.g. a line inside a multi-line value) only makes the
    check stricter, never weaker.
    """
    keys: set[str] = set()
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        match = _DOTENV_KEY.match(line)
        if match:
            keys.add((match.group(1) or match.group(2) or "").upper())
    return keys


def check_dotenv(config: Mapping[str, str], backend: Path) -> None:
    """``app.config`` also reads ``<backend>/.env``: every app key it defines
    must be set explicitly in the private config (environment wins), so no
    development value can leak into LAN mode."""
    dotenv = backend / ".env"
    if not dotenv.exists():
        return
    try:
        names = _dotenv_keys(dotenv)
    except OSError:
        raise LaunchError("dotenv_unreadable") from None
    explicit = {key.upper() for key in config if _is_app_key(key)}
    if any(_is_app_key(name) and name not in explicit for name in names):
        raise LaunchError("dotenv_key_not_in_config")


def build_env(config: Mapping[str, str], parent: Mapping[str, str]) -> dict[str, str]:
    env = {
        key: value
        for key, value in parent.items()
        if not key.startswith(SCRUBBED_PREFIXES) and key != "ALLOWED_ORIGINS"
    }
    env.update({key: value for key, value in config.items() if _is_app_key(key)})
    return env


def build_command(python: Path, config: Mapping[str, str], host: str, port: int) -> list[str]:
    return [
        str(python), "-B", "-m", "uvicorn", "app.main:app",
        "--host", host, "--port", str(port),
        "--ssl-certfile", config["LAN_CERT"], "--ssl-keyfile", config["LAN_KEY"],
        "--no-proxy-headers", "--no-server-header", "--no-access-log",
    ]


def prepare(config_path: Path, backend: Path, python: Path) -> tuple[list[str], dict[str, str]]:
    """Run every check in order; return the command and child environment."""
    config = load_config(config_path)
    check_env(config)
    hosts = origin_hosts(config)
    check_databases(config)
    check_dist(config)
    check_tls(config, hosts)
    check_backend(backend, python)
    check_dotenv(config, backend)
    host, port = check_bind(config)
    return build_command(python, config, host, port), build_env(config, os.environ)


def _private_output(path: Path, flags: int) -> int:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | flags, 0o600)
    os.fchmod(fd, 0o600)  # also tighten a pre-existing file
    return fd


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DMS-TELECOM LAN mode launcher")
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--backend", type=Path, default=BACKEND_DIR)
    parser.add_argument("--python", type=Path, default=None)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    backend = args.backend.absolute()
    python = args.python or backend / ".venv/bin/python"
    try:
        command, env = prepare(args.config, backend, python)
    except LaunchError as exc:
        print(f"LAN_LAUNCH_REFUSED: {exc.code}", file=sys.stderr)
        return 2
    if args.check:
        print("LAN_CHECK_OK")
        return 0
    config_path = args.config.absolute()
    log_fd = _private_output(config_path.with_suffix(".log"), os.O_APPEND)
    with os.fdopen(log_fd, "ab") as log:
        proc = subprocess.Popen(
            command, cwd=backend, env=env, stdin=subprocess.DEVNULL,
            stdout=log, stderr=subprocess.STDOUT, start_new_session=True,
        )
    pid_path = config_path.with_suffix(".pid")
    pid_fd = _private_output(pid_path, os.O_TRUNC)
    with os.fdopen(pid_fd, "w") as pid_file:
        pid_file.write(f"{proc.pid}\n")
    print(f"LAN_BACKEND_STARTED: pid={proc.pid} pidfile={pid_path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
