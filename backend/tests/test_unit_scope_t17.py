"""T17 — Unit assignment scope and transfers over authenticated HTTP.

Covers REQ-RBAC-004 / AC-RBAC-004.1/.2/.3 and AC-P09-B:
account_id-based Unit access, list/detail/report filtering, transfer scope
for SZ, no transfer for TC, filtered movement list/get, no direct General/FO
write, and PostgreSQL stock invariants. The cluster is disposable and
socket-only; no real database is used.
"""

from __future__ import annotations

import json
from typing import Any, AsyncIterator, Iterator
from uuid import UUID, uuid4

import psycopg
import pyotp
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.auth.passwords import hash_password
from app.auth.permissions import Permission
from app.auth.totp import encrypt_totp_secret
from app.control.engine import get_control_session
from app.main import app
from app.provisioning.grants import apply_tenant_runtime_grants
from app.revision import EXPECTED_TENANT_REVISION
from app.tenancy.cache import TenantEngineCache
from app.tenancy.resolver import (
    TenantResolver,
    get_tenant_resolver,
)
from tests.helpers.authenticated import verify_test_totp
from tests.helpers.cluster_temporal import pg_tool
from tests.helpers.entorno_aislado import crear_entorno_aislado

pytestmark = pytest.mark.critical

_DB_A = "dms_t_a_test"
_ROLE_A = "dms_t17_a_rt"
_SLUG_A = "tenant-a"
_PASSWORD = "T17Password-2026!"
_OA_TOTP_SECRET = pyotp.random_base32()


def _sql(
    url: str,
    query: str,
    params: tuple[Any, ...] = (),
) -> list[tuple[Any, ...]]:
    with psycopg.connect(url, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(query, params)
            if cur.description is not None:
                return cur.fetchall()
            return []


def _insert_account(
    control_native: str,
    *,
    login: str,
    role: str,
    organization_id: str,
    password: str,
) -> str:
    row = _sql(
        control_native,
        "INSERT INTO accounts "
        "(login, display_name, role, organization_id, active, "
        "password_hash, totp_secret_enc, totp_last_step) "
        "VALUES (%s, %s, %s, %s, TRUE, %s, %s, NULL) RETURNING id::text",
        (
            login,
            f"Display {login}",
            role,
            organization_id,
            hash_password(password),
            encrypt_totp_secret(_OA_TOTP_SECRET) if role == "OA" else None,
        ),
    )
    return str(row[0][0])


@pytest.fixture(scope="module")
def entorno_t17(
    tmp_path_factory: pytest.TempPathFactory,
) -> Iterator[dict[str, Any]]:
    if pg_tool("initdb") is None or pg_tool("pg_ctl") is None:
        pytest.skip("binarios de PostgreSQL no disponibles")

    with crear_entorno_aislado() as info:
        with psycopg.connect(
            info["tenant_a_native_url"], autocommit=True
        ) as conn:
            apply_tenant_runtime_grants(conn, _ROLE_A, "p2admin")

        organization_a = str(uuid4())
        with psycopg.connect(
            info["control_native_url"], autocommit=True
        ) as conn:
            conn.execute(
                "INSERT INTO organizations "
                "(id, slug, display_name, db_name, db_host, db_port, "
                "runtime_role, state) "
                "VALUES (%s, %s, %s, %s, %s, 5432, %s, 'ACTIVE')",
                (
                    organization_a,
                    _SLUG_A,
                    "Tenant tenant-a",
                    _DB_A,
                    info["sock"],
                    _ROLE_A,
                ),
            )

        oa_id = _insert_account(
            info["control_native_url"],
            login="oa.t17",
            role="OA",
            organization_id=organization_a,
            password=_PASSWORD,
        )
        sz_id = _insert_account(
            info["control_native_url"],
            login="sz.t17",
            role="SZ",
            organization_id=organization_a,
            password=_PASSWORD,
        )
        tc_id = _insert_account(
            info["control_native_url"],
            login="tc.t17",
            role="TC",
            organization_id=organization_a,
            password=_PASSWORD,
        )
        _sql(
            info["control_native_url"],
            "INSERT INTO account_permissions (account_id, permission) "
            "VALUES (%s, %s)",
            (sz_id, Permission.TRANSFERENCIAS_OPERAR),
        )

        secrets_dir = tmp_path_factory.mktemp("t17-secrets")
        secrets_path = secrets_dir / "tenant-secrets.json"
        secrets_path.write_text(
            json.dumps({_SLUG_A: "secret-a"}), encoding="utf-8"
        )
        secrets_path.chmod(0o600)

        yield {
            **info,
            "org_a": organization_a,
            "oa_id": oa_id,
            "sz_id": sz_id,
            "tc_id": tc_id,
            "secrets_path": secrets_path,
            "section_id": info["seed"]["dms_t_a_test"]["almacen_id"],
        }


@pytest.fixture
async def cliente_factory(
    entorno_t17: dict[str, Any],
) -> AsyncIterator[Any]:
    _sql(entorno_t17["control_native_url"],
         "UPDATE accounts SET totp_last_step = NULL WHERE id = %s",
         (entorno_t17["oa_id"],))
    control_engine = create_async_engine(entorno_t17["control_url"])
    control_sm = async_sessionmaker(
        control_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    cache = TenantEngineCache(
        max_entries=10,
        pool_size=5,
        max_overflow=5,
        pool_recycle_seconds=1800,
        pool_timeout_seconds=30,
        global_connection_limit=100,
    )
    resolver = TenantResolver(
        control_session_factory=control_sm,
        secrets_file=entorno_t17["secrets_path"],
        cache=cache,
        expected_revision=EXPECTED_TENANT_REVISION,
    )

    async def _control_override() -> AsyncIterator[AsyncSession]:
        async with control_sm() as session:
            yield session

    previous = dict(app.dependency_overrides)
    app.dependency_overrides[get_control_session] = _control_override
    app.dependency_overrides[get_tenant_resolver] = lambda: resolver
    clients: list[AsyncClient] = []

    def make() -> AsyncClient:
        client = AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        )
        clients.append(client)
        return client

    try:
        yield make
    finally:
        for client in clients:
            await client.aclose()
        app.dependency_overrides = previous
        await cache.dispose_all()
        await control_engine.dispose()


def _headers(csrf: str) -> dict[str, str]:
    return {
        "X-CSRF-Token": csrf,
        "Origin": "http://localhost:5173",
    }


async def _login(
    client: AsyncClient,
    login: str,
    password: str = _PASSWORD,
) -> dict[str, Any]:
    response = await client.post(
        "/api/v1/auth/login",
        json={"login": login, "password": password},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    if data["role"] == "OA":
        verified = await verify_test_totp(
            client, pyotp.TOTP(_OA_TOTP_SECRET).now(), data["csrf_token"]
        )
        assert verified.status_code == 200, verified.text
        data["csrf_token"] = client.headers["X-CSRF-Token"]
    return data


async def _crear_unidad(
    client: AsyncClient,
    csrf: str,
    nombre: str,
    *,
    integrante: str | None = None,
) -> int:
    payload: dict[str, Any] = {"nombre": nombre}
    if integrante is not None:
        payload["integrantes"] = [integrante]
    response = await client.post(
        "/api/v1/equipos",
        json=payload,
        headers=_headers(csrf),
    )
    assert response.status_code == 201, response.text
    return int(response.json()["equipo_id"])


def _asignar(
    tenant_native: str,
    *,
    equipo_id: int,
    usuario: str,
    account_id: str,
) -> None:
    _sql(
        tenant_native,
        "UPDATE equipos_integrantes SET account_id = %s "
        "WHERE equipo_id = %s AND usuario = %s",
        (UUID(account_id), equipo_id, usuario),
    )
    rows = _sql(
        tenant_native,
        "SELECT account_id::text FROM equipos_integrantes "
        "WHERE equipo_id = %s AND usuario = %s",
        (equipo_id, usuario),
    )
    assert rows and rows[0][0] == account_id


async def _crear_material(
    client: AsyncClient,
    csrf: str,
    descripcion: str,
) -> int:
    response = await client.post(
        "/api/v1/catalogo",
        json={"descripcion": descripcion, "u_m": "PZ"},
        headers=_headers(csrf),
    )
    assert response.status_code == 201, response.text
    return int(response.json()["id_lista"])


async def _cargar(
    client: AsyncClient,
    csrf: str,
    *,
    section_id: int,
    material_id: int,
    cantidad: int,
) -> None:
    response = await client.post(
        "/api/v1/ajustes/carga-inicial",
        json={
            "almacen_id": section_id,
            "material_id": material_id,
            "cantidad": cantidad,
        },
        headers=_headers(csrf),
    )
    assert response.status_code == 200, response.text


async def _cargar_fo(
    client: AsyncClient,
    csrf: str,
    *,
    material_id: int,
    cantidad: int,
) -> None:
    response = await client.post(
        "/api/v1/fibra/carga-inicial",
        json={"material_id": material_id, "cantidad": cantidad},
        headers=_headers(csrf),
    )
    assert response.status_code == 200, response.text


def _stock_fibra(tenant_native: str, *, material_id: int) -> int:
    return int(
        _sql(
            tenant_native,
            "SELECT COALESCE(SUM(stock_actual), 0) FROM inventario_fibra "
            "WHERE material_id = %s",
            (material_id,),
        )[0][0]
    )


async def _teams(
    client: AsyncClient,
    csrf: str,
    *,
    section_id: int,
    equipo_id: int,
    material_id: int,
    cantidad: int,
    expect: int = 201,
) -> dict[str, Any] | None:
    response = await client.post(
        "/api/v1/movimientos",
        json={
            "tipo_movimiento": "TEAMS",
            "origen_almacen_id": section_id,
            "destino_equipo_id": equipo_id,
            "detalle": [
                {"material_id": material_id, "cantidad": cantidad}
            ],
        },
        headers=_headers(csrf),
    )
    assert response.status_code == expect, response.text
    return response.json() if expect == 201 else None


async def _devol(
    client: AsyncClient,
    csrf: str,
    *,
    section_id: int,
    equipo_id: int,
    material_id: int,
    cantidad: int,
    expect: int = 201,
) -> dict[str, Any] | None:
    response = await client.post(
        "/api/v1/movimientos",
        json={
            "tipo_movimiento": "DEVOL",
            "origen_equipo_id": equipo_id,
            "destino_almacen_id": section_id,
            "detalle": [
                {"material_id": material_id, "cantidad": cantidad}
            ],
        },
        headers=_headers(csrf),
    )
    assert response.status_code == expect, response.text
    return response.json() if expect == 201 else None


async def _procesar(
    client: AsyncClient,
    csrf: str,
    movimiento_id: int,
    *,
    expect: int = 200,
) -> None:
    response = await client.post(
        "/api/v1/movimientos/procesar",
        json={"movimiento_id": movimiento_id},
        headers=_headers(csrf),
    )
    assert response.status_code == expect, response.text


def _stock(
    tenant_native: str,
    *,
    section_id: int,
    material_id: int,
) -> int:
    return int(
        _sql(
            tenant_native,
            "SELECT COALESCE(SUM(stock_actual), 0) FROM inventario_almacen "
            "WHERE almacen_id = %s AND material_id = %s",
            (section_id, material_id),
        )[0][0]
    )


def _stock_unidad(
    tenant_native: str,
    *,
    equipo_id: int,
    material_id: int,
) -> int:
    return int(
        _sql(
            tenant_native,
            "SELECT COALESCE(SUM(stock_actual), 0) FROM inventario_equipos "
            "WHERE equipo_id = %s AND material_id = %s",
            (equipo_id, material_id),
        )[0][0]
    )


async def test_AC_RBAC_004_1_tc_solo_unidades_asignadas(
    entorno_t17: dict[str, Any], cliente_factory: Any
) -> None:
    tenant = entorno_t17["tenant_a_native_url"]
    section = entorno_t17["section_id"]
    oa_client = cliente_factory()
    tc_client = cliente_factory()
    oa = await _login(oa_client, "oa.t17")
    oa_headers = _headers(oa["csrf_token"])
    u1 = await _crear_unidad(
        oa_client,
        oa["csrf_token"],
        f"T17 U1 {uuid4().hex}",
        integrante=f"legacy-tc-{uuid4().hex}",
    )
    u2 = await _crear_unidad(
        oa_client,
        oa["csrf_token"],
        f"T17 U2 {uuid4().hex}",
        integrante="tc.t17",
    )
    oa_units = await oa_client.get("/api/v1/equipos")
    assert oa_units.status_code == 200, oa_units.text
    oa_ids = {int(item["equipo_id"]) for item in oa_units.json()}
    assert {u1, u2} <= oa_ids
    assert (
        await oa_client.get(f"/api/v1/equipos/{u2}")
    ).status_code == 200
    u1_usuario = _sql(
        tenant,
        "SELECT usuario FROM equipos_integrantes WHERE equipo_id = %s",
        (u1,),
    )[0][0]
    _asignar(
        tenant,
        equipo_id=u1,
        usuario=str(u1_usuario),
        account_id=entorno_t17["tc_id"],
    )
    material = await _crear_material(
        oa_client, oa["csrf_token"], f"T17 mat {uuid4().hex}"
    )
    await _cargar(
        oa_client,
        oa["csrf_token"],
        section_id=section,
        material_id=material,
        cantidad=5,
    )
    Teams = await _teams(
        oa_client,
        oa["csrf_token"],
        section_id=section,
        equipo_id=u1,
        material_id=material,
        cantidad=5,
    )
    assert Teams is not None
    await _procesar(oa_client, oa["csrf_token"], Teams["id"])

    tc = await _login(tc_client, "tc.t17")
    listed = await tc_client.get("/api/v1/equipos")
    assert listed.status_code == 200, listed.text
    ids = {int(item["equipo_id"]) for item in listed.json()}
    assert u1 in ids
    assert u2 not in ids
    assert (await tc_client.get(f"/api/v1/equipos/{u1}")).status_code == 200
    assert (await tc_client.get(f"/api/v1/equipos/{u2}")).status_code == 403
    assert (
        await tc_client.get(f"/api/v1/equipos/{u1}/inventario")
    ).status_code == 200
    assert (
        await tc_client.get(f"/api/v1/equipos/{u2}/inventario")
    ).status_code == 403
    assert (
        await tc_client.get(f"/api/v1/equipos/{u1}/referencia")
    ).status_code == 200
    assert (
        await tc_client.get(f"/api/v1/equipos/{u2}/referencia")
    ).status_code == 403
    assert (
        await tc_client.get(f"/api/v1/equipos/{u1}/actividades")
    ).status_code == 200
    assert (
        await tc_client.get(f"/api/v1/equipos/{u2}/actividades")
    ).status_code == 403
    assert (
        await tc_client.get(f"/api/v1/equipos/{u1}/seguimientos")
    ).status_code == 200
    assert (
        await tc_client.get(f"/api/v1/equipos/{u2}/seguimientos")
    ).status_code == 403
    # Editing the legacy member list must not erase the account_id mapping
    # of a retained member (T17 interaction with the existing Unit PATCH).
    patched_members = await oa_client.patch(
        f"/api/v1/equipos/{u1}",
        json={"integrantes": [str(u1_usuario)]},
        headers=oa_headers,
    )
    assert patched_members.status_code == 200, patched_members.text
    assert (
        await tc_client.get(f"/api/v1/equipos/{u1}/inventario")
    ).status_code == 200

    tc_headers = _headers(tc["csrf_token"])
    denied_consumo = await tc_client.post(
        f"/api/v1/equipos/{u2}/consumos",
        json={
            "clave_idempotencia": "unit-scope-t17",
            "items": [
                {"material_id": material, "cantidad_consumida": 1}
            ]
        },
        headers=tc_headers,
    )
    assert denied_consumo.status_code == 403, denied_consumo.text
    allowed_consumo = await tc_client.post(
        f"/api/v1/equipos/{u1}/consumos",
        json={
            "clave_idempotencia": "unit-scope-t17",
            "items": [
                {"material_id": material, "cantidad_consumida": 1}
            ]
        },
        headers=tc_headers,
    )
    assert allowed_consumo.status_code == 201, allowed_consumo.text
    assert (
        await tc_client.get(
            f"/api/v1/reportes/inventario?equipo_id={u1}&formato=json"
        )
    ).status_code == 200
    assert (
        await tc_client.get(
            f"/api/v1/reportes/inventario?equipo_id={u2}&formato=json"
        )
    ).status_code == 403
    assert (
        await tc_client.get(
            f"/api/v1/reportes/actividades?equipo_id={u1}&formato=json"
        )
    ).status_code == 200
    assert (
        await tc_client.get(
            f"/api/v1/reportes/actividades?equipo_id={u2}&formato=json"
        )
    ).status_code == 403
    assert (
        await tc_client.get(f"/api/v1/reportes/entrega?equipo_id={u1}")
    ).status_code == 200
    assert (
        await tc_client.get(f"/api/v1/reportes/entrega?equipo_id={u2}")
    ).status_code == 403
    assert (
        await tc_client.get("/api/v1/equipos/999999/inventario")
    ).status_code == 404
    assert (
        await tc_client.get("/api/v1/equipos/999999")
    ).status_code == 404

    # A matching legacy `usuario` does not authorize: u2 has usuario=tc.t17
    # but account_id NULL. u1 is authorized through account_id despite its
    # unrelated legacy usuario string. The confirmed consumption uses one unit.
    assert _stock_unidad(
        tenant, equipo_id=u1, material_id=material
    ) == 4
    assert _stock_unidad(
        tenant, equipo_id=u2, material_id=material
    ) == 0
    assert tc["role"] == "TC"

    # Inactive Unit: 404 before the scope decision.
    u3 = await _crear_unidad(
        oa_client, oa["csrf_token"], f"T17 inactive {uuid4().hex}"
    )
    _sql(
        tenant,
        "UPDATE equipos SET is_active = FALSE WHERE equipo_id = %s",
        (u3,),
    )
    assert (
        await tc_client.get(f"/api/v1/equipos/{u3}/inventario")
    ).status_code == 404
    assert (
        await tc_client.get(f"/api/v1/equipos/{u3}")
    ).status_code == 404


async def test_AC_RBAC_004_2_permiso_no_amplia_scope(
    entorno_t17: dict[str, Any], cliente_factory: Any
) -> None:
    tenant = entorno_t17["tenant_a_native_url"]
    oa_client = cliente_factory()
    sz_client = cliente_factory()
    oa = await _login(oa_client, "oa.t17")
    u1 = await _crear_unidad(
        oa_client,
        oa["csrf_token"],
        f"T17 scope U1 {uuid4().hex}",
        integrante=f"legacy-sz-{uuid4().hex}",
    )
    u2 = await _crear_unidad(
        oa_client,
        oa["csrf_token"],
        f"T17 scope U2 {uuid4().hex}",
    )
    usuario = _sql(
        tenant,
        "SELECT usuario FROM equipos_integrantes WHERE equipo_id = %s",
        (u1,),
    )[0][0]
    _asignar(
        tenant,
        equipo_id=u1,
        usuario=str(usuario),
        account_id=entorno_t17["sz_id"],
    )
    await _login(sz_client, "sz.t17")
    assert (
        await sz_client.get(f"/api/v1/equipos/{u1}/inventario")
    ).status_code == 200
    assert (
        await sz_client.get(f"/api/v1/equipos/{u2}/inventario")
    ).status_code == 403
    assert (
        await sz_client.get(
            f"/api/v1/reportes/actividades?equipo_id={u2}&formato=json"
        )
    ).status_code == 403


async def test_AC_RBAC_004_3_transfers_and_movements(
    entorno_t17: dict[str, Any], cliente_factory: Any
) -> None:
    tenant = entorno_t17["tenant_a_native_url"]
    section = entorno_t17["section_id"]
    oa_client = cliente_factory()
    sz_client = cliente_factory()
    tc_client = cliente_factory()
    oa = await _login(oa_client, "oa.t17")
    oa_headers = _headers(oa["csrf_token"])
    u1 = await _crear_unidad(
        oa_client,
        oa["csrf_token"],
        f"T17 transfer U1 {uuid4().hex}",
        integrante=f"legacy-sz2-{uuid4().hex}",
    )
    u2 = await _crear_unidad(
        oa_client,
        oa["csrf_token"],
        f"T17 transfer U2 {uuid4().hex}",
    )
    usuario = _sql(
        tenant,
        "SELECT usuario FROM equipos_integrantes WHERE equipo_id = %s",
        (u1,),
    )[0][0]
    _asignar(
        tenant,
        equipo_id=u1,
        usuario=str(usuario),
        account_id=entorno_t17["sz_id"],
    )
    material = await _crear_material(
        oa_client, oa["csrf_token"], f"T17 stock {uuid4().hex}"
    )
    await _cargar(
        oa_client,
        oa["csrf_token"],
        section_id=section,
        material_id=material,
        cantidad=100,
    )

    sz = await _login(sz_client, "sz.t17")
    sz_headers = _headers(sz["csrf_token"])

    # Unassigned Unit: transfer creation is denied before any stock change.
    await _teams(
        sz_client,
        sz["csrf_token"],
        section_id=section,
        equipo_id=u2,
        material_id=material,
        cantidad=10,
        expect=403,
    )
    assert _stock(tenant, section_id=section, material_id=material) == 100

    # Assigned Unit: TEAMS succeeds, then DEVOL succeeds.
    teams = await _teams(
        sz_client,
        sz["csrf_token"],
        section_id=section,
        equipo_id=u1,
        material_id=material,
        cantidad=30,
    )
    assert teams is not None
    await _procesar(sz_client, sz["csrf_token"], teams["id"])
    assert _stock(tenant, section_id=section, material_id=material) == 70
    assert _stock_unidad(tenant, equipo_id=u1, material_id=material) == 30

    devol = await _devol(
        sz_client,
        sz["csrf_token"],
        section_id=section,
        equipo_id=u1,
        material_id=material,
        cantidad=10,
    )
    assert devol is not None
    await _procesar(sz_client, sz["csrf_token"], devol["id"])
    assert _stock(tenant, section_id=section, material_id=material) == 80
    assert _stock_unidad(tenant, equipo_id=u1, material_id=material) == 20

    # Oversized transfer is rejected atomically.
    oversized = await _teams(
        sz_client,
        sz["csrf_token"],
        section_id=section,
        equipo_id=u1,
        material_id=material,
        cantidad=999,
    )
    assert oversized is not None
    await _procesar(
        sz_client, sz["csrf_token"], oversized["id"], expect=400
    )
    assert _stock(tenant, section_id=section, material_id=material) == 80
    assert _stock_unidad(tenant, equipo_id=u1, material_id=material) == 20

    # TC never transfers, even if a transfer permission row is attempted.
    _sql(
        entorno_t17["control_native_url"],
        "INSERT INTO account_permissions (account_id, permission) "
        "VALUES (%s, %s) ON CONFLICT DO NOTHING",
        (entorno_t17["tc_id"], Permission.TRANSFERENCIAS_OPERAR),
    )
    tc = await _login(tc_client, "tc.t17")
    assert tc["role"] == "TC"
    await _teams(
        tc_client,
        tc["csrf_token"],
        section_id=section,
        equipo_id=u1,
        material_id=material,
        cantidad=1,
        expect=403,
    )

    # No direct General/FO write for SZ.
    assert (
        await sz_client.post(
            "/api/v1/inventario/sumar-cantidad",
            json={"destino": "GENERAL", "material_id": material, "cantidad": 1},
            headers=sz_headers,
        )
    ).status_code == 403
    assert (
        await sz_client.post(
            "/api/v1/inventario/mover",
            json={
                "origen": "GENERAL",
                "destino": "FO",
                "material_id": material,
                "cantidad": 1,
            },
            headers=sz_headers,
        )
    ).status_code == 403
    assert (
        await sz_client.post(
            "/api/v1/ajustes/stock-almacen",
            json={
                "almacen_id": section,
                "material_id": material,
                "nuevo_stock": 1,
            },
            headers=sz_headers,
        )
    ).status_code == 403

    # OA seeds stock and a draft for U2, then SZ sees only U1 movements.
    u2_teams = await _teams(
        oa_client,
        oa["csrf_token"],
        section_id=section,
        equipo_id=u2,
        material_id=material,
        cantidad=10,
    )
    assert u2_teams is not None
    await _procesar(oa_client, oa["csrf_token"], u2_teams["id"])
    await _devol(
        sz_client,
        sz["csrf_token"],
        section_id=section,
        equipo_id=u2,
        material_id=material,
        cantidad=1,
        expect=403,
    )
    u2_draft = await _teams(
        oa_client,
        oa["csrf_token"],
        section_id=section,
        equipo_id=u2,
        material_id=material,
        cantidad=5,
    )
    assert u2_draft is not None
    u1_draft = await _teams(
        oa_client,
        oa["csrf_token"],
        section_id=section,
        equipo_id=u1,
        material_id=material,
        cantidad=5,
    )
    assert u1_draft is not None

    oa_listed = await oa_client.get("/api/v1/movimientos")
    assert oa_listed.status_code == 200, oa_listed.text
    oa_ids = {
        int(item["id"]) for item in oa_listed.json()["movimientos"]
    }
    assert {u2_teams["id"], u2_draft["id"], u1_draft["id"]} <= oa_ids

    listed = await sz_client.get("/api/v1/movimientos")
    assert listed.status_code == 200, listed.text
    ids = {int(item["id"]) for item in listed.json()["movimientos"]}
    assert u1_draft["id"] in ids
    assert u2_draft["id"] not in ids
    assert u2_teams["id"] not in ids
    assert (
        await sz_client.get(f"/api/v1/movimientos/{u1_draft['id']}")
    ).status_code == 200
    assert (
        await sz_client.get(f"/api/v1/movimientos/{u2_draft['id']}")
    ).status_code == 404
    assert (
        await sz_client.patch(
            f"/api/v1/movimientos/{u2_draft['id']}",
            json={"observaciones": "no"},
            headers=sz_headers,
        )
    ).status_code == 404
    assert (
        await sz_client.delete(
            f"/api/v1/movimientos/{u2_draft['id']}",
            headers=sz_headers,
        )
    ).status_code == 404
    await _procesar(sz_client, sz["csrf_token"], u2_draft["id"], expect=404)
    patched = await sz_client.patch(
        f"/api/v1/movimientos/{u1_draft['id']}",
        json={"observaciones": "autorizado"},
        headers=sz_headers,
    )
    assert patched.status_code == 200, patched.text
    assert (
        await sz_client.delete(
            f"/api/v1/movimientos/{u1_draft['id']}",
            headers=sz_headers,
        )
    ).status_code == 204

    # SZ cannot cancel; OA cancels the U2 movement and stock returns exactly.
    assert (
        await sz_client.post(
            f"/api/v1/movimientos/{u2_teams['id']}/cancelar",
            json={"motivo": "no"},
            headers=sz_headers,
        )
    ).status_code == 403
    cancelled = await oa_client.post(
        f"/api/v1/movimientos/{u2_teams['id']}/cancelar",
        json={"motivo": "T17"},
        headers=oa_headers,
    )
    assert cancelled.status_code == 200, cancelled.text
    assert _stock(tenant, section_id=section, material_id=material) == 80
    assert _stock_unidad(tenant, equipo_id=u2, material_id=material) == 0

    # Conservation and non-negativity across the involved inventories.
    general = _stock(tenant, section_id=section, material_id=material)
    unit1 = _stock_unidad(tenant, equipo_id=u1, material_id=material)
    unit2 = _stock_unidad(tenant, equipo_id=u2, material_id=material)
    assert min(general, unit1, unit2) >= 0
    assert general + unit1 + unit2 == 100


async def test_AC_P09_B_fo_transfer_scope(
    entorno_t17: dict[str, Any], cliente_factory: Any
) -> None:
    tenant = entorno_t17["tenant_a_native_url"]
    oa_client = cliente_factory()
    sz_client = cliente_factory()
    oa = await _login(oa_client, "oa.t17")
    u1 = await _crear_unidad(
        oa_client,
        oa["csrf_token"],
        f"T17 FO U1 {uuid4().hex}",
        integrante=f"legacy-sz-fo-{uuid4().hex}",
    )
    u2 = await _crear_unidad(
        oa_client, oa["csrf_token"], f"T17 FO U2 {uuid4().hex}"
    )
    usuario = _sql(
        tenant,
        "SELECT usuario FROM equipos_integrantes WHERE equipo_id = %s",
        (u1,),
    )[0][0]
    _asignar(
        tenant,
        equipo_id=u1,
        usuario=str(usuario),
        account_id=entorno_t17["sz_id"],
    )
    fo_rows = _sql(
        tenant,
        "SELECT almacen_id FROM secciones WHERE tipo = 'FO' LIMIT 1",
    )
    assert fo_rows, "FO routing section missing"
    fo_section = int(fo_rows[0][0])
    material = await _crear_material(
        oa_client, oa["csrf_token"], f"T17 FO mat {uuid4().hex}"
    )
    await _cargar_fo(
        oa_client,
        oa["csrf_token"],
        material_id=material,
        cantidad=10,
    )
    sz = await _login(sz_client, "sz.t17")
    teams = await _teams(
        sz_client,
        sz["csrf_token"],
        section_id=fo_section,
        equipo_id=u1,
        material_id=material,
        cantidad=5,
    )
    assert teams is not None
    await _procesar(sz_client, sz["csrf_token"], teams["id"])
    assert _stock_fibra(tenant, material_id=material) == 5
    assert _stock_unidad(tenant, equipo_id=u1, material_id=material) == 5

    devol = await _devol(
        sz_client,
        sz["csrf_token"],
        section_id=fo_section,
        equipo_id=u1,
        material_id=material,
        cantidad=2,
    )
    assert devol is not None
    await _procesar(sz_client, sz["csrf_token"], devol["id"])
    assert _stock_fibra(tenant, material_id=material) == 7
    assert _stock_unidad(tenant, equipo_id=u1, material_id=material) == 3

    await _teams(
        sz_client,
        sz["csrf_token"],
        section_id=fo_section,
        equipo_id=u2,
        material_id=material,
        cantidad=1,
        expect=403,
    )
    assert _stock_fibra(tenant, material_id=material) == 7


def test_no_legacy_section_scope_api() -> None:
    import app.security as security

    assert not hasattr(security, "assert_scope")
    assert "scoped_almacen_ids" not in security.ActorContext.__dataclass_fields__
