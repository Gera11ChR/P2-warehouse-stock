"""T21 — matriz RBAC dirigida por el inventario real de rutas.

Cubre AC-P09-A..F sobre sesiones reales, CSRF, TOTP, permisos explícitos,
Unidades asignadas y aislamiento de tenant. Toda la infraestructura es
descartable (clúster T6 privado); no se usa `p2` ni `p2_test` operativos.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Iterator
from uuid import uuid4

import psycopg
import pyotp
import pytest
from cryptography.fernet import Fernet, MultiFernet
from httpx import Response
from sqlalchemy.engine import make_url

from app.auth.passwords import verify_password
from app.auth.permissions import (
    ROLE_OA,
    ROLE_PA,
    ROLE_SZ,
    ROLE_TC,
    ROUTES_REQUIRE_ALL_PERMISSIONS,
    ROUTE_MFA,
    ROUTE_PERMISSIONS,
    Permission,
    ceiling_for_role,
    effective_permissions,
    permissions_for_role,
)
from app.config import MFA_ENCRYPTION_KEYS
from app.main import app
from app.provisioning.cli import (
    CliIO,
    activate_org_admin,
    create_platform_admin,
    init_control,
    recover_admin,
)
from app.provisioning.service import (
    TenantProvisioningRequest,
    provision_tenant,
)
from tests.helpers.cluster_temporal import cluster_temporal, pg_tool
from tests.helpers.fabrica import (
    borrador_teams,
    crear_equipo,
    crear_material,
    fibra_carga_inicial,
    procesar,
)

pytestmark = pytest.mark.critical

_OK_STATUSES = {200, 201, 204, 400, 404, 409, 422}
_LEGACY_ROUTES = frozenset(
    {
        ("POST", "/api/v1/catalogo"),
        ("GET", "/api/v1/inventario/resumen-general"),
    }
)
_MISSING_ID = 987654321
# S06 spec.md, REQ-SEC-001/002: gate base y alcance general_fo por defecto.
_S06_ROUTES = {
    ("GET", "/api/v1/metricas/estado-stock"),
    ("GET", "/api/v1/metricas/cobertura"),
    ("GET", "/api/v1/metricas/valor-categoria"),
}
_GENERAL_FO = {Permission.INV_GENERAL_VER, Permission.INV_FO_VER}


@dataclass(frozen=True)
class _RoleState:
    label: str
    login: str
    role: str
    permissions: frozenset[str]


@dataclass(frozen=True)
class _World:
    org_a: str
    org_b: str
    general_id: int
    material_id: int
    unit_a: int
    unit_b: int
    foreign_unit: int
    movement_id: int
    qa_id: str
    tc_id: str
    oa_id: str
    pa_id: str
    oa2_id: str
    admin_qa: Any
    admin_qb: str


def _tenant_sql(
    url: str, query: str, params: tuple[Any, ...] = ()
) -> list[tuple[Any, ...]]:
    with psycopg.connect(url, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(query, params)
            if cur.description is not None:
                return cur.fetchall()
            return []


def _runtime_url(url: str, role: str) -> str:
    return url.replace("p2admin", role, 1)


def _native(url: str) -> str:
    return (
        make_url(url)
        .set(drivername="postgresql")
        .render_as_string(hide_password=False)
    )


def _real_path(template: str, world: _World) -> str:
    values = {
        "id_lista": world.material_id,
        "categoria_id": _MISSING_ID,
        "um_id": _MISSING_ID,
        "equipo_id": world.unit_a,
        "material_id": world.material_id,
        "seguimiento_id": _MISSING_ID,
        "folio_num": _MISSING_ID,
        "movimiento_id": world.movement_id,
        "notificacion_id": _MISSING_ID,
        "organizacion_id": world.org_a,
        "account_id": world.qa_id,
        "almacen_id": world.general_id,
    }
    return template.format(**values)


def _sample_override(
    method: str, template: str, world: _World
) -> tuple[str, dict[str, Any]]:
    path = _real_path(template, world)
    params: dict[str, Any] = {}
    if template in {
        "/api/v1/reportes/inventario",
        "/api/v1/reportes/referencia",
        "/api/v1/reportes/actividades",
    }:
        params["equipo_id"] = world.unit_a
    if method == "DELETE":
        if template.startswith("/api/v1/catalogo/"):
            path = template.format(
                categoria_id=_MISSING_ID,
                um_id=_MISSING_ID,
                id_lista=_MISSING_ID,
            )
        elif template.startswith("/api/v1/equipos/"):
            path = template.format(
                equipo_id=_MISSING_ID,
                material_id=_MISSING_ID,
            )
        elif template.startswith("/api/v1/fibra/"):
            path = template.format(material_id=_MISSING_ID)
        elif template.startswith("/api/v1/movimientos/"):
            path = template.format(movimiento_id=_MISSING_ID)
    if template.startswith("/api/v1/catalogo/categorias/"):
        path = template.format(categoria_id=_MISSING_ID)
    if template.startswith("/api/v1/catalogo/um/"):
        path = template.format(um_id=_MISSING_ID)
    if template == "/api/v1/equipos/{equipo_id}/referencia/{material_id}":
        if method in {"PATCH", "DELETE"}:
            path = template.format(
                equipo_id=world.unit_a, material_id=_MISSING_ID
            )
    if template == "/api/v1/movimientos/{movimiento_id}" and method in {
        "PATCH",
        "DELETE",
    }:
        path = template.format(movimiento_id=_MISSING_ID)
    if template == "/api/v1/plataforma/organizaciones/{organizacion_id}":
        path = template.format(organizacion_id=world.org_a)
    if template == "/api/v1/usuarios/{account_id}":
        path = template.format(account_id=world.qa_id)
    if template == "/api/v1/permisos/{account_id}":
        path = template.format(account_id=world.qa_id)
    return path, params


def _expected_code(role: str, method: str, template: str) -> str:
    if role == ROLE_PA:
        return "PERMISSION_DENIED"
    if (method, template) in _LEGACY_ROUTES:
        return "AUTHORIZATION_FAILED"
    return "PERMISSION_DENIED"


def _role_allowed(
    role: str, permissions: frozenset[str], method: str, template: str
) -> bool:
    required = ROUTE_PERMISSIONS[(method, template)]
    if (method, template) in ROUTES_REQUIRE_ALL_PERMISSIONS:
        return required <= permissions
    return bool(permissions & required)


async def _request(
    client: Any, method: str, template: str, world: _World
) -> Response:
    path, params = _sample_override(method, template, world)
    kwargs: dict[str, Any] = {"params": params} if params else {}
    if method in {"POST", "PUT", "PATCH"}:
        kwargs["json"] = {}
    return await client.request(method, path, **kwargs)


@pytest.fixture
async def rbac_world(auth_context: Any, client_factory: Any) -> _World:
    admin = client_factory("admin-qa")
    await admin.authenticate()

    sections = await admin.get("/api/v1/inventario/secciones")
    assert sections.status_code == 200, sections.text
    general = next(
        item for item in sections.json() if item["tipo"] == "GENERAL"
    )
    material = await crear_material(
        admin,
        descripcion=f"T21 material {uuid4().hex[:8]}",
        stock_inicial=100,
        seccion_id=int(general["almacen_id"]),
    )
    material_id = int(material["id_lista"])
    unit_a = int(
        (await crear_equipo(admin, nombre=f"T21 Unidad A {uuid4().hex[:8]}"))[
            "equipo_id"
        ]
    )
    unit_b = int(
        (await crear_equipo(admin, nombre=f"T21 Unidad B {uuid4().hex[:8]}"))[
            "equipo_id"
        ]
    )

    auth_context.account("sz-grants", role=ROLE_SZ)
    auth_context.grant("sz-grants", *sorted(ceiling_for_role(ROLE_SZ)))
    auth_context.account("tc-grants", role=ROLE_TC)
    auth_context.grant("tc-grants", *sorted(ceiling_for_role(ROLE_TC)))
    auth_context.account("sz-general", role=ROLE_SZ)
    auth_context.grant("sz-general", Permission.INV_GENERAL_VER)
    auth_context.account("sz-fo", role=ROLE_SZ)
    auth_context.grant("sz-fo", Permission.INV_FO_VER)
    auth_context.account("sz-both", role=ROLE_SZ)
    auth_context.grant(
        "sz-both", Permission.INV_GENERAL_VER, Permission.INV_FO_VER
    )
    auth_context.account("sz-transfer", role=ROLE_SZ)
    auth_context.grant("sz-transfer", Permission.TRANSFERENCIAS_OPERAR)
    auth_context.account("sz-consumo", role=ROLE_SZ)
    auth_context.grant("sz-consumo", Permission.CONSUMO_OPERAR)
    auth_context.account("sz-actividades", role=ROLE_SZ)
    auth_context.grant("sz-actividades", Permission.ACTIVIDADES_CREAR)
    auth_context.account("sz-general-assigned", role=ROLE_SZ)
    auth_context.grant(
        "sz-general-assigned", Permission.INV_GENERAL_VER
    )
    auth_context.account("sz-unassigned", role=ROLE_SZ)
    auth_context.grant("sz-unassigned", Permission.INV_GENERAL_VER)
    auth_context.account("sz-forged", role=ROLE_SZ)
    auth_context.account("tc-forged", role=ROLE_TC)
    auth_context.account("oa2-qa", role=ROLE_OA)
    auth_context.account("admin-qb", role=ROLE_OA, tenant="b")

    for login in (
        "qa",
        "tc-qa",
        "sz-grants",
        "tc-grants",
        "sz-transfer",
        "sz-consumo",
        "sz-actividades",
        "sz-general-assigned",
    ):
        auth_context.assign_unit(login, unit_a)

    auth_context.execute(
        "INSERT INTO account_permissions (account_id, permission) "
        "VALUES (%s, %s)",
        (
            auth_context.accounts["sz-forged"].id,
            Permission.INV_STOCK_ADMIN,
        ),
    )
    auth_context.execute(
        "INSERT INTO account_permissions (account_id, permission) "
        "VALUES (%s, %s)",
        (
            auth_context.accounts["tc-forged"].id,
            Permission.TRANSFERENCIAS_OPERAR,
        ),
    )

    movement = await borrador_teams(
        admin,
        almacen_id=int(general["almacen_id"]),
        equipo_id=unit_a,
        material_id=material_id,
        cantidad=5,
    )
    await fibra_carga_inicial(admin, material_id=material_id, cantidad=10)
    reference = await admin.post(
        f"/api/v1/equipos/{unit_a}/referencia",
        json={
            "lineas": [
                {"material_id": material_id, "cantidad_semanal": 2}
            ]
        },
    )
    assert reference.status_code == 201, reference.text

    with psycopg.connect(
        auth_context.info["tenant_b_native_url"], autocommit=True
    ) as tenant_b:
        row = tenant_b.execute(
            "INSERT INTO equipos (nombre) VALUES (%s) "
            "RETURNING equipo_id",
            (f"T21 Unidad ajena {uuid4().hex[:8]}",),
        ).fetchone()
        assert row is not None
        foreign_unit = int(row[0])

    return _World(
        org_a=auth_context.organizations["a"],
        org_b=auth_context.organizations["b"],
        general_id=int(general["almacen_id"]),
        material_id=material_id,
        unit_a=unit_a,
        unit_b=unit_b,
        foreign_unit=foreign_unit,
        movement_id=int(movement["id"]),
        qa_id=auth_context.accounts["qa"].id,
        tc_id=auth_context.accounts["tc-qa"].id,
        oa_id=auth_context.accounts["admin-qa"].id,
        pa_id=auth_context.accounts["pa-qa"].id,
        oa2_id=auth_context.accounts["oa2-qa"].id,
        admin_qa=admin,
        admin_qb=auth_context.accounts["admin-qb"].id,
    )


def _states() -> list[_RoleState]:
    return [
        _RoleState("PA", "pa-qa", ROLE_PA, permissions_for_role(ROLE_PA)),
        _RoleState("OA", "admin-qa", ROLE_OA, permissions_for_role(ROLE_OA)),
        _RoleState(
            "SZ-inicial", "qa", ROLE_SZ, permissions_for_role(ROLE_SZ)
        ),
        _RoleState(
            "TC-inicial", "tc-qa", ROLE_TC, permissions_for_role(ROLE_TC)
        ),
        _RoleState(
            "SZ-techo",
            "sz-grants",
            ROLE_SZ,
            effective_permissions(ROLE_SZ, ceiling_for_role(ROLE_SZ)),
        ),
        _RoleState(
            "TC-techo",
            "tc-grants",
            ROLE_TC,
            effective_permissions(ROLE_TC, ceiling_for_role(ROLE_TC)),
        ),
    ]


def test_REQ_RBAC_006_route_inventory_is_explicit() -> None:
    spec = app.openapi()
    reales: set[tuple[str, str]] = set()
    for path, operations in spec["paths"].items():
        for method in operations:
            upper = method.upper()
            if upper in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
                reales.add((upper, path))
    assert reales - {
        ("POST", "/api/v1/auth/login"),
        ("GET", "/api/v1/health"),
        ("GET", "/api/v1/auth/me"),
        ("POST", "/api/v1/auth/logout"),
        ("POST", "/api/v1/auth/totp/verify"),
    } == set(ROUTE_PERMISSIONS)
    assert len(ROUTE_PERMISSIONS) >= 41
    assert {route for route in reales if route[1].startswith("/api/v1/metricas/")} == _S06_ROUTES
    for route in _S06_ROUTES:
        assert ROUTE_PERMISSIONS[route] == {Permission.METRICAS_VER}
        assert route not in ROUTE_MFA
        assert route not in ROUTES_REQUIRE_ALL_PERMISSIONS


@pytest.mark.parametrize(
    ("method", "template"),
    sorted(ROUTE_PERMISSIONS),
    ids=[f"{m} {p}" for m, p in sorted(ROUTE_PERMISSIONS)],
)
async def test_REQ_RBAC_002_AC_P09_A_role_route_matrix(
    rbac_world: _World,
    client_factory: Any,
    tenant_access_spy: Any,
    method: str,
    template: str,
) -> None:
    for state in _states():
        client = rbac_world.admin_qa if state.role == ROLE_OA else client_factory(state.login)
        allowed = _role_allowed(
            state.role, state.permissions, method, template
        )
        if allowed:
            if (method, template) in ROUTE_MFA:
                await client.authenticate()
                client.expire_elevation()
                denied = await _request(
                    client, method, template, rbac_world
                )
                assert denied.status_code == 403, (
                    state.label,
                    method,
                    template,
                    denied.text,
                )
                assert denied.json()["error"]["code"] == "MFA_REQUIRED"
                await client.elevate()
            response = await _request(client, method, template, rbac_world)
            if (method, template) in _S06_ROUTES:
                expected = 200 if _GENERAL_FO <= state.permissions else 403
                assert response.status_code == expected, (state.label, template, response.text)
                continue
            assert response.status_code in _OK_STATUSES, (
                state.label,
                method,
                template,
                response.status_code,
                response.text,
            )
            continue

        before = int(tenant_access_spy.checkouts)
        response = await _request(client, method, template, rbac_world)
        assert response.status_code == 403, (
            state.label,
            method,
            template,
            response.text,
        )
        error = response.json()["error"]
        assert error["code"] == _expected_code(
            state.role, method, template
        ), (state.label, method, template, error)
        assert error["actor"] == state.login
        if state.role == ROLE_PA:
            assert int(tenant_access_spy.checkouts) == before


async def test_REQ_RBAC_004_AC_P09_A_unit_scope_and_read_grants(
    rbac_world: _World, client_factory: Any
) -> None:
    for login in ("qa", "tc-qa"):
        client = client_factory(login)
        assert (
            await client.get(f"/api/v1/equipos/{rbac_world.unit_a}")
        ).status_code == 200
        denied = await client.get(f"/api/v1/equipos/{rbac_world.unit_b}")
        assert denied.status_code == 403
        assert denied.json()["error"]["code"] == "AUTHORIZATION_FAILED"
        for path in (
            f"/api/v1/equipos/{rbac_world.unit_b}/inventario",
            f"/api/v1/equipos/{rbac_world.unit_b}/referencia",
            f"/api/v1/equipos/{rbac_world.unit_b}/actividades",
            f"/api/v1/equipos/{rbac_world.unit_b}/seguimientos",
            f"/api/v1/reportes/inventario?equipo_id={rbac_world.unit_b}",
            f"/api/v1/reportes/referencia?equipo_id={rbac_world.unit_b}",
            f"/api/v1/reportes/actividades?equipo_id={rbac_world.unit_b}",
        ):
            denied = await client.get(path)
            assert denied.status_code == 403, (login, path, denied.text)
            assert (
                denied.json()["error"]["code"] == "AUTHORIZATION_FAILED"
            )
        unidades = await client.get("/api/v1/equipos")
        assert unidades.status_code == 200
        visibles = {item["equipo_id"] for item in unidades.json()}
        assert rbac_world.unit_a in visibles
        assert rbac_world.unit_b not in visibles

    general = client_factory("sz-general")
    assert (await general.get("/api/v1/inventario/secciones")).status_code == 200
    assert (await general.get("/api/v1/fibra")).status_code == 403
    summary = await general.get("/api/v1/inventario/resumen-general")
    assert summary.status_code == 403
    assert summary.json()["error"]["code"] == "AUTHORIZATION_FAILED"
    unidades = await general.get("/api/v1/equipos")
    assert unidades.status_code == 200
    assert unidades.json() == []
    denied = await general.get(f"/api/v1/equipos/{rbac_world.unit_a}")
    assert denied.status_code == 403

    fo = client_factory("sz-fo")
    assert (await fo.get("/api/v1/fibra")).status_code == 200
    assert (await fo.get("/api/v1/inventario/secciones")).status_code == 403
    summary = await fo.get("/api/v1/inventario/resumen-general")
    assert summary.status_code == 403
    assert summary.json()["error"]["code"] == "AUTHORIZATION_FAILED"

    both = client_factory("sz-both")
    assert (await both.get("/api/v1/fibra")).status_code == 200
    assert (await both.get("/api/v1/inventario/secciones")).status_code == 200
    assert (
        await both.get("/api/v1/inventario/resumen-general")
    ).status_code == 200

    unassigned = client_factory("sz-unassigned")
    assert (await unassigned.get("/api/v1/inventario/secciones")).status_code == 200
    unidades = await unassigned.get("/api/v1/equipos")
    assert unidades.status_code == 200
    assert unidades.json() == []
    denied = await unassigned.get(f"/api/v1/equipos/{rbac_world.unit_a}")
    assert denied.status_code == 403

    transfer_only = client_factory("sz-transfer")
    assert (await transfer_only.get("/api/v1/fibra")).status_code == 403
    assert (
        await transfer_only.get("/api/v1/inventario/secciones")
    ).status_code == 403
    assert (
        await transfer_only.get("/api/v1/inventario/resumen-general")
    ).status_code == 403
    assert (
        await transfer_only.get("/api/v1/inventario/secciones/transferibles")
    ).status_code == 200

    tc = client_factory("tc-grants")
    assert (await tc.get("/api/v1/fibra")).status_code == 200
    assert (await tc.get("/api/v1/inventario/secciones")).status_code == 200
    assert (
        await tc.get("/api/v1/inventario/resumen-general")
    ).status_code == 200
    denied = await tc.post("/api/v1/movimientos", json={})
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "PERMISSION_DENIED"

    forged = client_factory("sz-forged")
    denied = await forged.post("/api/v1/ajustes/carga-inicial", json={})
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "PERMISSION_DENIED"

    forged_tc = client_factory("tc-forged")
    denied = await forged_tc.post("/api/v1/movimientos", json={})
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "PERMISSION_DENIED"

    assigned_general = client_factory("sz-general-assigned")
    unidades = await assigned_general.get("/api/v1/equipos")
    assert {item["equipo_id"] for item in unidades.json()} == {
        rbac_world.unit_a
    }
    denied = await assigned_general.get(
        f"/api/v1/equipos/{rbac_world.unit_b}"
    )
    assert denied.status_code == 403

    consumo = client_factory("sz-consumo")
    denied = await consumo.post(
        f"/api/v1/equipos/{rbac_world.unit_a}/consumos", json={}
    )
    assert denied.status_code == 422, denied.text

    actividades = client_factory("sz-actividades")
    denied = await actividades.post(
        f"/api/v1/equipos/{rbac_world.unit_a}/actividades", json={}
    )
    assert denied.status_code == 422, denied.text


async def test_REQ_RBAC_004_AC_P09_A_another_tenant_is_not_reachable(
    rbac_world: _World,
    client_factory: Any,
    auth_context: Any,
) -> None:
    oa = client_factory("admin-qa")
    denied = await oa.get(f"/api/v1/equipos/{rbac_world.foreign_unit}")
    assert denied.status_code == 404
    for path in (
        f"/api/v1/equipos/{rbac_world.foreign_unit}/inventario",
        f"/api/v1/equipos/{rbac_world.foreign_unit}/referencia",
        f"/api/v1/equipos/{rbac_world.foreign_unit}/actividades",
        f"/api/v1/equipos/{rbac_world.foreign_unit}/seguimientos",
        f"/api/v1/reportes/inventario?equipo_id={rbac_world.foreign_unit}",
        f"/api/v1/reportes/referencia?equipo_id={rbac_world.foreign_unit}",
    ):
        denied = await oa.get(path)
        assert denied.status_code == 404, (path, denied.text)
    foreign_activities = await oa.get(
        f"/api/v1/reportes/actividades?equipo_id={rbac_world.foreign_unit}"
    )
    assert foreign_activities.status_code == 200
    assert foreign_activities.json()["items"] == []

    sz = client_factory("qa")
    denied = await sz.get(f"/api/v1/equipos/{rbac_world.foreign_unit}")
    assert denied.status_code == 404

    rows = _tenant_sql(
        auth_context.info["tenant_b_native_url"],
        "SELECT count(*) FROM equipos WHERE equipo_id = %s",
        (rbac_world.foreign_unit,),
    )
    assert rows == [(1,)]


async def test_REQ_RBAC_004_AC_P09_A_unlisted_route_is_denied() -> None:
    from types import SimpleNamespace

    from app.auth.principal import Principal
    from app.errors import AuthorizationError
    from app.security import authorize

    principal = Principal(
        account_id="00000000-0000-0000-0000-000000000001",
        login="admin-qa",
        display_name="OA",
        role=ROLE_OA,
        organization_id="00000000-0000-0000-0000-000000000002",
        organization=None,
        permissions=permissions_for_role(ROLE_OA),
        persistent=False,
        elevated_until=None,
        session_token="token",
        mfa_enrolled=True,
    )
    request = SimpleNamespace(
        scope={
            "route": SimpleNamespace(path="/api/v1/ruta-no-catalogada")
        },
        method="GET",
        url=SimpleNamespace(path="/api/v1/ruta-no-catalogada"),
    )
    with pytest.raises(AuthorizationError) as exc:
        await authorize(request, principal)  # type: ignore[arg-type]
    assert exc.value.code == "ROUTE_NOT_ALLOWED"


async def test_REQ_RBAC_004_AC_P09_A_tc_consumption_contract(
    rbac_world: _World,
    client_factory: Any,
    auth_context: Any,
) -> None:
    admin = rbac_world.admin_qa
    movement = await borrador_teams(
        admin,
        almacen_id=rbac_world.general_id,
        equipo_id=rbac_world.unit_a,
        material_id=rbac_world.material_id,
        cantidad=10,
    )
    await procesar(admin, movement["id"])

    tc = client_factory("tc-qa")
    closed = await tc.post(
        f"/api/v1/equipos/{rbac_world.unit_a}/consumos",
        json={
            "items": [{"material_id": rbac_world.material_id, "cantidad_consumida": 2}],
            "clave_idempotencia": "cierre-tc-rbac",
        },
    )
    assert closed.status_code == 201, closed.text
    body = closed.json()
    assert body["folio"] == "C-0001"
    detalle = await tc.get(
        f"/api/v1/equipos/{rbac_world.unit_a}/seguimientos/{body['seguimiento_id']}"
    )
    assert detalle.status_code == 200, detalle.text
    assert detalle.json()["estado"] == "CERRADA"
    assert detalle.json()["usuario"] == "tc-qa"
    assert detalle.json()["items"][0]["cantidad_consumida"] == 2
    rows = _tenant_sql(
        auth_context.info["legacy_native_url"],
        "SELECT stock_actual FROM inventario_equipos "
        "WHERE equipo_id = %s AND material_id = %s",
        (rbac_world.unit_a, rbac_world.material_id),
    )
    assert int(rows[0][0]) == 8


async def test_REQ_RBAC_004_AC_P09_B_transfers(
    rbac_world: _World,
    client_factory: Any,
    auth_context: Any,
) -> None:
    sz = client_factory("sz-transfer")
    tc = client_factory("tc-qa")
    general = next(
        item["almacen_id"]
        for item in (
            await rbac_world.admin_qa.get("/api/v1/inventario/secciones")
        ).json()
        if item["tipo"] == "GENERAL"
    )

    teams = await sz.post(
        "/api/v1/movimientos",
        json={
            "tipo_movimiento": "TEAMS",
            "origen_almacen_id": general,
            "destino_equipo_id": rbac_world.unit_a,
            "detalle": [
                {
                    "material_id": rbac_world.material_id,
                    "cantidad": 5,
                }
            ],
        },
    )
    assert teams.status_code == 201, teams.text
    processed = await sz.post(
        "/api/v1/movimientos/procesar",
        json={"movimiento_id": teams.json()["id"]},
    )
    assert processed.status_code == 200, processed.text

    denied = await sz.post(
        "/api/v1/movimientos",
        json={
            "tipo_movimiento": "TEAMS",
            "origen_almacen_id": general,
            "destino_equipo_id": rbac_world.unit_b,
            "detalle": [
                {
                    "material_id": rbac_world.material_id,
                    "cantidad": 1,
                }
            ],
        },
    )
    assert denied.status_code == 403

    devol = await sz.post(
        "/api/v1/movimientos",
        json={
            "tipo_movimiento": "DEVOL",
            "origen_equipo_id": rbac_world.unit_a,
            "destino_almacen_id": general,
            "detalle": [
                {
                    "material_id": rbac_world.material_id,
                    "cantidad": 2,
                }
            ],
        },
    )
    assert devol.status_code == 201, devol.text
    assert (
        await sz.post(
            "/api/v1/movimientos/procesar",
            json={"movimiento_id": devol.json()["id"]},
        )
    ).status_code == 200

    denied = await sz.post(
        "/api/v1/movimientos",
        json={
            "tipo_movimiento": "DEVOL",
            "origen_equipo_id": rbac_world.unit_b,
            "destino_almacen_id": general,
            "detalle": [
                {
                    "material_id": rbac_world.material_id,
                    "cantidad": 1,
                }
            ],
        },
    )
    assert denied.status_code == 403

    for body in (
        {
            "tipo_movimiento": "TEAMS",
            "origen_almacen_id": general,
            "destino_equipo_id": rbac_world.unit_a,
            "detalle": [
                {
                    "material_id": rbac_world.material_id,
                    "cantidad": 1,
                }
            ],
        },
        {
            "tipo_movimiento": "DEVOL",
            "origen_equipo_id": rbac_world.unit_a,
            "destino_almacen_id": general,
            "detalle": [
                {
                    "material_id": rbac_world.material_id,
                    "cantidad": 1,
                }
            ],
        },
    ):
        denied = await tc.post("/api/v1/movimientos", json=body)
        assert denied.status_code == 403
        assert denied.json()["error"]["code"] == "PERMISSION_DENIED"

    for path, payload in (
        (
            "/api/v1/inventario/sumar-cantidad",
            {
                "destino": general,
                "material_id": rbac_world.material_id,
                "cantidad": 1,
            },
        ),
        (
            "/api/v1/ajustes/carga-inicial",
            {
                "almacen_id": general,
                "material_id": rbac_world.material_id,
                "cantidad": 1,
            },
        ),
    ):
        denied = await sz.post(path, json=payload)
        assert denied.status_code == 403
        assert denied.json()["error"]["code"] == "PERMISSION_DENIED"

    stock_general = _tenant_sql(
        auth_context.info["legacy_native_url"],
        "SELECT stock_actual FROM inventario_almacen "
        "WHERE almacen_id = %s AND material_id = %s",
        (general, rbac_world.material_id),
    )[0][0]
    stock_unit = _tenant_sql(
        auth_context.info["legacy_native_url"],
        "SELECT stock_actual FROM inventario_equipos "
        "WHERE equipo_id = %s AND material_id = %s",
        (rbac_world.unit_a, rbac_world.material_id),
    )[0][0]
    assert int(stock_general) == 97
    assert int(stock_unit) == 3
    assert int(stock_general) >= 0 and int(stock_unit) >= 0


async def test_REQ_RBAC_012_AC_P09_C_platform_without_operational_access(
    rbac_world: _World,
    client_factory: Any,
    auth_context: Any,
    tenant_access_spy: Any,
) -> None:
    pa = client_factory("pa-qa")
    await pa.authenticate()
    pa.expire_elevation()
    requested_slug = f"t21_{uuid4().hex[:8]}"
    requested_login = f"oa_t21_{uuid4().hex[:8]}"
    denied = await pa.post(
        "/api/v1/plataforma/organizaciones",
        json={
            "slug": requested_slug,
            "display_name": "Tenant T21",
            "first_oa_login": requested_login,
            "first_oa_name": "OA T21",
        },
    )
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "MFA_REQUIRED"
    await pa.elevate()
    created = await pa.post(
        "/api/v1/plataforma/organizaciones",
        json={
            "slug": requested_slug,
            "display_name": "Tenant T21",
            "first_oa_login": requested_login,
            "first_oa_name": "OA T21",
        },
    )
    assert created.status_code == 202, created.text
    assert created.json()["status"] == "PENDING"

    organizations = await pa.get("/api/v1/plataforma/organizaciones")
    assert organizations.status_code == 200
    requests = {
        item["slug"] for item in organizations.json()["requests"]
    }
    assert created.json()["slug"] in requests

    detail = await pa.get(
        f"/api/v1/plataforma/organizaciones/{rbac_world.org_a}"
    )
    assert detail.status_code == 200
    assert detail.json()["state"] == "ACTIVE"

    auth_context.execute(
        "UPDATE organizations SET state = 'SUSPENDED' WHERE id = %s",
        (rbac_world.org_b,),
    )
    suspended = await pa.get(
        f"/api/v1/plataforma/organizaciones/{rbac_world.org_b}"
    )
    assert suspended.status_code == 200
    assert suspended.json()["state"] == "SUSPENDED"

    operational_paths = (
        "/api/v1/inventario/secciones",
        "/api/v1/inventario/resumen-general",
        "/api/v1/equipos",
        "/api/v1/movimientos",
        "/api/v1/fibra",
        "/api/v1/catalogo",
        "/api/v1/reportes/inventario",
        "/api/v1/auditoria",
        "/api/v1/usuarios",
        "/api/v1/permisos",
        "/api/v1/organizacion/auditoria",
    )
    before = int(tenant_access_spy.checkouts)
    for path in operational_paths:
        response = await pa.get(path)
        assert response.status_code == 403, (path, response.text)
        assert response.json()["error"]["code"] == "PERMISSION_DENIED"
    assert int(tenant_access_spy.checkouts) == before

    identity_payloads: tuple[
        tuple[str, str, dict[str, Any]], ...
    ] = (
        ("POST", "/api/v1/usuarios", {}),
        ("PATCH", f"/api/v1/usuarios/{rbac_world.pa_id}", {}),
        ("PUT", f"/api/v1/permisos/{rbac_world.pa_id}", {}),
    )
    for method, path, payload in identity_payloads:
        response = await pa.request(method, path, json=payload)
        assert response.status_code == 403, (method, path, response.text)
        assert response.json()["error"]["code"] == "PERMISSION_DENIED"
    assert int(tenant_access_spy.checkouts) == before


async def test_REQ_RBAC_008_AC_P09_D_anti_escalation(
    rbac_world: _World,
    client_factory: Any,
    auth_context: Any,
) -> None:
    oa = rbac_world.admin_qa
    oa.expire_elevation()
    no_mfa = await oa.patch(
        f"/api/v1/usuarios/{rbac_world.qa_id}",
        json={"display_name": "Sin elevación"},
    )
    assert no_mfa.status_code == 403
    assert no_mfa.json()["error"]["code"] == "MFA_REQUIRED"

    await oa.elevate()

    for payload in (
        {"role": "SZ"},
        {"active": False},
        {"unit_ids": [rbac_world.unit_a]},
    ):
        denied = await oa.patch(
            f"/api/v1/usuarios/{rbac_world.oa_id}", json=payload
        )
        assert denied.status_code == 403
        assert denied.json()["error"]["code"] == "SELF_CHANGE_DENIED"

    denied = await oa.put(
        f"/api/v1/permisos/{rbac_world.oa_id}",
        json={"permissions": [Permission.INV_GENERAL_VER]},
    )
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "SELF_CHANGE_DENIED"

    fixed = await oa.put(
        f"/api/v1/permisos/{rbac_world.oa2_id}",
        json={"permissions": []},
    )
    assert fixed.status_code == 403
    assert fixed.json()["error"]["code"] == "FIXED_ROLE_PERMISSIONS"

    injected_login = f"pa.injected.{uuid4().hex[:8]}"
    denied = await oa.post(
        "/api/v1/usuarios",
        json={
            "login": injected_login,
            "display_name": "PA inyectado",
            "role": "PA",
            "password": "T21Injected-Password!",
        },
    )
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "PLATFORM_IDENTITY_PROTECTED"
    assert auth_context.execute(
        "SELECT count(*) FROM accounts WHERE lower(login) = lower(%s)",
        (injected_login,),
    ) == [(0,)]

    denied = await oa.patch(
        f"/api/v1/usuarios/{rbac_world.pa_id}",
        json={"display_name": "PA editado"},
    )
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "PLATFORM_IDENTITY_PROTECTED"

    denied = await oa.patch(
        f"/api/v1/usuarios/{rbac_world.qa_id}",
        json={"unit_ids": [rbac_world.foreign_unit]},
    )
    assert denied.status_code == 404
    assert denied.json()["error"]["code"] == "UNIT_NOT_FOUND"

    granted = await oa.put(
        f"/api/v1/permisos/{rbac_world.qa_id}",
        json={"permissions": [Permission.INV_GENERAL_VER]},
    )
    assert granted.status_code == 200, granted.text
    assert granted.json()["grants"] == [Permission.INV_GENERAL_VER]

    target = client_factory("qa")
    assert (
        await target.get("/api/v1/inventario/secciones")
    ).status_code == 200
    events = auth_context.execute(
        "SELECT result, details->'before', details->'after', correlation_id "
        "FROM security_audit WHERE event = 'permission' AND target = %s "
        "ORDER BY id",
        (rbac_world.qa_id,),
    )
    assert len(events) == 1
    result, before, after, correlation = events[0]
    assert result == "success"
    assert before["grants"] == []
    assert after["grants"] == [Permission.INV_GENERAL_VER]
    assert correlation


async def test_REQ_RBAC_009_AC_P09_A_denials_are_audited(
    rbac_world: _World,
    client_factory: Any,
    auth_context: Any,
) -> None:
    cases: tuple[
        tuple[str, str, str, str, str | None], ...
    ] = (
        ("qa", "GET", "/api/v1/inventario/secciones", "PERMISSION_DENIED", "a"),
        (
            "qa",
            "GET",
            "/api/v1/inventario/resumen-general",
            "AUTHORIZATION_FAILED",
            "a",
        ),
        ("pa-qa", "GET", "/api/v1/equipos", "PERMISSION_DENIED", None),
        (
            "admin-qa",
            "GET",
            "/api/v1/plataforma/organizaciones",
            "PERMISSION_DENIED",
            "a",
        ),
    )
    for login, method, path, code, tenant in cases:
        client = client_factory(login)
        trace = f"t21-{uuid4().hex}"
        response = await client.request(
            method, path, headers={"X-Trace-Id": trace}
        )
        assert response.status_code == 403
        assert response.json()["error"]["code"] == code
        rows = auth_context.execute(
            "SELECT actor, organization_id::text, target, result, "
            "details->>'code', details->>'method', at "
            "FROM security_audit WHERE event = 'denial' "
            "AND correlation_id = %s",
            (trace,),
        )
        assert len(rows) == 1, (login, path, rows)
        actor, organization_id, target, result, audit_code, audit_method, at = (
            rows[0]
        )
        assert actor == login
        assert result == "denied"
        assert target == path
        assert audit_code == code
        assert audit_method == method
        assert at is not None
        assert organization_id == (
            auth_context.organizations[tenant] if tenant else None
        )

    oa = rbac_world.admin_qa
    oa.expire_elevation()
    trace = f"t21-{uuid4().hex}"
    response = await oa.patch(
        f"/api/v1/usuarios/{rbac_world.qa_id}",
        json={"display_name": "Sin MFA"},
        headers={"X-Trace-Id": trace},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "MFA_REQUIRED"
    rows = auth_context.execute(
        "SELECT actor, details->>'code', result, at FROM security_audit "
        "WHERE event = 'denial' AND correlation_id = %s",
        (trace,),
    )
    assert len(rows) == 1
    assert rows[0][0] == "admin-qa"
    assert rows[0][1] == "MFA_REQUIRED"
    assert rows[0][2] == "denied"
    assert rows[0][3] is not None


async def test_REQ_RBAC_003_AC_P09_E_ledger_immutable(
    rbac_world: _World, auth_context: Any
) -> None:
    control_runtime = _native(auth_context.control_url)
    with psycopg.connect(control_runtime, autocommit=True) as conn:
        with pytest.raises(psycopg.Error):
            conn.execute(
                "UPDATE security_audit SET result = 'tampered'"
            )
        with pytest.raises(psycopg.Error):
            conn.execute("DELETE FROM security_audit")

    tenant_runtime = _runtime_url(
        auth_context.info["legacy_native_url"], "dms_suite_a_rt"
    )
    with psycopg.connect(tenant_runtime, autocommit=True) as conn:
        for table in (
            "auditoria_eventos",
            "actas_reportes",
            "actividades_reportes",
        ):
            with pytest.raises(psycopg.Error):
                conn.execute(f"UPDATE {table} SET id = id")
            with pytest.raises(psycopg.Error):
                conn.execute(f"DELETE FROM {table}")

    spec = app.openapi()
    for method in ("post", "put", "patch", "delete"):
        assert method not in spec["paths"]["/api/v1/auditoria"]
    assert "post" not in spec["paths"]["/api/v1/plataforma/auditoria"]


def _cli_io(
    *,
    secrets: tuple[str, ...] = (),
    prompts: tuple[str, ...] = (),
    outputs: list[str] | None = None,
) -> CliIO:
    secret_iter = iter(secrets)
    prompt_iter = iter(prompts)
    return CliIO(
        prompt=lambda _prompt: next(prompt_iter),
        prompt_secret=lambda _prompt: next(secret_iter),
        write=(outputs.append if outputs is not None else lambda _line: None),
    )


def _totp(secret: str, now: datetime) -> str:
    return pyotp.TOTP(secret).at(now)


def _decrypt(secret_enc: str) -> str:
    fernet = MultiFernet([Fernet(key) for key in MFA_ENCRYPTION_KEYS])
    return fernet.decrypt(secret_enc.encode()).decode()


def test_REQ_AUTHN_014_REQ_PROV_011_AC_P09_F_cli_activation_recovery() -> None:
    if pg_tool("initdb") is None or pg_tool("pg_ctl") is None:
        pytest.skip("binarios de PostgreSQL no disponibles")

    with cluster_temporal() as info:
        admin_url = info["admin_url"]
        control_url = (
            f"postgresql+psycopg://p2admin@/dms_ctl_t21"
            f"?host={info['sock']}"
        )
        control_native = _native(control_url)
        init_control(
            admin_url=admin_url,
            control_url=control_url,
            control_runtime_role="dms_control_rt",
            os_user="operator-t21",
        )

        pa_login = "pa.t21"
        pa_password = "T21PlatformAdmin!"
        pa_secret = "JBSWY3DPEHPK3PXP"
        now = datetime.now(timezone.utc)
        outputs: list[str] = []
        create_platform_admin(
            login=pa_login,
            display_name="PA T21",
            control_url=control_url,
            io=_cli_io(
                secrets=(
                    pa_password,
                    pa_password,
                    _totp(pa_secret, now),
                ),
                outputs=outputs,
            ),
            os_user="operator-t21",
            now=now,
            totp_secret_factory=lambda: pa_secret,
        )

        slug = "t21ten"
        oa_login = "oa.t21"
        oa_password = "T21OrgAdmin!!"
        oa_secret = "KRSXG5CTMVRXEZLU"
        provision_tenant(
            TenantProvisioningRequest(
                slug=slug,
                display_name="Tenant T21",
                first_oa_login=oa_login,
                first_oa_name="OA T21",
                requested_by="qa-t21",
            ),
            admin_url=admin_url,
            control_url=control_url,
            control_runtime_role="dms_control_rt",
            correlation_id="corr-t21-tenant",
        )
        activation_now = datetime.now(timezone.utc)
        activate_org_admin(
            tenant=slug,
            control_url=control_url,
            io=_cli_io(
                secrets=(
                    oa_password,
                    oa_password,
                    _totp(oa_secret, activation_now),
                ),
            ),
            os_user="operator-t21",
            now=activation_now,
            totp_secret_factory=lambda: oa_secret,
        )

        new_password = "T21Recovered!!"
        new_secret = "MFRGGZDFMZTWQ2LK"
        recovery_now = datetime.now(timezone.utc)
        recovery_outputs: list[str] = []
        recover_admin(
            login=oa_login,
            control_url=control_url,
            io=_cli_io(
                prompts=(oa_login,),
                secrets=(
                    new_password,
                    new_password,
                    _totp(new_secret, recovery_now),
                ),
                outputs=recovery_outputs,
            ),
            os_user="operator-t21",
            now=recovery_now,
            totp_secret_factory=lambda: new_secret,
        )

        with psycopg.connect(control_native, autocommit=True) as conn:
            org = conn.execute(
                "SELECT state FROM organizations WHERE slug = %s",
                (slug,),
            ).fetchone()
            assert org == ("ACTIVE",)
            account = conn.execute(
                "SELECT active, password_hash, totp_secret_enc, role "
                "FROM accounts WHERE lower(login) = lower(%s)",
                (oa_login,),
            ).fetchone()
            assert account is not None
            active, password_hash, secret_enc, role = account
            assert active is True
            assert role == "OA"
            assert password_hash is not None and secret_enc is not None
            assert verify_password(new_password, password_hash)
            assert not verify_password(oa_password, password_hash)
            assert _decrypt(secret_enc) == new_secret

            events = conn.execute(
                "SELECT actor, result, details::text FROM security_audit "
                "WHERE event = 'identity' ORDER BY id"
            ).fetchall()
        blob = " ".join(
            f"{actor} {result} {details}"
            for actor, result, details in events
        )
        assert "operator-t21" in blob
        for secret in (
            pa_password,
            oa_password,
            new_password,
            pa_secret,
            oa_secret,
            new_secret,
        ):
            assert secret not in blob
        assert any(
            '"action": "activate-org-admin"' in details
            for _actor, _result, details in events
        )
        assert any(
            '"action": "recover-admin"' in details
            for _actor, _result, details in events
        )
        for line in outputs + recovery_outputs:
            for password in (pa_password, oa_password, new_password):
                assert password not in line

        spec = app.openapi()
        for path in spec["paths"]:
            lowered = path.lower()
            assert "activate" not in lowered
            assert "recover" not in lowered
