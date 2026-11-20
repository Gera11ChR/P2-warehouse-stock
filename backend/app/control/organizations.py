"""T21A: transiciones de organización y evidencia en una sola transacción.

REQ-PROV-004 / REQ-RBAC-009. El caller HTTP aplica PA, MFA y CSRF;
PostgreSQL serializa el estado actual con FOR UPDATE. No se abre un tenant.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.control.audit import SecurityEventKind, write_security_event
from app.errors import BusinessRuleError
from app.tenancy.errors import TenantUnavailable

_COLUMNS = "id::text, slug, display_name, state, failed_step, created_at, updated_at"
_TRANSITIONS = {("ACTIVE", "SUSPENDED"), ("SUSPENDED", "ACTIVE")}


async def change_organization_state(
    control: AsyncSession,
    *,
    organization_id: str,
    target_state: str,
    actor: str,
) -> dict[str, Any]:
    """Confirma estado+auditoría, o solo la evidencia de un rechazo.

    Los errores de dominio se lanzan DESPUÉS del commit de la denegación;
    los fallos de persistencia revierten la transacción y no filtran SQL.
    """
    try:
        canonical_id: str | None = str(UUID(organization_id))
    except (ValueError, TypeError, AttributeError):
        canonical_id = None
    error: BusinessRuleError | None = None
    result: dict[str, Any] = {}
    try:
        async with control.begin():
            row = None
            if canonical_id is not None:
                row = (await control.execute(
                    text(f"SELECT {_COLUMNS} FROM organizations "
                         "WHERE id = :id FOR UPDATE"),
                    {"id": canonical_id},
                )).mappings().one_or_none()
            before = str(row["state"]) if row is not None else None
            if row is None:
                error = BusinessRuleError(
                    "Organización no encontrada", code="ORGANIZATION_NOT_FOUND", status_code=404,
                )
            elif (before, target_state) not in _TRANSITIONS:
                error = BusinessRuleError(
                    "Transición de organización no permitida",
                    code="ORGANIZATION_STATE_CONFLICT", status_code=409,
                )
            if error is not None:
                await write_security_event(
                    control, event=SecurityEventKind.DENIAL, actor=actor,
                    organization_id=canonical_id if row is not None else None,
                    target=canonical_id or organization_id, result="denied",
                    details={"action": "state_change", "code": error.code,
                             "before": {"state": before}, "requested_state": target_state},
                )
            else:
                updated = (await control.execute(
                    text("UPDATE organizations SET state = :state, updated_at = now() "
                         "WHERE id = :id AND state = :before "
                         f"RETURNING {_COLUMNS}"),
                    {"id": canonical_id, "state": target_state, "before": before},
                )).mappings().one()
                await write_security_event(
                    control, event=SecurityEventKind.ORGANIZATION, actor=actor,
                    organization_id=canonical_id, target=canonical_id, result="success",
                    details={"action": "state_change", "before": {"state": before},
                             "after": {"state": target_state}},
                )
                result = dict(updated)
    except Exception as exc:
        await control.rollback()
        raise TenantUnavailable(
            "Servicio no disponible", code="SERVICE_UNAVAILABLE",
        ) from exc
    if error is not None:
        raise error
    return result
