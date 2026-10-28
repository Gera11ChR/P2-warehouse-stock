from pathlib import Path
from typing import Annotated, Any
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from cryptography.fernet import Fernet
from pydantic import BeforeValidator, Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]

_DEFAULT_ALLOWED_ORIGINS = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
)


def _split_csv(value: Any) -> Any:
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    return value


CommaSeparated = Annotated[list[str], NoDecode, BeforeValidator(_split_csv)]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    database_url: str = Field(
        default="postgresql+psycopg://p2admin@127.0.0.1:5432/p2",
        validation_alias="P2_DATABASE_URL",
        min_length=1,
    )
    transfer_approval_threshold: int = Field(
        default=100, validation_alias="P2_TRANSFER_APPROVAL_THRESHOLD"
    )
    mfa_encryption_key: str = Field(
        default_factory=lambda: Fernet.generate_key().decode(),
        validation_alias="P2_MFA_ENCRYPTION_KEY",
    )
    mfa_elevation_ttl_seconds: int = Field(
        default=300, validation_alias="P2_MFA_ELEVATION_TTL_SECONDS"
    )
    totp_max_attempts: int = Field(
        default=5, validation_alias="P2_TOTP_MAX_ATTEMPTS"
    )
    totp_window_seconds: int = Field(
        default=600, validation_alias="P2_TOTP_WINDOW_SECONDS"
    )
    totp_lockout_seconds: int = Field(
        default=900, validation_alias="P2_TOTP_LOCKOUT_SECONDS"
    )
    reportes_tz: str = Field(
        default="America/Mexico_City", validation_alias="P2_REPORTES_TZ"
    )
    allowed_origins: CommaSeparated = Field(
        default_factory=lambda: list(_DEFAULT_ALLOWED_ORIGINS)
    )

    @field_validator("mfa_encryption_key", mode="before")
    @classmethod
    def _mfa_key_no_vacia(cls, value: Any) -> Any:
        return value or Fernet.generate_key().decode()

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


settings = Settings()

DATABASE_URL = settings.database_url
TRANSFER_APPROVAL_THRESHOLD = settings.transfer_approval_threshold
MFA_ENCRYPTION_KEY = settings.mfa_encryption_key
MFA_ELEVATION_TTL_SECONDS = settings.mfa_elevation_ttl_seconds
TOTP_MAX_ATTEMPTS = settings.totp_max_attempts
TOTP_WINDOW_SECONDS = settings.totp_window_seconds
TOTP_LOCKOUT_SECONDS = settings.totp_lockout_seconds
REPORTES_TZ = settings.reportes_tz
ALLOWED_ORIGINS = settings.allowed_origins
