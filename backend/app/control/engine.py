"""Engine y sesiones de la base de datos central de control.

El engine se construye exclusivamente desde `CONTROL_DATABASE_URL` y nunca
desde la URL operativa del tenant. `crear_engine`/`crear_sessionmaker`
permiten a las pruebas apuntar a un clúster aislado sin tocar el engine de
producción.
"""

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.config import CONTROL_DATABASE_URL


def crear_engine(url: str | None = None) -> AsyncEngine:
    return create_async_engine(url or CONTROL_DATABASE_URL, hide_parameters=True)


def crear_sessionmaker(
    url: str | None = None,
) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(
        crear_engine(url),
        class_=AsyncSession,
        expire_on_commit=False,
    )


engine: AsyncEngine = crear_engine()
SessionLocal = crear_sessionmaker()


async def get_control_session() -> AsyncGenerator[AsyncSession, None]:
    async with SessionLocal() as session:
        yield session
