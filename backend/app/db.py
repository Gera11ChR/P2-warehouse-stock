"""Engine legado, Base ORM y sesión operativa ligada al principal (T16).

`SessionLocal`/`engine` se conservan únicamente para pruebas y scripts
legados; ninguna ruta de la aplicación los usa. `get_session` resuelve la
base exclusivamente desde `principal.organization_id` mediante el resolver
de `app.tenancy`; un principal de plataforma no obtiene sesión operativa.
"""

from collections.abc import AsyncGenerator
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.auth.permissions import ROLE_PA
from app.auth.principal import Principal, get_principal
from app.config import DATABASE_URL
from app.errors import AuthorizationError
from app.tenancy.resolver import TenantResolver, get_tenant_resolver


class Base(DeclarativeBase):
    pass


engine = create_async_engine(DATABASE_URL)
SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def get_session(
    principal: Annotated[Principal, Depends(get_principal)],
    resolver: Annotated[TenantResolver, Depends(get_tenant_resolver)],
) -> AsyncGenerator[AsyncSession, None]:
    if principal.role == ROLE_PA or principal.organization_id is None:
        raise AuthorizationError(
            "La cuenta de plataforma no tiene contexto operativo",
            code="TENANT_CONTEXT_REQUIRED",
            actor=principal.login,
        )
    async for session in resolver.tenant_session(principal):
        yield session
