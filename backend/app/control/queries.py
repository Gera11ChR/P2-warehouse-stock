"""Consultas de lectura sobre el ledger central `security_audit`.

Mínimas y parametrizadas: contadores de eventos (usados por el throttling
de login definido en plan §3.4) y listado acotado de eventos. Ninguna
consulta expone secretos (el detalle redactado es lo único persistido).
"""

from datetime import datetime
from typing import Any, Mapping
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def count_events(
    session: AsyncSession,
    *,
    event: str | None = None,
    actor: str | None = None,
    organization_id: UUID | str | None = None,
    since: datetime | None = None,
) -> int:
    condiciones: list[str] = []
    params: dict[str, Any] = {}
    if event is not None:
        condiciones.append("event = :event")
        params["event"] = event
    if actor is not None:
        condiciones.append("actor = :actor")
        params["actor"] = actor
    if organization_id is not None:
        condiciones.append("organization_id = :organization_id")
        params["organization_id"] = str(organization_id)
    if since is not None:
        condiciones.append("at >= :since")
        params["since"] = since

    where = (
        " WHERE " + " AND ".join(condiciones) if condiciones else ""
    )
    fila = await session.execute(
        text(f"SELECT count(*) FROM security_audit{where}"), params
    )
    return int(fila.scalar_one())


async def list_events(
    session: AsyncSession,
    *,
    organization_id: UUID | str | None = None,
    event: str | None = None,
    actor: str | None = None,
    limit: int = 100,
) -> list[Mapping[str, Any]]:
    condiciones: list[str] = []
    params: dict[str, Any] = {"limit": limit}
    if organization_id is not None:
        condiciones.append("organization_id = :organization_id")
        params["organization_id"] = str(organization_id)
    if event is not None:
        condiciones.append("event = :event")
        params["event"] = event
    if actor is not None:
        condiciones.append("actor = :actor")
        params["actor"] = actor

    where = (
        " WHERE " + " AND ".join(condiciones) if condiciones else ""
    )
    filas = await session.execute(
        text(
            "SELECT id, at, organization_id, actor, event, result, target, "
            f"details, correlation_id FROM security_audit{where} "
            "ORDER BY id LIMIT :limit"
        ),
        params,
    )
    return [dict(fila) for fila in filas.mappings().all()]
