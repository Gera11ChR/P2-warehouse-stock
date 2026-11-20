"""Contratos HTTP de plataforma y auditoría (T19).

El panel de plataforma solo consulta el registro de organizaciones, las
solicitudes de aprovisionamiento y el ledger central de seguridad. No
expone credenciales ni datos operativos de ningún tenant.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ProvisioningRequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: str = Field(min_length=1, max_length=49)
    display_name: str = Field(min_length=1, max_length=200)
    first_oa_login: str = Field(min_length=1, max_length=100)
    first_oa_name: str = Field(min_length=1, max_length=150)


class ProvisioningRequestOut(BaseModel):
    id: str
    slug: str
    display_name: str
    first_oa_login: str
    first_oa_name: str
    requested_by: str
    status: str
    result: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime


class OrganizationSummaryOut(BaseModel):
    id: str
    slug: str
    display_name: str
    state: str
    failed_step: str | None
    created_at: datetime
    updated_at: datetime


class OrganizationStateChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    state: Literal["ACTIVE", "SUSPENDED"]


class OrganizationDetailOut(OrganizationSummaryOut):
    requests: list[ProvisioningRequestOut]


class PlatformOrganizationsOut(BaseModel):
    organizations: list[OrganizationSummaryOut]
    requests: list[ProvisioningRequestOut]


class AuditEventOut(BaseModel):
    id: int
    at: datetime
    organization_id: str | None
    actor: str
    event: str
    result: str
    target: str | None
    details: dict[str, Any]
    correlation_id: str | None


__all__ = [
    "AuditEventOut",
    "OrganizationDetailOut",
    "OrganizationSummaryOut",
    "OrganizationStateChange",
    "PlatformOrganizationsOut",
    "ProvisioningRequestCreate",
    "ProvisioningRequestOut",
]
