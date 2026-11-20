"""Escritor del ledger central `security_audit` — REQ-RBAC-009.

Registra eventos de autenticación, MFA, sesión, identidad, permisos,
provisionamiento, denegaciones y organización con actor, organización,
objetivo, resultado e identificador de correlación. El escritor redacta
claves sensibles de `details` (password/secret/token/credential/key) antes
de persistir, nunca registra secretos en logs y NO traga errores: un fallo
de escritura se propaga al llamador.
"""

import json
import re
from enum import Enum
from typing import Any, Mapping
from uuid import UUID

import psycopg
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.telemetry import current_trace_id

REDACTED = "[REDACTED]"

_SENSITIVE_KEY_RE = re.compile(
    r"(?:^|[^A-Za-z0-9])(password|secret|token|credential|key)"
    r"(?:$|[^A-Za-z0-9])"
)


class SecurityEventKind(str, Enum):
    AUTHENTICATION = "authentication"
    MFA = "mfa"
    SESSION = "session"
    IDENTITY = "identity"
    PERMISSION = "permission"
    PROVISIONING = "provisioning"
    DENIAL = "denial"
    ORGANIZATION = "organization"


_EVENT_VALUES = {tipo.value for tipo in SecurityEventKind}


def _redactar(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            clave: (
                REDACTED
                if isinstance(clave, str)
                and _SENSITIVE_KEY_RE.search(clave)
                else _redactar(valor)
            )
            for clave, valor in value.items()
        }
    if isinstance(value, list):
        return [_redactar(item) for item in value]
    return value


def _validar_evento(evento: SecurityEventKind | str) -> str:
    nombre = (
        evento.value if isinstance(evento, SecurityEventKind) else str(evento)
    )
    if nombre not in _EVENT_VALUES:
        raise ValueError(
            f"tipo de evento de auditoría desconocido: {nombre!r}; "
            f"permitidos: {sorted(_EVENT_VALUES)}"
        )
    return nombre


async def write_security_event(
    session: AsyncSession,
    *,
    event: SecurityEventKind | str,
    actor: str,
    result: str,
    organization_id: UUID | str | None = None,
    target: str | None = None,
    details: Mapping[str, Any] | None = None,
    correlation_id: str | None = None,
) -> int:
    nombre_evento = _validar_evento(event)
    fila = await session.execute(
        text(
            "INSERT INTO security_audit "
            "(organization_id, actor, event, result, target, details, "
            "correlation_id) VALUES "
            "(:organization_id, :actor, :event, :result, :target, "
            "CAST(:details AS jsonb), :correlation_id) RETURNING id"
        ),
        {
            "organization_id": str(organization_id)
            if organization_id is not None
            else None,
            "actor": actor,
            "event": nombre_evento,
            "result": result,
            "target": target,
            "details": json.dumps(
                _redactar(dict(details or {})), ensure_ascii=False
            ),
            "correlation_id": correlation_id or current_trace_id(),
        },
    )
    await session.flush()
    return int(fila.scalar_one())


def write_security_event_sync(
    conn: psycopg.Connection[Any],
    *,
    event: SecurityEventKind | str,
    actor: str,
    result: str,
    organization_id: UUID | str | None = None,
    target: str | None = None,
    details: Mapping[str, Any] | None = None,
    correlation_id: str | None = None,
) -> int:
    """Variante síncrona para el CLI/servicio de aprovisionamiento.

    Conserva las mismas garantías que `write_security_event`: valida el
    tipo de evento, redacta claves sensibles, devuelve el id insertado y
    propaga cualquier fallo de escritura. El llamador controla la
    transacción/autocommit de ``conn``.
    """
    nombre_evento = _validar_evento(event)
    fila = conn.execute(
        "INSERT INTO security_audit "
        "(organization_id, actor, event, result, target, details, "
        "correlation_id) VALUES "
        "(%s, %s, %s, %s, %s, CAST(%s AS jsonb), %s) RETURNING id",
        (
            str(organization_id) if organization_id is not None else None,
            actor,
            nombre_evento,
            result,
            target,
            json.dumps(_redactar(dict(details or {})), ensure_ascii=False),
            correlation_id or current_trace_id(),
        ),
    ).fetchone()
    if fila is None:
        raise RuntimeError("security_audit no devolvió el id insertado")
    return int(fila[0])
