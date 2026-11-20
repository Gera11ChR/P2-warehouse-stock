"""Caché LRU de engines de tenant y pools independientes (REQ-ROUTE-003).

Cada entrada está atada a la huella de su fila de registro más la huella
de la credencial. Un cambio de estado, ubicación, rol o secreto desecha el
engine anterior (y su pool) antes de crear el nuevo. El tamaño de la caché
y el límite global se derivan de la configuración, no de constantes.
"""

from __future__ import annotations

import asyncio
from collections import OrderedDict
from dataclasses import dataclass

from sqlalchemy.engine import URL
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.tenancy.models import TenantContext, TenantRegistryEntry


@dataclass
class _CachedTenant:
    engine: AsyncEngine
    session_factory: async_sessionmaker[AsyncSession]
    fingerprint: str


class TenantEngineCache:
    def __init__(
        self,
        *,
        max_entries: int,
        pool_size: int,
        max_overflow: int,
        pool_recycle_seconds: int,
        pool_timeout_seconds: int,
        global_connection_limit: int | None = None,
    ) -> None:
        if max_entries < 1 or pool_size < 1 or max_overflow < 0:
            raise ValueError("límites de pool inválidos")
        per_tenant = pool_size + max_overflow
        configured_global = (
            global_connection_limit
            if global_connection_limit is not None
            else max_entries * per_tenant
        )
        if configured_global < per_tenant:
            raise ValueError(
                "el límite global no puede ser menor que el límite por "
                "tenant"
            )
        self._max_entries = min(
            max_entries, configured_global // per_tenant
        )
        self._pool_size = pool_size
        self._max_overflow = max_overflow
        self._pool_recycle_seconds = pool_recycle_seconds
        self._pool_timeout_seconds = pool_timeout_seconds
        self._configured_global_limit = configured_global
        self._entries: OrderedDict[str, _CachedTenant] = OrderedDict()
        self._lock = asyncio.Lock()
        self._disposed = 0

    @property
    def max_entries(self) -> int:
        return self._max_entries

    @property
    def per_tenant_limit(self) -> int:
        return self._pool_size + self._max_overflow

    @property
    def configured_global_limit(self) -> int:
        return self._configured_global_limit

    @property
    def global_connection_limit(self) -> int:
        return self._max_entries * self.per_tenant_limit

    @property
    def disposed_count(self) -> int:
        return self._disposed

    def snapshot(self) -> dict[str, int]:
        return {
            organization_id: id(cached.engine)
            for organization_id, cached in self._entries.items()
        }

    def _build_engine(
        self, entry: TenantRegistryEntry, secret: str
    ) -> AsyncEngine:
        if entry.host.startswith("/"):
            url = URL.create(
                "postgresql+psycopg",
                username=entry.runtime_role,
                password=secret,
                host=None,
                database=entry.database,
                query={
                    "host": entry.host,
                    "port": str(entry.port),
                },
            )
        else:
            url = URL.create(
                "postgresql+psycopg",
                username=entry.runtime_role,
                password=secret,
                host=entry.host,
                port=entry.port,
                database=entry.database,
            )
        return create_async_engine(
            url,
            pool_size=self._pool_size,
            max_overflow=self._max_overflow,
            pool_recycle=self._pool_recycle_seconds,
            pool_timeout=self._pool_timeout_seconds,
            pool_pre_ping=True,
        )

    async def get(
        self, entry: TenantRegistryEntry, secret: str
    ) -> TenantContext:
        fingerprint = entry.fingerprint(secret)
        async with self._lock:
            cached = self._entries.get(entry.organization_id)
            if cached is not None and cached.fingerprint == fingerprint:
                self._entries.move_to_end(entry.organization_id)
                return TenantContext(
                    entry=entry,
                    engine=cached.engine,
                    session_factory=cached.session_factory,
                )
            if cached is not None:
                self._entries.pop(entry.organization_id, None)
                await cached.engine.dispose()
                self._disposed += 1

            engine = self._build_engine(entry, secret)
            session_factory = async_sessionmaker(
                engine,
                class_=AsyncSession,
                expire_on_commit=False,
            )
            cached = _CachedTenant(
                engine=engine,
                session_factory=session_factory,
                fingerprint=fingerprint,
            )
            self._entries[entry.organization_id] = cached
            while len(self._entries) > self._max_entries:
                _old_id, old = self._entries.popitem(last=False)
                await old.engine.dispose()
                self._disposed += 1
            return TenantContext(
                entry=entry,
                engine=engine,
                session_factory=session_factory,
            )

    async def evict(self, organization_id: str) -> None:
        async with self._lock:
            cached = self._entries.pop(organization_id, None)
            if cached is not None:
                await cached.engine.dispose()
                self._disposed += 1

    async def dispose_all(self) -> None:
        async with self._lock:
            entries = list(self._entries.values())
            self._entries.clear()
            for cached in entries:
                await cached.engine.dispose()
                self._disposed += 1
