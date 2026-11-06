"""Modelos internos de resolución de tenant."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
)


@dataclass(frozen=True)
class TenantRegistryEntry:
    """Fila mínima de `organizations` necesaria para enrutar."""

    organization_id: str
    slug: str
    display_name: str
    database: str
    host: str
    port: int
    runtime_role: str
    state: str
    updated_at: str

    def fingerprint(self, secret: str) -> str:
        """Huella de ubicación, estado, rol y credencial para invalidar caché."""
        credential = hashlib.sha256(secret.encode("utf-8")).hexdigest()
        material = "\x1f".join(
            (
                self.organization_id,
                self.database,
                self.host,
                str(self.port),
                self.runtime_role,
                self.state,
                self.updated_at,
                credential,
            )
        )
        return hashlib.sha256(material.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class TenantContext:
    entry: TenantRegistryEntry
    engine: AsyncEngine
    session_factory: async_sessionmaker[AsyncSession]

    @property
    def organization_id(self) -> str:
        return self.entry.organization_id

    @property
    def slug(self) -> str:
        return self.entry.slug

    @property
    def database(self) -> str:
        return self.entry.database
