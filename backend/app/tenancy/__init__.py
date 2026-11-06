"""Resolución server-side de tenants (plan S01 §3.6).

Expone el resolver, la caché de engines, la sesión operativa y los errores
seguros 403/503. Ningún módulo de este paquete usa el engine por defecto
de `app.db`.
"""

from app.tenancy.cache import TenantEngineCache
from app.tenancy.errors import (
    TenantAccessDenied,
    TenantRoutingError,
    TenantUnavailable,
)
from app.tenancy.models import TenantContext, TenantRegistryEntry
from app.tenancy.resolver import (
    TenantResolver,
    get_default_resolver,
    get_tenant_resolver,
    get_tenant_session,
)
from app.tenancy.secrets import load_tenant_secrets

__all__ = [
    "TenantAccessDenied",
    "TenantContext",
    "TenantEngineCache",
    "TenantRegistryEntry",
    "TenantResolver",
    "TenantRoutingError",
    "TenantUnavailable",
    "get_default_resolver",
    "get_tenant_resolver",
    "get_tenant_session",
    "load_tenant_secrets",
]
