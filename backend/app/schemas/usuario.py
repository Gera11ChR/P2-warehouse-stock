"""Contratos HTTP de Usuarios y Permisos (T18, REQ-RBAC-007/008).

Crear una cuenta exige credencial inicial (Argon2id en servidor) y permite
asignar Unidades del tenant. La edición no acepta contraseña ni secretos
TOTP: la recuperación administrativa sigue siendo exclusiva del CLI local
(REQ-AUTHN-014, E10). Ninguna respuesta devuelve credenciales.
"""

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.auth.passwords import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH


class UnitAssignmentOut(BaseModel):
    equipo_id: int
    nombre: str
    is_active: bool


class UserOut(BaseModel):
    id: str
    login: str
    display_name: str
    role: str
    active: bool
    mfa_enrolled: bool
    units: list[UnitAssignmentOut]
    grants: list[str]
    permissions: list[str]


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    login: str = Field(min_length=1, max_length=100)
    display_name: str = Field(min_length=1, max_length=150)
    role: str = Field(min_length=2, max_length=2)
    password: str = Field(
        min_length=MIN_PASSWORD_LENGTH, max_length=MAX_PASSWORD_LENGTH
    )
    active: bool = True
    unit_ids: list[int] = Field(default_factory=list, max_length=200)

    @model_validator(mode="after")
    def _check_units(self) -> "UserCreate":
        if len(set(self.unit_ids)) != len(self.unit_ids):
            raise ValueError("unit_ids duplicados")
        return self


class UserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str | None = Field(default=None, min_length=1, max_length=150)
    role: str | None = Field(default=None, min_length=2, max_length=2)
    active: bool | None = None
    unit_ids: list[int] | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def _check_al_menos_un_campo(self) -> "UserUpdate":
        if all(
            value is None
            for value in (
                self.display_name,
                self.role,
                self.active,
                self.unit_ids,
            )
        ):
            raise ValueError("Debe indicar al menos un campo a actualizar.")
        return self

    @model_validator(mode="after")
    def _check_units(self) -> "UserUpdate":
        if self.unit_ids is not None and len(set(self.unit_ids)) != len(
            self.unit_ids
        ):
            raise ValueError("unit_ids duplicados")
        return self


class RolePermissionsOut(BaseModel):
    initial: list[str]
    ceiling: list[str]
    configurable: list[str]


class AccountPermissionsOut(BaseModel):
    account_id: str
    login: str
    display_name: str
    role: str
    active: bool
    grants: list[str]
    permissions: list[str]


class PermissionsOut(BaseModel):
    roles: dict[str, RolePermissionsOut]
    accounts: list[AccountPermissionsOut]


class PermissionsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    permissions: list[str] = Field(max_length=100)


__all__ = [
    "AccountPermissionsOut",
    "PermissionsOut",
    "PermissionsUpdate",
    "RolePermissionsOut",
    "UnitAssignmentOut",
    "UserCreate",
    "UserOut",
    "UserUpdate",
]
