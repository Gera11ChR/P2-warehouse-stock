"""API de Permisos (T18, REQ-RBAC-008).

`GET /permisos` expone la matriz configurable SZ/TC y las concesiones
vigentes de la propia organización. `PUT /permisos/{account_id}` reemplaza
solo celdas configurables cuya celda inicial es inferior al techo, exige
elevación TOTP y audita valores antes/después. Los conjuntos PA/OA son
fijos y no se editan aquí (E3).
"""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.administration import list_permissions, replace_permissions
from app.auth.principal import Principal, get_principal
from app.control.engine import get_control_session
from app.schemas.usuario import (
    AccountPermissionsOut,
    PermissionsOut,
    PermissionsUpdate,
)

router = APIRouter(prefix="/permisos", tags=["permisos"])

ControlDep = Annotated[AsyncSession, Depends(get_control_session)]
PrincipalDep = Annotated[Principal, Depends(get_principal)]


@router.get("", response_model=PermissionsOut)
async def consultar_permisos(
    control: ControlDep,
    principal: PrincipalDep,
) -> dict:
    return await list_permissions(control, principal)


@router.put("/{account_id}", response_model=AccountPermissionsOut)
async def actualizar_permisos(
    account_id: str,
    payload: PermissionsUpdate,
    control: ControlDep,
    principal: PrincipalDep,
) -> dict:
    async with control.begin():
        return await replace_permissions(
            control, principal, account_id, payload.permissions
        )
