"""Contratos HTTP de autenticación (plan S01 §4)."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    login: str = Field(min_length=1, max_length=150)
    password: str = Field(min_length=1, max_length=128)
    persistent: bool = False


class TotpVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=16)


class AccountOut(BaseModel):
    id: str
    login: str
    display_name: str


class OrganizationOut(BaseModel):
    id: str
    slug: str
    display_name: str


class AuthResponse(BaseModel):
    account: AccountOut
    role: str
    organization: OrganizationOut | None
    permissions: list[str]
    csrf_token: str
    mfa_enrolled: bool


class MeResponse(AuthResponse):
    elevated_until: datetime | None


class TotpVerifyResponse(BaseModel):
    elevated_until: datetime
    ttl_seconds: int
