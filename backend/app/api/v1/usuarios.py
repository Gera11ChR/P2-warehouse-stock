"""API de Usuarios (T18, REQ-RBAC-007/005/009, REQ-TENANT-005/008).

Listar, crear y editar cuentas operativas de la propia organización. La
organización y el rol nunca se aceptan como selectores libres: el alta usa
la organización del principal y la edición valida pertenencia, reglas E1–E9
y elevación TOTP (aplicada por `authorize`). Las asignaciones de Unidad se
escriben en la base del tenant por `account_id`.
"""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.administration import create_user, list_users, update_user
from app.auth.principal import Principal, get_principal
from app.control.engine import get_control_session
from app.db import get_session
from app.schemas.usuario import UserCreate, UserOut, UserUpdate

router = APIRouter(prefix="/usuarios", tags=["usuarios"])

ControlDep = Annotated[AsyncSession, Depends(get_control_session)]
TenantDep = Annotated[AsyncSession, Depends(get_session)]
PrincipalDep = Annotated[Principal, Depends(get_principal)]


@router.get("", response_model=list[UserOut])
async def listar_usuarios(
    control: ControlDep,
    tenant: TenantDep,
    principal: PrincipalDep,
) -> list[dict]:
    return await list_users(control, tenant, principal)


@router.post("", response_model=UserOut, status_code=201)
async def crear_usuario(
    payload: UserCreate,
    control: ControlDep,
    tenant: TenantDep,
    principal: PrincipalDep,
) -> dict:
    async with control.begin(), tenant.begin():
        return await create_user(
            control, tenant, principal, payload.model_dump()
        )


@router.patch("/{account_id}", response_model=UserOut)
async def editar_usuario(
    account_id: str,
    payload: UserUpdate,
    control: ControlDep,
    tenant: TenantDep,
    principal: PrincipalDep,
) -> dict:
    async with control.begin(), tenant.begin():
        return await update_user(
            control,
            tenant,
            principal,
            account_id,
            payload.model_dump(exclude_unset=True),
        )
