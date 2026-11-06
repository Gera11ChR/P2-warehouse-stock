"""Credenciales runtime de tenants desde un archivo JSON protegido."""

from __future__ import annotations

import json
import stat
from pathlib import Path

from app.tenancy.errors import TenantUnavailable


def load_tenant_secrets(path: Path | None) -> dict[str, str]:
    """Carga `{slug: password}` desde un archivo modo 0600.

    Un archivo ausente, con permisos de grupo/otros, JSON inválido o una
    entrada no textual se traduce en un 503 seguro sin incluir el path ni
    valores en el mensaje.
    """
    if path is None:
        raise TenantUnavailable(
            "Credenciales de tenant no configuradas",
            code="TENANT_CREDENTIALS_UNAVAILABLE",
        )
    try:
        info = path.stat()
    except OSError as exc:
        raise TenantUnavailable(
            "Credenciales de tenant no disponibles",
            code="TENANT_CREDENTIALS_UNAVAILABLE",
        ) from exc
    if stat.S_IMODE(info.st_mode) & 0o077:
        raise TenantUnavailable(
            "Credenciales de tenant no disponibles",
            code="TENANT_CREDENTIALS_UNAVAILABLE",
        )
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise TenantUnavailable(
            "Credenciales de tenant no disponibles",
            code="TENANT_CREDENTIALS_UNAVAILABLE",
        ) from exc
    if not isinstance(data, dict):
        raise TenantUnavailable(
            "Credenciales de tenant no disponibles",
            code="TENANT_CREDENTIALS_UNAVAILABLE",
        )
    result: dict[str, str] = {}
    for slug, password in data.items():
        if (
            not isinstance(slug, str)
            or not slug
            or not isinstance(password, str)
            or not password
        ):
            raise TenantUnavailable(
                "Credenciales de tenant no disponibles",
                code="TENANT_CREDENTIALS_UNAVAILABLE",
            )
        result[slug] = password
    return result
