"""Auditoría de seguridad de la propia organización (T19, REQ-RBAC-009).

El Administrador de Organización consulta únicamente los eventos de
seguridad de su organización en el ledger central. El filtro se impone
siempre en el servidor a partir del principal autenticado; un selector de
otra organización se rechaza. No se abre ninguna conexión operativa.
"""

from __future__ import annotations

from typing import Annotated, Any, Mapping
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.principal import Principal, get_principal
from app.control.engine import get_control_session
from app.control.queries import list_events
from app.errors import AuthorizationError
from app.schemas.plataforma import AuditEventOut

router = APIRouter(prefix="/organizacion", tags=["organizacion"])

ControlDep = Annotated[AsyncSession, Depends(get_control_session)]
PrincipalDep = Annotated[Principal, Depends(get_principal)]


def _audit_event_out(row: Mapping[str, Any]) -> AuditEventOut:
    details = row["details"]
    return AuditEventOut(
        id=int(row["id"]),
        at=row["at"],
        organization_id=(
            str(row["organization_id"])
            if row["organization_id"] is not None
            else None
        ),
        actor=str(row["actor"]),
        event=str(row["event"]),
        result=str(row["result"]),
        target=str(row["target"]) if row["target"] is not None else None,
        details=details if isinstance(details, dict) else {},
        correlation_id=(
            str(row["correlation_id"])
            if row["correlation_id"] is not None
            else None
        ),
    )


@router.get("/auditoria", response_model=list[AuditEventOut])
async def consultar_auditoria_organizacion(
    control: ControlDep,
    principal: PrincipalDep,
    event: str | None = Query(default=None, max_length=50),
    actor: str | None = Query(default=None, max_length=100),
    organization_id: UUID | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
) -> list[AuditEventOut]:
    if principal.organization_id is None:
        raise AuthorizationError(
            "Contexto de organización requerido",
            code="TENANT_CONTEXT_REQUIRED",
            actor=principal.login,
        )
    if (
        organization_id is not None
        and str(organization_id) != principal.organization_id
    ):
        raise AuthorizationError(
            "No puede consultar la auditoría de otra organización",
            code="CROSS_TENANT_AUDIT_DENIED",
            actor=principal.login,
        )
    rows = await list_events(
        control,
        organization_id=principal.organization_id,
        event=event,
        actor=actor,
        limit=limit,
    )
    return [_audit_event_out(row) for row in rows]
