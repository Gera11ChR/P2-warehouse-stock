"""Administración de cuentas, roles, permisos y Unidades (T18).

Implementa REQ-RBAC-007/008/005, REQ-TENANT-005/008, REQ-RBAC-003/009 y las
reglas anti-escalada E1–E9 de `spec.md` §12.3:

* la organización de la cuenta procede únicamente del principal;
* la API no crea ni edita identidades de plataforma (PA);
* SZ/TC solo reciben permisos dentro de su techo y solo si el principal los
  posee; las celdas iniciales no son revocables;
* no hay auto-cambio ni auto-elevación;
* el último OA activo de la organización queda protegido;
* toda escritura exige elevación TOTP (aplicada por `authorize`) y deja un
  evento inmutable con valores antes/después y correlación;
* las asignaciones Unidad→cuenta viven en la base operativa del tenant y se
  vinculan por `account_id` (sin FK entre bases); el login textual solo se
  conserva para compatibilidad con integrantes heredados.
"""

from __future__ import annotations

import json
import re
from typing import Any, Iterable, Mapping
from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.passwords import hash_password
from app.auth.permissions import (
    ROLE_OA,
    ROLE_SZ,
    ROLE_TC,
    ceiling_for_role,
    effective_permissions,
    permissions_for_role,
)
from app.auth.principal import Principal
from app.control.audit import SecurityEventKind, write_security_event
from app.errors import AuthorizationError, BusinessRuleError
from app.models import Equipo, EquipoIntegrante
from app.telemetry import current_trace_id

_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
_MANAGEABLE_ROLES = frozenset({ROLE_OA, ROLE_SZ, ROLE_TC})
_CONFIGURABLE_ROLES = (ROLE_SZ, ROLE_TC)


async def _restricted_control(control: AsyncSession) -> bool:
    """Maintenance/owner callers keep their existing interface; runtime gets no DML."""
    if "restricted_account_admin" not in control.info:
        owner = (await control.execute(text(
            "SELECT current_user=pg_get_userbyid(datdba) OR "
            "(SELECT rolsuper FROM pg_roles WHERE rolname=current_user) "
            "FROM pg_database WHERE datname=current_database()"
        ))).scalar_one()
        control.info["restricted_account_admin"] = not bool(owner)
    return bool(control.info["restricted_account_admin"])


async def _runtime_write(control: AsyncSession, principal: Principal,
                         operation: str, payload: dict[str, Any]) -> str | None:
    from app.auth.account_capability import matches_session

    if not matches_session(principal.account_admin_capability, account_id=principal.account_id,
                            organization_id=principal.organization_id, session_token=principal.session_token):
        raise AuthorizationError("Administración de cuenta no autorizada",
                                 code="PERMISSION_DENIED", actor=principal.login)
    payload["correlation_id"] = current_trace_id()
    try:
        result = (await control.execute(text(
            "SELECT public.manage_organization_account(:capability,:operation,"
            "CAST(:payload AS jsonb))::text"
        ), {"capability": principal.account_admin_capability, "operation": operation,
            "payload": json.dumps(payload)})).scalar_one_or_none()
        return str(result) if result is not None else None
    except DBAPIError as exc:
        # Never expose SQL parameters (capability, hashes) through error output.
        if getattr(exc.orig, "sqlstate", None) == "42501":
            raise AuthorizationError("Administración de cuenta no autorizada",
                                     code="PERMISSION_DENIED", actor=principal.login) from None
        from app.tenancy.errors import TenantUnavailable

        raise TenantUnavailable("Administración de cuentas no disponible",
                                code="CONTROL_UNAVAILABLE") from None


def _clean_login(login: str) -> str:
    value = login.strip()
    if (
        not value
        or len(value) > 100
        or _CONTROL_CHARS.search(value)
        or any(char.isspace() for char in value)
    ):
        raise BusinessRuleError(
            "Identificador de acceso inválido",
            code="INVALID_LOGIN",
            status_code=422,
        )
    return value


def _clean_display_name(value: str) -> str:
    cleaned = value.strip()
    if not cleaned or len(cleaned) > 150:
        raise BusinessRuleError(
            "Nombre visible inválido",
            code="INVALID_DISPLAY_NAME",
            status_code=422,
        )
    return cleaned


def _account_uuid(value: str) -> UUID:
    try:
        return UUID(str(value))
    except (AttributeError, TypeError, ValueError) as exc:
        raise AuthorizationError(
            "Cuenta no encontrada",
            code="ACCOUNT_NOT_FOUND",
        ) from exc


def _configurable(role: str) -> frozenset[str]:
    return ceiling_for_role(role) - permissions_for_role(role)


def configurable_permissions() -> dict[str, list[str]]:
    return {
        role: sorted(_configurable(role)) for role in _CONFIGURABLE_ROLES
    }


def _serialize(
    row: Any,
    *,
    units: list[Mapping[str, Any]] | None = None,
    grants: Iterable[str] = (),
) -> dict[str, Any]:
    role = str(row["role"])
    grant_set = frozenset(grants) if role in _CONFIGURABLE_ROLES else frozenset()
    return {
        "id": str(row["id"]),
        "login": str(row["login"]),
        "display_name": str(row["display_name"]),
        "role": role,
        "active": bool(row["active"]),
        "mfa_enrolled": bool(row["mfa_enrolled"]),
        "units": [
            {
                "equipo_id": int(unit["equipo_id"]),
                "nombre": str(unit["nombre"]),
                "is_active": bool(unit["is_active"]),
            }
            for unit in (units or [])
        ],
        "grants": sorted(grant_set),
        "permissions": sorted(effective_permissions(role, grant_set)),
    }


async def _load_account(
    control: AsyncSession,
    *,
    account_id: str,
    organization_id: str,
) -> Any:
    row = (
        await control.execute(
            text(
                "SELECT id::text, login, display_name, role, "
                "organization_id::text, active, "
                "totp_secret_enc IS NOT NULL AS mfa_enrolled "
                "FROM accounts WHERE id = :account_id"
            ),
            {"account_id": account_id},
        )
    ).mappings().one_or_none()
    if row is None:
        raise AuthorizationError(
            "Cuenta no encontrada",
            code="ACCOUNT_NOT_FOUND",
        )
    if str(row["role"]) == "PA":
        raise AuthorizationError(
            "Las identidades de plataforma no se administran desde esta API",
            code="PLATFORM_IDENTITY_PROTECTED",
        )
    if str(row["organization_id"] or "") != str(organization_id):
        raise AuthorizationError(
            "Cuenta no encontrada",
            code="ACCOUNT_NOT_FOUND",
        )
    return row


def _assert_not_self(principal: Principal, account_id: str) -> None:
    if str(principal.account_id) == str(account_id):
        raise AuthorizationError(
            "No puede modificar su propia cuenta",
            code="SELF_CHANGE_DENIED",
            actor=principal.login,
        )


def _assert_manageable_role(principal: Principal, role: str) -> None:
    if role == "PA":
        raise AuthorizationError(
            "Las identidades de plataforma solo se crean por el CLI local",
            code="PLATFORM_IDENTITY_PROTECTED",
            actor=principal.login,
        )
    if role not in _MANAGEABLE_ROLES:
        raise BusinessRuleError(
            "Rol no válido",
            code="INVALID_ROLE",
            status_code=422,
        )


async def _grants_by_account(
    control: AsyncSession, account_ids: list[str]
) -> dict[str, set[str]]:
    if not account_ids:
        return {}
    rows = (
        await control.execute(
            text(
                "SELECT account_id::text, permission "
                "FROM account_permissions "
                "WHERE account_id = ANY(CAST(:ids AS uuid[]))"
            ),
            {"ids": account_ids},
        )
    ).all()
    grants: dict[str, set[str]] = {account_id: set() for account_id in account_ids}
    for account_id, permission in rows:
        grants.setdefault(str(account_id), set()).add(str(permission))
    return grants


async def _units_by_account(
    tenant: AsyncSession, account_ids: list[str]
) -> dict[str, list[Mapping[str, Any]]]:
    if not account_ids:
        return {}
    uuids = [_account_uuid(account_id) for account_id in account_ids]
    rows = (
        await tenant.execute(
            select(
                EquipoIntegrante.account_id,
                Equipo.equipo_id,
                Equipo.nombre,
                Equipo.is_active,
            )
            .join(Equipo, Equipo.equipo_id == EquipoIntegrante.equipo_id)
            .where(EquipoIntegrante.account_id.in_(uuids))
            .order_by(Equipo.nombre.asc(), Equipo.equipo_id.asc())
        )
    ).all()
    units: dict[str, list[Mapping[str, Any]]] = {
        account_id: [] for account_id in account_ids
    }
    for account_id, equipo_id, nombre, is_active in rows:
        units.setdefault(str(account_id), []).append(
            {
                "equipo_id": int(equipo_id),
                "nombre": str(nombre),
                "is_active": bool(is_active),
            }
        )
    return units


async def _replace_units(
    tenant: AsyncSession,
    *,
    account_id: str,
    login: str,
    unit_ids: list[int],
) -> list[int]:
    """Reemplaza las Unidades asignadas por `account_id` en el tenant.

    Las filas heredadas sin `account_id` cuyo `usuario` coincide con el
    login se adoptan en lugar de duplicarse; el resto de filas heredadas no
    se toca. Valida que cada Unidad exista y esté activa antes de escribir.
    """
    account_uuid = _account_uuid(account_id)
    desired = sorted({int(unit_id) for unit_id in unit_ids})

    if desired:
        rows = (
            await tenant.execute(
                select(Equipo.equipo_id, Equipo.is_active).where(
                    Equipo.equipo_id.in_(desired)
                )
            )
        ).all()
        by_id = {int(equipo_id): bool(active) for equipo_id, active in rows}
        missing = [unit_id for unit_id in desired if not by_id.get(unit_id)]
        if missing:
            raise BusinessRuleError(
                "Unidad no encontrada o inactiva",
                code="UNIT_NOT_FOUND",
                status_code=404,
                coordinates=[
                    {"equipo_id": unit_id} for unit_id in missing
                ],
            )

    existing = (
        await tenant.execute(
            select(EquipoIntegrante).where(
                EquipoIntegrante.account_id == account_uuid
            )
        )
    ).scalars().all()
    existing_by_unit = {
        int(integrante.equipo_id): integrante for integrante in existing
    }

    for unit_id in desired:
        current = existing_by_unit.get(unit_id)
        if current is not None:
            continue
        legacy = (
            await tenant.execute(
                select(EquipoIntegrante)
                .where(
                    EquipoIntegrante.equipo_id == unit_id,
                    func.lower(EquipoIntegrante.usuario) == login.lower(),
                )
                .limit(1)
            )
        ).scalar_one_or_none()
        if legacy is not None and legacy.account_id is None:
            legacy.account_id = account_uuid
            continue
        if legacy is not None and legacy.account_id != account_uuid:
            raise BusinessRuleError(
                "La Unidad ya está asignada a otra cuenta",
                code="UNIT_ASSIGNMENT_CONFLICT",
                status_code=409,
                coordinates=[{"equipo_id": unit_id}],
            )
        tenant.add(
            EquipoIntegrante(
                equipo_id=unit_id,
                usuario=login,
                account_id=account_uuid,
            )
        )

    for unit_id, integrante in existing_by_unit.items():
        if unit_id not in desired:
            await tenant.delete(integrante)
    await tenant.flush()
    return desired


async def _audit_identity(
    control: AsyncSession,
    *,
    principal: Principal,
    target: str,
    result: str,
    details: Mapping[str, Any],
) -> None:
    await write_security_event(
        control,
        event=SecurityEventKind.IDENTITY,
        actor=principal.login,
        result=result,
        organization_id=principal.organization_id,
        target=target,
        details=details,
    )


async def _audit_permission(
    control: AsyncSession,
    *,
    principal: Principal,
    target: str,
    result: str,
    details: Mapping[str, Any],
) -> None:
    await write_security_event(
        control,
        event=SecurityEventKind.PERMISSION,
        actor=principal.login,
        result=result,
        organization_id=principal.organization_id,
        target=target,
        details=details,
    )


def _before_after(
    row: Any,
    *,
    units: list[int],
    grants: Iterable[str] = (),
) -> dict[str, Any]:
    role = str(row["role"])
    grant_set = frozenset(grants) if role in _CONFIGURABLE_ROLES else frozenset()
    return {
        "login": str(row["login"]),
        "display_name": str(row["display_name"]),
        "role": role,
        "active": bool(row["active"]),
        "unit_ids": sorted(units),
        "grants": sorted(grant_set),
        "permissions": sorted(effective_permissions(role, grant_set)),
    }


async def list_users(
    control: AsyncSession,
    tenant: AsyncSession,
    principal: Principal,
) -> list[dict[str, Any]]:
    if not principal.organization_id:
        raise AuthorizationError(
            "Contexto de organización requerido",
            code="TENANT_CONTEXT_REQUIRED",
            actor=principal.login,
        )
    rows = (
        await control.execute(
            text(
                "SELECT id::text, login, display_name, role, active, "
                "totp_secret_enc IS NOT NULL AS mfa_enrolled "
                "FROM accounts WHERE organization_id = :organization_id "
                "ORDER BY login"
            ),
            {"organization_id": principal.organization_id},
        )
    ).mappings().all()
    account_ids = [str(row["id"]) for row in rows]
    grants = await _grants_by_account(control, account_ids)
    units = await _units_by_account(tenant, account_ids)
    return [
        _serialize(
            row,
            units=units.get(str(row["id"]), []),
            grants=grants.get(str(row["id"]), set()),
        )
        for row in rows
    ]


async def create_user(
    control: AsyncSession,
    tenant: AsyncSession,
    principal: Principal,
    payload: Mapping[str, Any],
) -> dict[str, Any]:
    if not principal.organization_id:
        raise AuthorizationError(
            "Contexto de organización requerido",
            code="TENANT_CONTEXT_REQUIRED",
            actor=principal.login,
        )
    login = _clean_login(str(payload["login"]))
    role = str(payload["role"])
    _assert_manageable_role(principal, role)
    display_name = _clean_display_name(str(payload["display_name"]))
    try:
        password_hash = hash_password(str(payload["password"]))
    except ValueError as exc:
        raise BusinessRuleError(
            str(exc),
            code="INVALID_PASSWORD",
            status_code=422,
        ) from exc

    restricted = await _restricted_control(control)
    if restricted:
        inserted = await _runtime_write(control, principal, "create", {
            "login": login, "display_name": display_name, "role": role,
            "active": bool(payload.get("active", True)), "password_hash": password_hash,
            "unit_ids": list(payload.get("unit_ids") or []),
        })
    else:
        inserted = (
            await control.execute(
                text(
                    "INSERT INTO accounts "
                    "(login, display_name, role, organization_id, active, "
                    "password_hash) VALUES "
                    "(:login, :display_name, :role, :organization_id, :active, "
                    ":password_hash) ON CONFLICT DO NOTHING RETURNING id::text"
                ),
                {"login": login, "display_name": display_name, "role": role,
                 "organization_id": principal.organization_id,
                 "active": bool(payload.get("active", True)), "password_hash": password_hash},
            )
        ).scalar_one_or_none()
    if inserted is None:
        await _audit_identity(
            control,
            principal=principal,
            target=login,
            result="denied",
            details={"action": "create", "reason": "login_taken"},
        )
        # La denegación se conserva aunque la operación se rechace: el
        # ledger es evidencia independiente del resultado del alta.
        await control.commit()
        raise BusinessRuleError(
            "El identificador de acceso ya existe",
            code="LOGIN_ALREADY_EXISTS",
            status_code=409,
        )

    desired_units = sorted(
        {int(unit_id) for unit_id in (payload.get("unit_ids") or [])}
    )
    row = await _load_account(
        control,
        account_id=str(inserted),
        organization_id=principal.organization_id,
    )
    if not restricted:
        await _audit_identity(
            control, principal=principal, target=str(inserted), result="success",
            details={"action": "create", "before": None,
                     "after": _before_after(row, units=desired_units)},
        )
    await _replace_units(
        tenant,
        account_id=str(inserted),
        login=login,
        unit_ids=desired_units,
    )
    grants: set[str] = set()
    units = await _units_by_account(tenant, [str(inserted)])
    if restricted and desired_units:
        await _audit_identity(control, principal=principal, target=str(inserted), result="success",
            details={"action": "unit_assignment", "before": {"unit_ids": []},
                     "after": {"unit_ids": [u["equipo_id"] for u in units.get(str(inserted), [])]}})
    return _serialize(
        row, units=units.get(str(inserted), []), grants=grants
    )


async def update_user(
    control: AsyncSession,
    tenant: AsyncSession,
    principal: Principal,
    account_id: str,
    payload: Mapping[str, Any],
) -> dict[str, Any]:
    if not principal.organization_id:
        raise AuthorizationError(
            "Contexto de organización requerido",
            code="TENANT_CONTEXT_REQUIRED",
            actor=principal.login,
        )
    _assert_not_self(principal, account_id)

    restricted = await _restricted_control(control)

    # Serializa las decisiones sobre OA de la organización para que dos
    # desactivaciones concurrentes no puedan dejar el tenant sin OA activo.
    if not restricted:
        await control.execute(
            text("SELECT id FROM accounts WHERE organization_id = :organization_id "
                 "AND role = 'OA' AND active FOR UPDATE"),
            {"organization_id": principal.organization_id},
        )
    row = await _load_account(
        control,
        account_id=account_id,
        organization_id=principal.organization_id,
    )
    _assert_manageable_role(principal, str(row["role"]))

    new_role = (
        str(payload["role"]) if payload.get("role") is not None
        else str(row["role"])
    )
    _assert_manageable_role(principal, new_role)
    new_active = (
        bool(payload["active"])
        if payload.get("active") is not None
        else bool(row["active"])
    )
    new_display_name = (
        _clean_display_name(str(payload["display_name"]))
        if payload.get("display_name") is not None
        else str(row["display_name"])
    )

    if (
        str(row["role"]) == ROLE_OA
        and bool(row["active"])
        and (new_role != ROLE_OA or not new_active)
    ):
        active_oas = (
            await control.execute(
                text(
                    "SELECT count(*) FROM accounts "
                    "WHERE organization_id = :organization_id "
                    "AND role = 'OA' AND active AND id <> :account_id"
                ),
                {
                    "organization_id": principal.organization_id,
                    "account_id": account_id,
                },
            )
        ).scalar_one()
        if int(active_oas) == 0:
            raise AuthorizationError(
                "No se puede desactivar o degradar al último OA activo",
                code="LAST_OA_PROTECTED",
                actor=principal.login,
            )

    old_grants = (await _grants_by_account(control, [account_id])).get(
        account_id, set()
    )
    old_units = await _units_by_account(tenant, [account_id])
    before = _before_after(
        row,
        units=[
            unit["equipo_id"]
            for unit in old_units.get(account_id, [])
        ],
        grants=old_grants,
    )

    if restricted:
        await _runtime_write(control, principal, "update", {
            "account_id": account_id, "display_name": new_display_name,
            "role": new_role, "active": new_active,
            "unit_ids": list(payload["unit_ids"]) if payload.get("unit_ids") is not None
                        else [u["equipo_id"] for u in old_units.get(account_id, [])],
        })
    else:
        await control.execute(
            text("UPDATE accounts SET display_name = :display_name, role = :role, "
                 "active = :active, updated_at = now() WHERE id = :account_id"),
            {"display_name": new_display_name, "role": new_role,
             "active": new_active, "account_id": account_id},
        )

    # Los grants configurables solo existen para SZ/TC y nunca por encima
    # de su techo; un cambio de rol elimina los que dejan de ser válidos.
    removed_grants: set[str] = set()
    if new_role == ROLE_OA:
        removed_grants = set(old_grants)
        if not restricted:
            await control.execute(
                text("DELETE FROM account_permissions WHERE account_id = :id"),
                {"id": account_id},
            )
    elif new_role in _CONFIGURABLE_ROLES:
        allowed = _configurable(new_role)
        removed_grants = set(old_grants) - allowed
        if removed_grants and not restricted:
            await control.execute(
                text(
                    "DELETE FROM account_permissions "
                    "WHERE account_id = :id AND permission = ANY(:perms)"
                ),
                {"id": account_id, "perms": sorted(removed_grants)},
            )

    if bool(row["active"]) and not new_active and not restricted:
        from app.auth.sessions import revoke_account_sessions

        await revoke_account_sessions(
            control,
            account_id,
            actor=principal.login,
            reason="deactivated",
        )

    updated = await _load_account(
        control,
        account_id=account_id,
        organization_id=principal.organization_id,
    )
    grants = (await _grants_by_account(control, [account_id])).get(
        account_id, set()
    )
    desired_units = (
        sorted({int(unit_id) for unit_id in payload["unit_ids"]})
        if payload.get("unit_ids") is not None
        else [
            unit["equipo_id"]
            for unit in old_units.get(account_id, [])
        ]
    )
    details: dict[str, Any] = {
        "action": "update",
        "before": before,
        "after": _before_after(
            updated,
            units=desired_units,
            grants=grants,
        ),
    }
    if removed_grants:
        details["removed_grants"] = sorted(removed_grants)
    if bool(row["active"]) and not new_active:
        details["sessions_revoked"] = True
    if not restricted:
        await _audit_identity(control, principal=principal, target=account_id,
                              result="success", details=details)

    if payload.get("unit_ids") is not None:
        await _replace_units(
            tenant,
            account_id=account_id,
            login=str(row["login"]),
            unit_ids=desired_units,
        )
    units = await _units_by_account(tenant, [account_id])
    if restricted and payload.get("unit_ids") is not None:
        previous_units = sorted(int(u["equipo_id"]) for u in old_units.get(account_id, []))
        actual_units = sorted(int(u["equipo_id"]) for u in units.get(account_id, []))
        if previous_units != actual_units:
            await _audit_identity(control, principal=principal, target=account_id, result="success",
                details={"action": "unit_assignment", "before": {"unit_ids": previous_units},
                         "after": {"unit_ids": actual_units}})
    return _serialize(
        updated, units=units.get(account_id, []), grants=grants
    )


async def list_permissions(
    control: AsyncSession,
    principal: Principal,
) -> dict[str, Any]:
    if not principal.organization_id:
        raise AuthorizationError(
            "Contexto de organización requerido",
            code="TENANT_CONTEXT_REQUIRED",
            actor=principal.login,
        )
    roles = {
        role: {
            "initial": sorted(permissions_for_role(role)),
            "ceiling": sorted(ceiling_for_role(role)),
            "configurable": sorted(_configurable(role)),
        }
        for role in _CONFIGURABLE_ROLES
    }
    rows = (
        await control.execute(
            text(
                "SELECT id::text, login, display_name, role, active "
                "FROM accounts WHERE organization_id = :organization_id "
                "AND role IN ('SZ', 'TC') ORDER BY login"
            ),
            {"organization_id": principal.organization_id},
        )
    ).mappings().all()
    account_ids = [str(row["id"]) for row in rows]
    grants = await _grants_by_account(control, account_ids)
    accounts = []
    for row in rows:
        grant_set = grants.get(str(row["id"]), set())
        accounts.append(
            {
                "account_id": str(row["id"]),
                "login": str(row["login"]),
                "display_name": str(row["display_name"]),
                "role": str(row["role"]),
                "active": bool(row["active"]),
                "grants": sorted(grant_set),
                "permissions": sorted(
                    effective_permissions(str(row["role"]), grant_set)
                ),
            }
        )
    return {"roles": roles, "accounts": accounts}


async def replace_permissions(
    control: AsyncSession,
    principal: Principal,
    account_id: str,
    permissions: Iterable[str],
) -> dict[str, Any]:
    if not principal.organization_id:
        raise AuthorizationError(
            "Contexto de organización requerido",
            code="TENANT_CONTEXT_REQUIRED",
            actor=principal.login,
        )
    _assert_not_self(principal, account_id)
    row = await _load_account(
        control,
        account_id=account_id,
        organization_id=principal.organization_id,
    )
    role = str(row["role"])
    if role not in _CONFIGURABLE_ROLES:
        raise AuthorizationError(
            "Los conjuntos PA y OA son fijos",
            code="FIXED_ROLE_PERMISSIONS",
            actor=principal.login,
        )

    requested = frozenset(str(item) for item in permissions)
    configurable = _configurable(role)
    outside_ceiling = requested - configurable
    if outside_ceiling:
        raise AuthorizationError(
            "Permiso fuera del techo configurable del rol",
            code="PERMISSION_OUTSIDE_CEILING",
            actor=principal.login,
            required_scope=sorted(outside_ceiling),
        )
    not_held = requested - principal.permissions
    if not_held:
        raise AuthorizationError(
            "No puede otorgar permisos que no posee",
            code="PERMISSION_NOT_HELD",
            actor=principal.login,
            required_scope=sorted(not_held),
        )

    old_grants = (await _grants_by_account(control, [account_id])).get(
        account_id, set()
    )
    before = {
        "role": role,
        "grants": sorted(old_grants),
        "permissions": sorted(effective_permissions(role, old_grants)),
    }
    restricted = await _restricted_control(control)
    if restricted:
        await _runtime_write(control, principal, "permissions", {
            "account_id": account_id, "permissions": sorted(requested)})
    else:
        await control.execute(text("DELETE FROM account_permissions WHERE account_id = :id"),
                              {"id": account_id})
        for permission in sorted(requested):
            await control.execute(text(
                "INSERT INTO account_permissions (account_id, permission) VALUES (:id, :permission)"
            ), {"id": account_id, "permission": permission})
    after = {
        "role": role,
        "grants": sorted(requested),
        "permissions": sorted(effective_permissions(role, requested)),
    }
    if not restricted:
        await _audit_permission(
            control, principal=principal, target=account_id, result="success",
            details={"action": "replace", "account_login": str(row["login"]),
                     "before": before, "after": after, "changed": before != after},
        )
    return {
        "account_id": account_id,
        "login": str(row["login"]),
        "display_name": str(row["display_name"]),
        "role": role,
        "active": bool(row["active"]),
        "grants": after["grants"],
        "permissions": after["permissions"],
    }
