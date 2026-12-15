"""Configuración de seguridad y arranque — REQ-AUTHN-004/009/010."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr

from app.config import ConfigError, Settings, validate_settings

BACKEND_DIR = Path(__file__).resolve().parents[1]
_S01_ENV_KEYS = (
    "P2_ENV",
    "P2_MFA_ENCRYPTION_KEY",
    "P2_MFA_ENCRYPTION_KEYS",
    "P2_CONTROL_DATABASE_URL",
    "P2_TENANT_SECRETS_FILE",
    "P2_DATABASE_URL",
    "ALLOWED_ORIGINS",
    "P2_FRONTEND_DIST",
)


def _clean_env(**overrides: str) -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if key not in _S01_ENV_KEYS}
    env.update(overrides)
    return env


def _import_config(env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-c", "import app.config"],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
    )


def _local_settings(monkeypatch: pytest.MonkeyPatch) -> Settings:
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    for key in _S01_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("P2_ENV", "development")
    return Settings()


def test_REQ_AUTHN_010_p2_env_ausente_impide_arranque(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    for key in _S01_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    config = Settings()

    assert config.env is None
    with pytest.raises(ConfigError, match="P2_ENV"):
        validate_settings(config)


def test_REQ_AUTHN_010_p2_env_invalido_impide_arranque() -> None:
    result = _import_config(_clean_env(P2_ENV="staging"))
    assert result.returncode != 0


def test_REQ_AUTHN_010_production_sin_mfa_key_impide_arranque() -> None:
    result = _import_config(
        _clean_env(
            P2_ENV="production",
            P2_MFA_ENCRYPTION_KEY="",
            ALLOWED_ORIGINS="https://app.example.com",
        )
    )
    assert result.returncode != 0
    assert "P2_MFA_ENCRYPTION_KEY" in result.stderr


def test_REQ_AUTHN_010_production_con_mfa_key_arranca() -> None:
    key = Fernet.generate_key().decode()
    result = _import_config(
        _clean_env(
            P2_ENV="production",
            P2_MFA_ENCRYPTION_KEY=key,
            ALLOWED_ORIGINS="https://app.example.com",
        )
    )
    assert result.returncode == 0, result.stderr
    assert key not in result.stdout + result.stderr


def test_REQ_AUTHN_010_clave_mfa_invalida_no_se_expone() -> None:
    secret = "clave-invalida-que-no-debe-aparecer"
    result = _import_config(
        _clean_env(
            P2_ENV="production",
            P2_MFA_ENCRYPTION_KEY=secret,
            ALLOWED_ORIGINS="https://app.example.com",
        )
    )
    assert result.returncode != 0
    assert "P2_MFA_ENCRYPTION_KEY" in result.stderr
    assert secret not in result.stdout + result.stderr


def test_REQ_AUTHN_004_loopback_http_solo_se_admite_en_development() -> None:
    result = _import_config(
        _clean_env(
            P2_ENV="development",
            ALLOWED_ORIGINS="http://127.0.0.1:5173",
        )
    )
    assert result.returncode == 0, result.stderr

    result = _import_config(
        _clean_env(
            P2_ENV="development",
            ALLOWED_ORIGINS="http://192.0.2.10:5173",
        )
    )
    assert result.returncode != 0
    assert "Secure" in result.stderr


def test_REQ_AUTHN_004_production_rechaza_origen_http() -> None:
    key = Fernet.generate_key().decode()
    result = _import_config(
        _clean_env(
            P2_ENV="production",
            P2_MFA_ENCRYPTION_KEY=key,
            ALLOWED_ORIGINS="http://app.example.com",
        )
    )
    assert result.returncode != 0
    assert "Secure" in result.stderr
    assert key not in result.stdout + result.stderr


def test_REQ_AUTHN_004_009_010_valores_por_defecto(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _local_settings(monkeypatch)
    validate_settings(config)

    assert config.control_database_url == (
        "postgresql+psycopg://p2admin@127.0.0.1:5432/dms_control"
    )
    assert config.tenant_secrets_file is None
    assert config.mfa_elevation_ttl_seconds == 300
    assert config.totp_max_attempts == 5
    assert config.session_idle_seconds == 1800
    assert config.session_absolute_seconds == 28800
    assert config.persistent_session_idle_seconds == 43200
    assert config.persistent_session_absolute_seconds == 604800
    assert config.csrf_token_bytes == 32
    assert config.login_max_attempts == 5
    assert config.login_window_seconds == 900
    assert config.login_lockout_seconds == 900
    assert config.source_max_attempts == 20
    assert config.source_window_seconds == 900
    assert config.source_block_seconds == 900
    assert config.totp_closed_challenge_limit == 3
    assert config.totp_closed_challenge_window_seconds == 900
    assert config.totp_elevation_block_seconds == 900
    assert len(config.mfa_encryption_keys) == 1


def test_REQ_AUTHN_010_control_db_y_tenant_secrets_se_leen(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _local_settings(monkeypatch)
    monkeypatch.setenv(
        "P2_CONTROL_DATABASE_URL",
        "postgresql+psycopg://ctl.example:5432/dms_control",
    )
    monkeypatch.setenv(
        "P2_TENANT_SECRETS_FILE", "/var/lib/p2/tenant-secrets.json"
    )
    config = Settings()
    validate_settings(config)

    assert config.control_database_url == (
        "postgresql+psycopg://ctl.example:5432/dms_control"
    )
    assert config.tenant_secrets_file == Path(
        "/var/lib/p2/tenant-secrets.json"
    )


def test_REQ_AUTHN_009_mfa_key_list_se_parsea_por_comas(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _local_settings(monkeypatch)
    key1 = Fernet.generate_key().decode()
    key2 = Fernet.generate_key().decode()
    monkeypatch.setenv("P2_MFA_ENCRYPTION_KEY", f"{key1}, {key2}")
    config = Settings()
    validate_settings(config)

    assert [key.get_secret_value() for key in config.mfa_encryption_keys] == [
        key1,
        key2,
    ]


def test_REQ_AUTHN_009_configuracion_totp_antigua_eliminada(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _local_settings(monkeypatch)
    validate_settings(config)

    import app.config as config_module

    assert "totp_window_seconds" not in Settings.model_fields
    assert "totp_lockout_seconds" not in Settings.model_fields
    assert not hasattr(config_module, "TOTP_WINDOW_SECONDS")
    assert not hasattr(config_module, "TOTP_LOCKOUT_SECONDS")


def test_REQ_AUTHN_010_mensaje_de_error_sin_secreto(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _local_settings(monkeypatch)
    key = Fernet.generate_key().decode()
    config.env = "production"
    config.allowed_origins = ["https://app.example.com"]
    config.mfa_encryption_keys = [SecretStr("invalida-" + key)]
    with pytest.raises(ConfigError, match="MFA_ENCRYPTION_KEY") as exc:
        validate_settings(config)
    assert key not in str(exc.value)


# ── red-deploy (REQ-APP-003, REQ-SEC-001) ──────────────────────────────────
_LAN_HTTPS = "https://192.0.2.10:8443"  # RFC 5737, documentación


def test_red_deploy_SEC_001_1_origen_lan_http_rechazado() -> None:
    key = Fernet.generate_key().decode()
    result = _import_config(
        _clean_env(
            P2_ENV="production",
            P2_MFA_ENCRYPTION_KEY=key,
            ALLOWED_ORIGINS="http://192.0.2.10:8443",
        )
    )
    assert result.returncode != 0
    assert "Secure" in result.stderr
    assert key not in result.stdout + result.stderr


def test_red_deploy_SEC_001_2_origen_lan_https_aceptado(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("<!doctype html>")
    key = Fernet.generate_key().decode()
    result = _import_config(
        _clean_env(
            P2_ENV="production",
            P2_MFA_ENCRYPTION_KEY=key,
            ALLOWED_ORIGINS=_LAN_HTTPS,
            P2_FRONTEND_DIST=str(tmp_path),
        )
    )
    assert result.returncode == 0, result.stderr
    assert key not in result.stdout + result.stderr


def test_red_deploy_APP_002_dist_ausente_o_vacio_es_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _local_settings(monkeypatch)
    validate_settings(config)
    assert config.frontend_dist is None

    monkeypatch.setenv("P2_FRONTEND_DIST", "  ")
    config = Settings()
    validate_settings(config)
    assert config.frontend_dist is None


def test_red_deploy_APP_003_dist_valido_se_normaliza(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<!doctype html>")
    _local_settings(monkeypatch)
    monkeypatch.setenv("P2_FRONTEND_DIST", str(tmp_path / "x" / ".." / "dist"))
    config = Settings()
    validate_settings(config)
    assert config.frontend_dist == dist.resolve()


@pytest.mark.parametrize(
    "caso", ["inexistente", "sin_index", "index_directorio", "index_symlink", "archivo"]
)
def test_red_deploy_APP_003_1_dist_invalido_impide_arranque(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, caso: str
) -> None:
    dist = tmp_path / "dist-privado-no-debe-aparecer"
    if caso != "inexistente":
        if caso == "archivo":
            dist.write_text("x")
        else:
            dist.mkdir()
    if caso == "index_directorio":
        (dist / "index.html").mkdir()
    if caso == "index_symlink":
        target = tmp_path / "fuera.html"
        target.write_text("<!doctype html>")
        (dist / "index.html").symlink_to(target)
    _local_settings(monkeypatch)
    monkeypatch.setenv("P2_FRONTEND_DIST", str(dist))
    config = Settings()
    with pytest.raises(ConfigError, match="P2_FRONTEND_DIST") as exc:
        validate_settings(config)
    assert str(dist) not in str(exc.value)
    assert "dist-privado" not in str(exc.value)


def test_red_deploy_APP_003_1_import_falla_sin_index(tmp_path: Path) -> None:
    result = _import_config(
        _clean_env(P2_ENV="development", P2_FRONTEND_DIST=str(tmp_path))
    )
    assert result.returncode != 0
    assert "P2_FRONTEND_DIST" in result.stderr
