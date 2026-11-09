"""Resolución de tenant, fail-closed y sesión operativa (REQ-ROUTE-001/002).

El tenant se obtiene únicamente de `principal.organization_id`; no existe
parámetro de base, URL, esquema o credencial suministrado por el cliente.
La fila de `organizations` debe existir y estar ACTIVE; la credencial debe
estar en el archivo protegido; la revisión del tenant debe coincidir con
`EXPECTED_TENANT_REVISION`. Cualquier fallo se traduce en 403/503 seguro y
nunca en una base por defecto.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator, Callable
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import (
    TENANT_ENGINE_CACHE_SIZE,
    TENANT_GLOBAL_CONNECTION_LIMIT,
    TENANT_MAX_OVERFLOW,
    TENANT_POOL_RECYCLE_SECONDS,
    TENANT_POOL_SIZE,
    TENANT_POOL_TIMEOUT_SECONDS,
    TENANT_SECRETS_FILE,
)
from app.control.engine import SessionLocal as ControlSessionLocal
from app.revision import EXPECTED_TENANT_REVISION
from app.telemetry import (
    current_organization_id,
    set_organization_id,
)
from app.tenancy.cache import TenantEngineCache
from app.tenancy.errors import TenantAccessDenied, TenantUnavailable
from app.tenancy.models import TenantContext, TenantRegistryEntry
from app.tenancy.secrets import load_tenant_secrets

ControlSessionFactory = Callable[[], AsyncSession]


def _default_cache() -> TenantEngineCache:
    return TenantEngineCache(
        max_entries=TENANT_ENGINE_CACHE_SIZE,
        pool_size=TENANT_POOL_SIZE,
        max_overflow=TENANT_MAX_OVERFLOW,
        pool_recycle_seconds=TENANT_POOL_RECYCLE_SECONDS,
        pool_timeout_seconds=TENANT_POOL_TIMEOUT_SECONDS,
        global_connection_limit=TENANT_GLOBAL_CONNECTION_LIMIT,
    )


class TenantResolver:
    def __init__(
        self,
        *,
        control_session_factory: ControlSessionFactory | None = None,
        secrets_file: Path | None = None,
        cache: TenantEngineCache | None = None,
        expected_revision: str = EXPECTED_TENANT_REVISION,
    ) -> None:
        self._control_session_factory = (
            control_session_factory or ControlSessionLocal
        )
        self._secrets_file = (
            secrets_file
            if secrets_file is not None
            else TENANT_SECRETS_FILE
        )
        self._cache = cache or _default_cache()
        self._expected_revision = expected_revision

    @property
    def cache(self) -> TenantEngineCache:
        return self._cache

    async def _load_entry(
        self, organization_id: str
    ) -> TenantRegistryEntry:
        try:
            async with self._control_session_factory() as session:
                row = (
                    await session.execute(
                        text(
                            "SELECT id::text, slug, display_name, db_name, "
                            "db_host, db_port, runtime_role, state, "
                            "updated_at FROM organizations "
                            "WHERE id = :organization_id"
                        ),
                        {"organization_id": organization_id},
                    )
                ).mappings().one_or_none()
        except Exception as exc:
            raise TenantUnavailable(
                "Servicio de tenants no disponible",
                code="TENANT_CONTROL_UNAVAILABLE",
            ) from exc
        if row is None:
            raise TenantAccessDenied(
                "Organización no registrada",
                code="TENANT_NOT_REGISTERED",
            )
        return TenantRegistryEntry(
            organization_id=str(row["id"]),
            slug=str(row["slug"]),
            display_name=str(row["display_name"]),
            database=str(row["db_name"]),
            host=str(row["db_host"]),
            port=int(row["db_port"]),
            runtime_role=str(row["runtime_role"]),
            state=str(row["state"]),
            updated_at=str(row["updated_at"]),
        )

    def _secret_for(self, slug: str) -> str:
        secrets = load_tenant_secrets(self._secrets_file)
        secret = secrets.get(slug)
        if not secret:
            raise TenantUnavailable(
                "Credenciales de tenant no disponibles",
                code="TENANT_CREDENTIALS_UNAVAILABLE",
            )
        return secret

    async def resolve(self, principal: Any) -> TenantContext:
        organization_id = getattr(principal, "organization_id", None)
        if not organization_id:
            raise TenantAccessDenied(
                "Contexto de organización requerido",
                code="TENANT_CONTEXT_REQUIRED",
            )
        entry = await self._load_entry(str(organization_id))
        if entry.state != "ACTIVE":
            await self._cache.evict(entry.organization_id)
            raise TenantAccessDenied(
                "Organización no operativa",
                code="TENANT_NOT_ACTIVE",
            )
        secret = self._secret_for(entry.slug)
        return await self._cache.get(entry, secret)

    async def tenant_session(
        self, principal: Any
    ) -> AsyncGenerator[AsyncSession, None]:
        context = await self.resolve(principal)
        previous_organization = current_organization_id()
        try:
            async with context.session_factory() as session:
                try:
                    revision = (
                        await session.execute(
                            text(
                                "SELECT version_num FROM "
                                "public.alembic_version"
                            )
                        )
                    ).scalar_one_or_none()
                except Exception as exc:
                    await self._cache.evict(context.organization_id)
                    raise TenantUnavailable(
                        "Base de datos de tenant no disponible",
                        code="TENANT_UNAVAILABLE",
                    ) from exc
                if revision != self._expected_revision:
                    await self._cache.evict(context.organization_id)
                    raise TenantUnavailable(
                        "Esquema de tenant no compatible",
                        code="TENANT_SCHEMA_MISMATCH",
                    )
                # La consulta de revisión inicia una transacción implícita.
                # Los handlers existentes deben recibir una sesión limpia y
                # conservar el control de sus propios bloques session.begin().
                await session.rollback()
                set_organization_id(context.organization_id)
                yield session
        finally:
            set_organization_id(previous_organization)

    async def dispose(self) -> None:
        await self._cache.dispose_all()


_default_resolver: TenantResolver | None = None


def get_default_resolver() -> TenantResolver:
    global _default_resolver
    if _default_resolver is None:
        _default_resolver = TenantResolver()
    return _default_resolver


def get_tenant_resolver() -> TenantResolver:
    """Dependencia FastAPI; las pruebas pueden sustituirla."""
    return get_default_resolver()


async def get_tenant_session(
    principal: Any,
) -> AsyncGenerator[AsyncSession, None]:
    """Dependencia única para rutas, reportes y trabajos autorizados."""
    async for session in get_default_resolver().tenant_session(principal):
        yield session
