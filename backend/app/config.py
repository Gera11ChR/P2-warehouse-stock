import ipaddress
from pathlib import Path
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from cryptography.fernet import Fernet
from pydantic import (
    AliasChoices,
    BeforeValidator,
    Field,
    SecretStr,
    field_validator,
)
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]

_DEFAULT_ALLOWED_ORIGINS = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
)
_DEFAULT_CONTROL_DATABASE_URL = (
    "postgresql+psycopg://p2admin@127.0.0.1:5432/dms_control"
)
_LOOPBACK_HOSTS = {"localhost"}


def _split_csv(value: Any) -> Any:
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    return value


CommaSeparated = Annotated[list[str], NoDecode, BeforeValidator(_split_csv)]
MfaKeyList = Annotated[
    list[SecretStr], NoDecode, BeforeValidator(_split_csv)
]


class ConfigError(RuntimeError):
    pass


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    env: Literal["development", "production"] | None = Field(
        default=None, validation_alias="P2_ENV"
    )
    database_url: str = Field(
        default="postgresql+psycopg://p2admin@127.0.0.1:5432/p2",
        validation_alias="P2_DATABASE_URL",
        min_length=1,
    )
    control_database_url: str = Field(
        default=_DEFAULT_CONTROL_DATABASE_URL,
        validation_alias="P2_CONTROL_DATABASE_URL",
        min_length=1,
    )
    tenant_secrets_file: Path | None = Field(
        default=None, validation_alias="P2_TENANT_SECRETS_FILE"
    )
    tenant_pool_size: int = Field(
        default=5, ge=1, validation_alias="P2_TENANT_POOL_SIZE"
    )
    tenant_max_overflow: int = Field(
        default=5, ge=0, validation_alias="P2_TENANT_MAX_OVERFLOW"
    )
    tenant_pool_recycle_seconds: int = Field(
        default=1800,
        ge=1,
        validation_alias="P2_TENANT_POOL_RECYCLE_SECONDS",
    )
    tenant_pool_timeout_seconds: int = Field(
        default=30,
        ge=1,
        validation_alias="P2_TENANT_POOL_TIMEOUT_SECONDS",
    )
    tenant_engine_cache_size: int = Field(
        default=20,
        ge=1,
        validation_alias="P2_TENANT_ENGINE_CACHE_SIZE",
    )
    tenant_global_connection_limit: int = Field(
        default=200,
        ge=1,
        validation_alias="P2_TENANT_GLOBAL_CONNECTION_LIMIT",
    )
    transfer_approval_threshold: int = Field(
        default=100, validation_alias="P2_TRANSFER_APPROVAL_THRESHOLD"
    )
    mfa_encryption_keys: MfaKeyList = Field(
        default_factory=list,
        validation_alias=AliasChoices(
            "P2_MFA_ENCRYPTION_KEYS", "P2_MFA_ENCRYPTION_KEY"
        ),
    )
    mfa_elevation_ttl_seconds: int = Field(
        default=300,
        ge=1,
        validation_alias="P2_MFA_ELEVATION_TTL_SECONDS",
    )
    totp_max_attempts: int = Field(
        default=5, ge=1, validation_alias="P2_TOTP_MAX_ATTEMPTS"
    )
    session_idle_seconds: int = Field(
        default=1800, ge=1, validation_alias="P2_SESSION_IDLE_SECONDS"
    )
    session_absolute_seconds: int = Field(
        default=28800,
        ge=1,
        validation_alias="P2_SESSION_ABSOLUTE_SECONDS",
    )
    persistent_session_idle_seconds: int = Field(
        default=43200,
        ge=1,
        validation_alias="P2_PERSISTENT_SESSION_IDLE_SECONDS",
    )
    persistent_session_absolute_seconds: int = Field(
        default=604800,
        ge=1,
        validation_alias="P2_PERSISTENT_SESSION_ABSOLUTE_SECONDS",
    )
    csrf_token_bytes: int = Field(
        default=32, ge=1, validation_alias="P2_CSRF_TOKEN_BYTES"
    )
    login_max_attempts: int = Field(
        default=5, ge=1, validation_alias="P2_LOGIN_MAX_ATTEMPTS"
    )
    login_window_seconds: int = Field(
        default=900, ge=1, validation_alias="P2_LOGIN_WINDOW_SECONDS"
    )
    login_lockout_seconds: int = Field(
        default=900, ge=1, validation_alias="P2_LOGIN_LOCKOUT_SECONDS"
    )
    source_max_attempts: int = Field(
        default=20, ge=1, validation_alias="P2_SOURCE_MAX_ATTEMPTS"
    )
    source_window_seconds: int = Field(
        default=900, ge=1, validation_alias="P2_SOURCE_WINDOW_SECONDS"
    )
    source_block_seconds: int = Field(
        default=900, ge=1, validation_alias="P2_SOURCE_BLOCK_SECONDS"
    )
    totp_closed_challenge_limit: int = Field(
        default=3,
        ge=1,
        validation_alias="P2_TOTP_CLOSED_CHALLENGE_LIMIT",
    )
    totp_closed_challenge_window_seconds: int = Field(
        default=900,
        ge=1,
        validation_alias="P2_TOTP_CLOSED_CHALLENGE_WINDOW_SECONDS",
    )
    totp_elevation_block_seconds: int = Field(
        default=900,
        ge=1,
        validation_alias="P2_TOTP_ELEVATION_BLOCK_SECONDS",
    )
    reportes_tz: str = Field(
        default="America/Mexico_City", validation_alias="P2_REPORTES_TZ"
    )
    allowed_origins: CommaSeparated = Field(
        default_factory=lambda: list(_DEFAULT_ALLOWED_ORIGINS)
    )
    # red-deploy (REQ-APP-001..003): build del frontend servido en el mismo
    # origen. Sin valor (o vacío) no se monta ninguna ruta estática.
    frontend_dist: Path | None = Field(
        default=None, validation_alias="P2_FRONTEND_DIST"
    )

    @field_validator("frontend_dist", mode="before")
    @classmethod
    def _dist_vacio_es_none(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("reportes_tz", mode="before")
    @classmethod
    def _tz_valida(cls, value: Any) -> str:
        value = value or "America/Mexico_City"
        ZoneInfo(value)
        return value

    @field_validator("allowed_origins")
    @classmethod
    def _origins_seguros(cls, origins: list[str]) -> list[str]:
        if not origins:
            raise ValueError("ALLOWED_ORIGINS no puede estar vacío")

        normalizados: list[str] = []
        for origen in origins:
            if "*" in origen:
                raise ValueError(
                    "ALLOWED_ORIGINS no admite comodines cuando "
                    "allow_credentials=True"
                )

            partes = urlsplit(origen)
            if (
                partes.scheme not in {"http", "https"}
                or not partes.hostname
                or partes.path not in ("", "/")
                or partes.query
                or partes.fragment
                or partes.username
                or partes.password
            ):
                raise ValueError(f"Origen CORS inválido: {origen!r}")

            normalizado = f"{partes.scheme}://{partes.netloc.lower()}"
            if normalizado not in normalizados:
                normalizados.append(normalizado)

        return normalizados


def _is_loopback(hostname: str | None) -> bool:
    if not hostname:
        return False
    host = hostname.lower()
    if host in _LOOPBACK_HOSTS:
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _secure_cookies_possible(env: str, origins: list[str]) -> bool:
    for origin in origins:
        parts = urlsplit(origin)
        if parts.scheme == "https":
            continue
        if env == "development" and _is_loopback(parts.hostname):
            continue
        return False
    return True


def validate_settings(config: Settings) -> None:
    if config.env is None:
        raise ConfigError(
            "P2_ENV no está definido; configure 'development' o 'production'"
        )

    if not config.mfa_encryption_keys:
        if config.env != "development":
            raise ConfigError(
                "P2_MFA_ENCRYPTION_KEY es obligatoria en production"
            )
        config.mfa_encryption_keys = [
            SecretStr(Fernet.generate_key().decode())
        ]

    for key in config.mfa_encryption_keys:
        try:
            Fernet(key.get_secret_value().encode())
        except (TypeError, ValueError):
            raise ConfigError(
                "P2_MFA_ENCRYPTION_KEY contiene una clave Fernet inválida"
            ) from None

    if not _secure_cookies_possible(config.env, config.allowed_origins):
        raise ConfigError(
            "Configuración insegura: las cookies Secure requieren HTTPS "
            "fuera del loopback de development"
        )

    if config.frontend_dist is not None:
        dist = config.frontend_dist.resolve()
        index = dist / "index.html"
        if not (
            dist.is_dir() and index.is_file() and not index.is_symlink()
        ):
            raise ConfigError(
                "P2_FRONTEND_DIST no contiene un build válido (index.html)"
            )
        config.frontend_dist = dist

    tenant_limit = config.tenant_pool_size + config.tenant_max_overflow
    tenant_ceiling = config.tenant_engine_cache_size * tenant_limit
    if not tenant_limit <= config.tenant_global_connection_limit <= (
        tenant_ceiling
    ):
        raise ConfigError(
            "P2_TENANT_GLOBAL_CONNECTION_LIMIT debe estar entre "
            f"{tenant_limit} y {tenant_ceiling}"
        )


settings = Settings()
validate_settings(settings)

ENV = settings.env
DATABASE_URL = settings.database_url
CONTROL_DATABASE_URL = settings.control_database_url
TENANT_SECRETS_FILE = settings.tenant_secrets_file
TENANT_POOL_SIZE = settings.tenant_pool_size
TENANT_MAX_OVERFLOW = settings.tenant_max_overflow
TENANT_POOL_RECYCLE_SECONDS = settings.tenant_pool_recycle_seconds
TENANT_POOL_TIMEOUT_SECONDS = settings.tenant_pool_timeout_seconds
TENANT_ENGINE_CACHE_SIZE = settings.tenant_engine_cache_size
TENANT_GLOBAL_CONNECTION_LIMIT = settings.tenant_global_connection_limit
TRANSFER_APPROVAL_THRESHOLD = settings.transfer_approval_threshold
MFA_ENCRYPTION_KEYS = [
    key.get_secret_value() for key in settings.mfa_encryption_keys
]
MFA_ENCRYPTION_KEY = MFA_ENCRYPTION_KEYS[0]
MFA_ELEVATION_TTL_SECONDS = settings.mfa_elevation_ttl_seconds
TOTP_MAX_ATTEMPTS = settings.totp_max_attempts
SESSION_IDLE_SECONDS = settings.session_idle_seconds
SESSION_ABSOLUTE_SECONDS = settings.session_absolute_seconds
PERSISTENT_SESSION_IDLE_SECONDS = settings.persistent_session_idle_seconds
PERSISTENT_SESSION_ABSOLUTE_SECONDS = (
    settings.persistent_session_absolute_seconds
)
CSRF_TOKEN_BYTES = settings.csrf_token_bytes
LOGIN_MAX_ATTEMPTS = settings.login_max_attempts
LOGIN_WINDOW_SECONDS = settings.login_window_seconds
LOGIN_LOCKOUT_SECONDS = settings.login_lockout_seconds
SOURCE_MAX_ATTEMPTS = settings.source_max_attempts
SOURCE_WINDOW_SECONDS = settings.source_window_seconds
SOURCE_BLOCK_SECONDS = settings.source_block_seconds
TOTP_CLOSED_CHALLENGE_LIMIT = settings.totp_closed_challenge_limit
TOTP_CLOSED_CHALLENGE_WINDOW_SECONDS = (
    settings.totp_closed_challenge_window_seconds
)
TOTP_ELEVATION_BLOCK_SECONDS = settings.totp_elevation_block_seconds
REPORTES_TZ = settings.reportes_tz
ALLOWED_ORIGINS = settings.allowed_origins
FRONTEND_DIST = settings.frontend_dist
