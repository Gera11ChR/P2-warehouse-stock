"""API del panel de plataforma (T19).

Implementa REQ-PROV-001 (solo el Administrador de Plataforma solicita el
aprovisionamiento, con MFA), REQ-PROV-010 (la solicitud se ejecuta por el
runner compartido sobre el mismo servicio que el CLI), REQ-RBAC-009.3
(auditoría central autorizada) y REQ-RBAC-012 (la plataforma no accede a
datos operativos ni abre sesiones de tenant).

El proceso web inserta/consulta solicitudes y, en T21A, cambia únicamente
estado/timestamp de organizaciones; nunca ejecuta el aprovisionamiento ni
maneja credenciales privilegiadas.
"""

from __future__ import annotations

import json
from typing import Annotated, Any, Mapping
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.principal import Principal, get_principal
from app.control.audit import SecurityEventKind, write_security_event
from app.control.engine import get_control_session
from app.control.organizations import change_organization_state
from app.control.queries import list_events
from app.errors import BusinessRuleError
from app.provisioning.service import (
    ProvisioningError,
    TenantProvisioningRequest,
    validate_provisioning_request,
)
from app.schemas.plataforma import (
    AuditEventOut,
    OrganizationDetailOut,
    OrganizationSummaryOut,
    OrganizationStateChange,
    PlatformOrganizationsOut,
    ProvisioningRequestCreate,
    ProvisioningRequestOut,
)
from app.telemetry import emit_log
from app.tenancy.errors import TenantUnavailable
from app.tenancy.resolver import TenantResolver, get_tenant_resolver

router = APIRouter(prefix="/plataforma", tags=["plataforma"])

ControlDep = Annotated[AsyncSession, Depends(get_control_session)]
PrincipalDep = Annotated[Principal, Depends(get_principal)]
ResolverDep = Annotated[TenantResolver, Depends(get_tenant_resolver)]

_ORGANIZATION_COLUMNS = (
    "id::text, slug, display_name, state, failed_step, "
    "created_at, updated_at"
)
_REQUEST_COLUMNS = (
    "id::text, slug, display_name, first_oa_login, first_oa_name, "
    "requested_by, status, result, created_at, updated_at"
)


def _parse_result(value: Any) -> dict[str, Any] | None:
    if value is None:
        return None
    if isinstance(value, dict):
        return value
    try:
        parsed = json.loads(str(value))
    except (TypeError, ValueError):
        return {"raw": str(value)}
    return parsed if isinstance(parsed, dict) else {"raw": parsed}


def _organization_out(row: Any) -> OrganizationSummaryOut:
    return OrganizationSummaryOut(
        id=str(row["id"]),
        slug=str(row["slug"]),
        display_name=str(row["display_name"]),
        state=str(row["state"]),
        failed_step=(
            str(row["failed_step"])
            if row["failed_step"] is not None
            else None
        ),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _request_out(row: Any) -> ProvisioningRequestOut:
    return ProvisioningRequestOut(
        id=str(row["id"]),
        slug=str(row["slug"]),
        display_name=str(row["display_name"]),
        first_oa_login=str(row["first_oa_login"]),
        first_oa_name=str(row["first_oa_name"]),
        requested_by=str(row["requested_by"]),
        status=str(row["status"]),
        result=_parse_result(row["result"]),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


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


def _organization_uuid(value: str) -> UUID:
    try:
        return UUID(str(value))
    except (AttributeError, TypeError, ValueError) as exc:
        raise BusinessRuleError(
            "Organización no encontrada",
            code="ORGANIZATION_NOT_FOUND",
            status_code=404,
        ) from exc


@router.get("/organizaciones", response_model=PlatformOrganizationsOut)
async def listar_organizaciones(
    control: ControlDep,
    principal: PrincipalDep,
) -> dict[str, Any]:
    organizations = (
        await control.execute(
            text(
                f"SELECT {_ORGANIZATION_COLUMNS} FROM organizations "
                "ORDER BY created_at, id"
            )
        )
    ).mappings().all()
    requests = (
        await control.execute(
            text(
                f"SELECT {_REQUEST_COLUMNS} FROM provisioning_requests "
                "ORDER BY created_at DESC, id DESC"
            )
        )
    ).mappings().all()
    return {
        "organizations": [
            _organization_out(row) for row in organizations
        ],
        "requests": [_request_out(row) for row in requests],
    }


@router.post(
    "/organizaciones",
    response_model=ProvisioningRequestOut,
    status_code=202,
)
async def solicitar_organizacion(
    payload: ProvisioningRequestCreate,
    control: ControlDep,
    principal: PrincipalDep,
) -> ProvisioningRequestOut:
    request = TenantProvisioningRequest(
        slug=payload.slug,
        display_name=payload.display_name,
        first_oa_login=payload.first_oa_login,
        first_oa_name=payload.first_oa_name,
        requested_by=principal.login,
    )
    try:
        validate_provisioning_request(request)
    except ProvisioningError as exc:
        raise BusinessRuleError(
            str(exc),
            code="INVALID_PROVISIONING_REQUEST",
            status_code=422,
        ) from exc

    async with control.begin():
        await control.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:key))"),
            {"key": f"p2:provisioning:{request.slug}"},
        )
        existing = (
            await control.execute(
                text(
                    "SELECT state FROM organizations WHERE slug = :slug"
                ),
                {"slug": request.slug},
            )
        ).mappings().one_or_none()
        if existing is not None and str(existing["state"]) != "FAILED":
            raise BusinessRuleError(
                "La organización ya está registrada",
                code="ORGANIZATION_ALREADY_EXISTS",
                status_code=409,
            )
        pending = (
            await control.execute(
                text(
                    "SELECT 1 FROM provisioning_requests "
                    "WHERE slug = :slug "
                    "AND status IN ('PENDING', 'RUNNING') LIMIT 1"
                ),
                {"slug": request.slug},
            )
        ).first()
        if pending is not None:
            raise BusinessRuleError(
                "Ya existe una solicitud de aprovisionamiento en curso",
                code="PROVISIONING_REQUEST_PENDING",
                status_code=409,
            )
        row = (
            await control.execute(
                text(
                    "INSERT INTO provisioning_requests "
                    "(slug, display_name, first_oa_login, first_oa_name, "
                    "requested_by, status) "
                    "VALUES (:slug, :display_name, :first_oa_login, "
                    ":first_oa_name, :requested_by, 'PENDING') "
                    f"RETURNING {_REQUEST_COLUMNS}"
                ),
                {
                    "slug": request.slug,
                    "display_name": request.display_name,
                    "first_oa_login": request.first_oa_login,
                    "first_oa_name": request.first_oa_name,
                    "requested_by": request.requested_by,
                },
            )
        ).mappings().one()
        await write_security_event(
            control,
            event=SecurityEventKind.PROVISIONING,
            actor=principal.login,
            result="requested",
            target=request.slug,
            details={
                "action": "request",
                "request_id": str(row["id"]),
            },
        )
    return _request_out(row)


@router.get(
    "/organizaciones/{organizacion_id}",
    response_model=OrganizationDetailOut,
)
async def consultar_organizacion(
    organizacion_id: str,
    control: ControlDep,
    principal: PrincipalDep,
) -> dict[str, Any]:
    _organization_uuid(organizacion_id)
    organization = (
        await control.execute(
            text(
                f"SELECT {_ORGANIZATION_COLUMNS} FROM organizations "
                "WHERE id = :organizacion_id"
            ),
            {"organizacion_id": organizacion_id},
        )
    ).mappings().one_or_none()
    if organization is None:
        raise BusinessRuleError(
            "Organización no encontrada",
            code="ORGANIZATION_NOT_FOUND",
            status_code=404,
        )
    requests = (
        await control.execute(
            text(
                f"SELECT {_REQUEST_COLUMNS} FROM provisioning_requests "
                "WHERE slug = :slug ORDER BY created_at DESC, id DESC"
            ),
            {"slug": organization["slug"]},
        )
    ).mappings().all()
    data = _organization_out(organization).model_dump()
    data["requests"] = [_request_out(row) for row in requests]
    return data


@router.patch(
    "/organizaciones/{organizacion_id}/estado",
    response_model=OrganizationSummaryOut,
)
async def cambiar_estado_organizacion(
    organizacion_id: str,
    payload: OrganizationStateChange,
    control: ControlDep,
    principal: PrincipalDep,
    resolver: ResolverDep,
) -> OrganizationSummaryOut:
    """Suspende/reactiva con PA+MFA+CSRF; solo control, sin acceso operativo."""
    row = await change_organization_state(
        control, organization_id=organizacion_id,
        target_state=payload.state, actor=principal.login,
    )
    try:
        await resolver.cache.evict(str(row["id"]))
    except Exception as exc:
        # El estado y su evidencia ya están confirmados. No fingir rollback.
        emit_log("tenant_cache_invalidation_failed", target=str(row["id"]))
        try:
            await write_security_event(
                control, event=SecurityEventKind.ORGANIZATION,
                actor=principal.login, organization_id=str(row["id"]),
                target=str(row["id"]), result="cleanup_failed",
                details={"action": "state_change_cache_cleanup", "committed_state": payload.state},
            )
            await control.commit()
        except Exception:
            await control.rollback()
            emit_log("security_audit_unavailable", target=str(row["id"]))
        raise TenantUnavailable(
            "Servicio no disponible", code="SERVICE_UNAVAILABLE",
        ) from exc
    return _organization_out(row)


@router.get("/auditoria", response_model=list[AuditEventOut])
async def consultar_auditoria_central(
    control: ControlDep,
    principal: PrincipalDep,
    event: str | None = Query(default=None, max_length=50),
    actor: str | None = Query(default=None, max_length=100),
    organization_id: UUID | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
) -> list[AuditEventOut]:
    rows = await list_events(
        control,
        organization_id=(
            str(organization_id) if organization_id is not None else None
        ),
        event=event,
        actor=actor,
        limit=limit,
    )
    return [_audit_event_out(row) for row in rows]
