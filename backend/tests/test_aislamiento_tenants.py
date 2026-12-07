"""T22 — Suite de aislamiento cross-tenant (REQ-ISO-002).

Dos bases operativas descartables (A/B) con identificadores solapados y
datos distintos. Cada petición HTTP atraviesa la autenticación real, el
resolver de tenant y la autorización por ruta; el tenant solo procede de la
organización del principal. Se prueban lectura/escritura aislada, selectores
forjados de header/path/query/body, identidad desactivada, sesión expirada,
scope de Unidad forjado, concurrencia/reuso de pool y fallo cerrado ante
caída de control, mapeo ausente, tenant no ACTIVE y base inalcanzable.

El clúster es efímero (`initdb`/`pg_ctl` en /tmp/opencode) y se destruye al
terminar el módulo; `p2` y `p2_test` operativos no participan.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from typing import Any, AsyncIterator, Iterator
from uuid import uuid4

import psycopg
from psycopg import sql
import pytest
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.auth.tokens import hash_opaque_token
from app.control.engine import get_control_session
from app.main import app
from app.revision import EXPECTED_TENANT_REVISION
from tests.helpers.authenticated import AuthContext, AuthenticatedClient
from tests.helpers.cluster_temporal import pg_tool
from tests.helpers.entorno_aislado import crear_entorno_aislado

pytestmark = pytest.mark.critical

_TABLAS_DOMINIO = [
    "actas_reportes",
    "actividades_reportes",
    "operaciones_idempotencia",
    "seguimiento_items",
    "seguimientos",
    "equipo_material_config",
    "referencia_materiales",
    "ums",
    "inventario_equipos",
    "inventario_almacen",
    "inventario_fibra",
    "movimientos_detalle",
    "movimientos_cabecera",
    "equipos_integrantes",
    "equipos",
    "auditoria_eventos",
    "catalogo_materiales",
    "categorias",
    "actor_almacen_scopes",
    "administradores",
    "secciones",
]

_UMS_SEMILLA = [
    "PZ",
    "LT",
    "CARRETE (1 KM)",
    "METRO (M)",
    "CARRETE (5 KM)",
    "BOLSA (500 PZ)",
    "PAQUETE (100 PZ)",
    "ROLLO",
    "EQUIPO",
    "UNIDAD",
]

_ORG_HEADERS = {
    "X-Actor": "iso-admin-b",
    "X-Organization-Id": "forged-org-b",
    "X-Tenant-Id": "forged-tenant-b",
    "X-Tenant": "tenant-b",
    "X-Database": "dms_t_b_test",
    "X-Db-Name": "dms_t_b_test",
    "X-Tenant-Database": "dms_t_b_test",
    "X-Connection-String": "postgresql://forged/dms_t_b_test",
}

_ORG_QUERY = {
    "organization_id": "forged-org-b",
    "tenant": "tenant-b",
    "tenant_id": "forged-tenant-b",
    "database": "dms_t_b_test",
    "db_name": "dms_t_b_test",
    "database_url": "postgresql://forged/dms_t_b_test",
}

_ORG_BODY = {
    "organization_id": "forged-org-b",
    "tenant": "tenant-b",
    "tenant_id": "forged-tenant-b",
    "database": "dms_t_b_test",
    "db_name": "dms_t_b_test",
    "connection_string": "postgresql://forged/dms_t_b_test",
}


def _sql(url: str, query: str, params: tuple[Any, ...] = ()) -> list[tuple[Any, ...]]:
    with psycopg.connect(url, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(query, params)
            if cur.description is not None:
                return cur.fetchall()
            return []


def _fingerprint(url: str) -> dict[str, str]:
    """Huella de TODAS las filas operativas, sin mutarlas."""
    with psycopg.connect(url, autocommit=True) as conn:
        tablas = conn.execute(
            "SELECT tablename FROM pg_tables "
            "WHERE schemaname = 'public' ORDER BY tablename"
        ).fetchall()
        resultado: dict[str, str] = {}
        for (tabla,) in tablas:
            consulta = sql.SQL(
                "SELECT md5(COALESCE(jsonb_agg(to_jsonb(t) ORDER BY "
                "to_jsonb(t)::text)::text, '[]')) FROM public.{} t"
            ).format(sql.Identifier(tabla))
            fila = conn.execute(consulta).fetchone()
            assert fila is not None
            resultado[str(tabla)] = str(fila[0])
        return resultado


def _reset_tenant(url: str) -> None:
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(
            "TRUNCATE TABLE "
            + ", ".join(_TABLAS_DOMINIO)
            + " RESTART IDENTITY CASCADE"
        )
        conn.execute(
            "INSERT INTO secciones (nombre, tipo) VALUES "
            "('Inventario General', 'GENERAL')"
        )
        conn.execute(
            "INSERT INTO secciones (nombre, tipo) VALUES "
            "('Sección Compartida', 'GENERAL')"
        )
        for nombre in _UMS_SEMILLA:
            conn.execute(
                "INSERT INTO ums (nombre) VALUES (%s)", (nombre,)
            )


def _seed_tenant(url: str, variante: str) -> None:
    """Siembra A/B en el MISMO orden: ids 1 y 2 quedan solapados con datos
    distintos; B añade ids exclusivos 3/4 para selectores de path."""
    if variante == "a":
        materiales = [
            ("ISO-COMPARTIDO", "Material de A", "PZ"),
            ("ISO-A-2", "Solo A", "PZ"),
        ]
        equipos = [
            ("Unidad Compartida", "Unidad A"),
            ("Unidad Solo A", "Solo A"),
        ]
        inventario = [(2, 1, 5), (2, 2, 3)]
        movimientos = [(1, "Movimiento de A", "usuario-a")]
        actas = [(1, 1, 1, "Acta de A", "usuario-a")]
    else:
        materiales = [
            ("ISO-COMPARTIDO", "Material de B", "PZ"),
            ("ISO-B-2", "Solo B", "PZ"),
            ("ISO-B-3", "Exclusivo B 3", "PZ"),
            ("ISO-B-4", "Exclusivo B 4", "PZ"),
        ]
        equipos = [
            ("Unidad Compartida", "Unidad B"),
            ("Unidad Solo B", "Solo B"),
            ("Unidad Exclusiva B", "Exclusiva B"),
        ]
        inventario = [(2, 1, 9), (2, 2, 4), (2, 3, 7)]
        movimientos = [
            (1, "Movimiento de B", "usuario-b"),
            (3, "Movimiento exclusivo B", "usuario-b-exclusivo"),
        ]
        actas = [
            (1, 1, 1, "Acta de B", "usuario-b"),
            (2, 3, 3, "Acta B exclusiva", "usuario-b-exclusivo"),
        ]

    with psycopg.connect(url, autocommit=True) as conn:
        for codigo, descripcion, u_m in materiales:
            conn.execute(
                "INSERT INTO catalogo_materiales "
                "(codigo, descripcion, u_m) VALUES (%s, %s, %s)",
                (codigo, descripcion, u_m),
            )
        for nombre, descripcion in equipos:
            conn.execute(
                "INSERT INTO equipos (nombre, descripcion) "
                "VALUES (%s, %s)",
                (nombre, descripcion),
            )
        for almacen, material, stock in inventario:
            conn.execute(
                "INSERT INTO inventario_almacen "
                "(almacen_id, material_id, stock_actual) "
                "VALUES (%s, %s, %s)",
                (almacen, material, stock),
            )
        for equipo_id, observaciones, usuario in movimientos:
            fila = conn.execute(
                "INSERT INTO movimientos_cabecera "
                "(tipo_movimiento, estado, usuario, origen_almacen_id, "
                "destino_equipo_id, observaciones) "
                "VALUES ('TEAMS', 'BORRADOR', %s, 2, %s, %s) RETURNING id",
                (usuario, equipo_id, observaciones),
            ).fetchone()
            assert fila is not None
            conn.execute(
                "INSERT INTO movimientos_detalle "
                "(movimiento_id, material_id, cantidad, origen_almacen_id) "
                "VALUES (%s, 1, 1, 2)",
                (fila[0],),
            )
        for movimiento, equipo_snapshot, material, descripcion, usuario in actas:
            snapshot = {
                "destino_equipo": {
                    "equipo_id": equipo_snapshot,
                    "nombre": "Unidad Compartida",
                },
                "usuario": usuario,
                "items": [
                    {
                        "material_id": material,
                        "codigo": "ISO-COMPARTIDO",
                        "descripcion": descripcion,
                        "u_m": "PZ",
                        "cantidad": "1.000",
                        "origen": {
                            "almacen_id": 2,
                            "nombre": "Sección Compartida",
                        },
                    }
                ],
            }
            conn.execute(
                "INSERT INTO actas_reportes "
                "(tipo, movimiento_id, snapshot) "
                "VALUES ('ENTREGA', %s, %s::jsonb)",
                (movimiento, json.dumps(snapshot)),
            )


@dataclass
class _World:
    context: AuthContext
    info: dict[str, Any]
    organizations: dict[str, str]
    accounts: dict[str, Any]
    tenant_a_native: str
    tenant_b_native: str
    control_native: str
    clients: list[AuthenticatedClient]
    tenant_spy: Any

    async def client(self, login: str) -> AuthenticatedClient:
        client = AuthenticatedClient(self.context, login)
        await client.authenticate()
        self.clients.append(client)
        return client

    async def aclose(self) -> None:
        for client in self.clients:
            await client.aclose()

    def checkout_count(self) -> int:
        return int(self.tenant_spy.checkouts)

    def set_org(self, tenant: str, **fields: Any) -> None:
        assignments = ", ".join(f"{key} = %s" for key in fields)
        params = tuple(fields.values()) + (self.organizations[tenant],)
        _sql(
            self.control_native,
            f"UPDATE organizations SET {assignments}, updated_at = now() "
            "WHERE id = %s",
            params,
        )

    def set_account_active(self, login: str, active: bool) -> None:
        _sql(
            self.control_native,
            "UPDATE accounts SET active = %s WHERE login = %s",
            (active, login),
        )

    def expire_session(self, client: AuthenticatedClient) -> None:
        token = client.cookies.get("p2_session")
        assert token is not None
        _sql(
            self.control_native,
            "UPDATE sessions SET expires_at = now() - interval '1 minute' "
            "WHERE token_hash = %s",
            (hash_opaque_token(token),),
        )

    def revoke_session(self, client: AuthenticatedClient) -> None:
        token = client.cookies.get("p2_session")
        assert token is not None
        _sql(
            self.control_native,
            "UPDATE sessions SET revoked_at = now() WHERE token_hash = %s",
            (hash_opaque_token(token),),
        )


@pytest.fixture(scope="module")
def entorno_t22(
    tmp_path_factory: pytest.TempPathFactory,
) -> Iterator[dict[str, Any]]:
    if pg_tool("initdb") is None or pg_tool("pg_ctl") is None:
        pytest.skip("binarios de PostgreSQL no disponibles")

    with crear_entorno_aislado() as info:
        with psycopg.connect(info["admin_url"], autocommit=True) as conn:
            conn.execute("CREATE DATABASE p2_test TEMPLATE dms_t_tpl")
        legacy = (
            f"postgresql://p2admin@/p2_test?host={info['sock']}"
        )
        yield {**info, "legacy_native_url": legacy}


@pytest.fixture
async def world(
    entorno_t22: dict[str, Any],
    tmp_path: Any,
    tenant_access_spy: Any,
) -> AsyncIterator[_World]:
    context = AuthContext(entorno_t22, tmp_path)
    async with context:
        admin_a = context.account("iso-admin-a", role="OA", tenant="a")
        admin_b = context.account("iso-admin-b", role="OA", tenant="b")
        sz_a = context.account("iso-sz-a", role="SZ", tenant="a")
        sz_b = context.account("iso-sz-b", role="SZ", tenant="b")
        context.account("iso-pa", role="PA")
        for login in ("iso-sz-a", "iso-sz-b"):
            context.grant(
                login,
                "inv_general.ver",
                "unidades.ver",
                "unidad_inv.ver",
                "transferencias.operar",
                "reportes.ver",
            )
        _reset_tenant(entorno_t22["legacy_native_url"])
        _reset_tenant(entorno_t22["tenant_b_native_url"])
        _seed_tenant(entorno_t22["legacy_native_url"], "a")
        _seed_tenant(entorno_t22["tenant_b_native_url"], "b")
        context.assign_unit("iso-sz-a", 1, tenant="a")
        context.assign_unit("iso-sz-b", 1, tenant="b")

        world = _World(
            context=context,
            info=entorno_t22,
            organizations=dict(context.organizations),
            accounts={
                "admin_a": admin_a,
                "admin_b": admin_b,
                "sz_a": sz_a,
                "sz_b": sz_b,
            },
            tenant_a_native=entorno_t22["legacy_native_url"],
            tenant_b_native=entorno_t22["tenant_b_native_url"],
            control_native=context.control_native,
            clients=[],
            tenant_spy=tenant_access_spy,
        )
        try:
            yield world
        finally:
            await world.aclose()


def _code(response: Response) -> str:
    return str(response.json()["error"]["code"])


async def test_REQ_ISO_002_AC_TENANT_005_lectura_solapada(
    world: _World,
) -> None:
    """AC-ISO-002.1 / AC-TENANT-005.1: A y B comparten códigos, ids, nombre
    de Unidad y folio de acta, pero cada uno lee exclusivamente sus datos."""
    fingerprint_b = _fingerprint(world.tenant_b_native)
    a = await world.client("iso-admin-a")
    b = await world.client("iso-admin-b")

    shared_a = await a.get(
        "/api/v1/catalogo", params={"buscar": "ISO-COMPARTIDO"}
    )
    shared_b = await b.get(
        "/api/v1/catalogo", params={"buscar": "ISO-COMPARTIDO"}
    )
    assert shared_a.status_code == shared_b.status_code == 200
    assert [
        m["descripcion"] for m in shared_a.json()["materiales"]
    ] == ["Material de A"]
    assert [
        m["descripcion"] for m in shared_b.json()["materiales"]
    ] == ["Material de B"]

    material_a = await a.get("/api/v1/catalogo/2")
    material_b = await b.get("/api/v1/catalogo/2")
    assert material_a.status_code == material_b.status_code == 200
    assert material_a.json()["codigo"] == "ISO-A-2"
    assert material_b.json()["codigo"] == "ISO-B-2"

    solo_b = await a.get("/api/v1/catalogo/3")
    assert solo_b.status_code == 404
    assert _code(solo_b) == "BUSINESS_RULE_VIOLATION"
    assert (await b.get("/api/v1/catalogo/3")).json()["codigo"] == "ISO-B-3"

    stock_a = await a.get("/api/v1/inventario/secciones/2")
    stock_b = await b.get("/api/v1/inventario/secciones/2")
    assert stock_a.status_code == stock_b.status_code == 200
    assert {
        fila["material_id"]: fila["stock_actual"]
        for fila in stock_a.json()
    } == {1: 5, 2: 3}
    assert {
        fila["material_id"]: fila["stock_actual"]
        for fila in stock_b.json()
    } == {1: 9, 2: 4, 3: 7}

    equipo_a = await a.get("/api/v1/equipos/1")
    equipo_b = await b.get("/api/v1/equipos/1")
    assert equipo_a.status_code == equipo_b.status_code == 200
    assert equipo_a.json()["nombre"] == equipo_b.json()["nombre"]
    assert equipo_a.json()["descripcion"] == "Unidad A"
    assert equipo_b.json()["descripcion"] == "Unidad B"

    unidad_exclusiva = await a.get("/api/v1/equipos/3")
    assert unidad_exclusiva.status_code == 404
    assert (
        await b.get("/api/v1/equipos/3")
    ).json()["descripcion"] == "Exclusiva B"

    movimiento_a = await a.get("/api/v1/movimientos/1")
    movimiento_b = await b.get("/api/v1/movimientos/1")
    assert movimiento_a.status_code == movimiento_b.status_code == 200
    assert movimiento_a.json()["usuario"] == "usuario-a"
    assert movimiento_b.json()["usuario"] == "usuario-b"

    movimiento_exclusivo = await a.get("/api/v1/movimientos/2")
    assert movimiento_exclusivo.status_code == 404
    assert _code(movimiento_exclusivo) == "MOVIMIENTO_NOT_FOUND"
    assert (
        await b.get("/api/v1/movimientos/2")
    ).json()["usuario"] == "usuario-b-exclusivo"

    acta_a = await a.get(
        "/api/v1/reportes/entrega", params={"acta_id": 1}
    )
    acta_b = await b.get(
        "/api/v1/reportes/entrega", params={"acta_id": 1}
    )
    assert acta_a.status_code == acta_b.status_code == 200
    assert acta_a.json()["actas"][0]["items"][0]["descripcion"] == (
        "Acta de A"
    )
    assert acta_b.json()["actas"][0]["items"][0]["descripcion"] == (
        "Acta de B"
    )
    exclusiva_a = await a.get(
        "/api/v1/reportes/entrega", params={"acta_id": 2}
    )
    assert exclusiva_a.status_code == 200
    assert exclusiva_a.json()["actas"] == []
    assert (
        await b.get("/api/v1/reportes/entrega", params={"acta_id": 2})
    ).json()["actas"][0]["items"][0]["descripcion"] == "Acta B exclusiva"

    assert _fingerprint(world.tenant_b_native) == fingerprint_b


async def test_REQ_ISO_002_AC_TENANT_004_escritura_y_selectores_forjados(
    world: _World,
) -> None:
    """AC-TENANT-004.1 / AC-ISO-003.1 / AC-RBAC-005.1: escrituras,
    capacidades de plataforma y selectores forjados de header, path, query y
    body nunca alcanzan B ni cambian su checksum."""
    fingerprint_b = _fingerprint(world.tenant_b_native)
    a = await world.client("iso-admin-a")
    b = await world.client("iso-admin-b")

    actualizado = await a.patch(
        "/api/v1/catalogo/1",
        json={"descripcion": "Material de A actualizado"},
    )
    assert actualizado.status_code == 200, actualizado.text
    assert (
        await a.get("/api/v1/catalogo/1")
    ).json()["descripcion"] == "Material de A actualizado"

    creado = await a.post(
        "/api/v1/catalogo",
        json={
            "codigo": "ISO-CREADO-A",
            "descripcion": "Creado solo en A",
            "u_m": "PZ",
        },
    )
    assert creado.status_code == 201, creado.text
    nuevo_id = creado.json()["id_lista"]

    forjado_header = await a.get(
        "/api/v1/catalogo/1", headers=_ORG_HEADERS
    )
    assert forjado_header.status_code == 200
    assert forjado_header.json()["descripcion"] == (
        "Material de A actualizado"
    )

    forjado_query = await a.get(
        "/api/v1/catalogo/1", params=_ORG_QUERY
    )
    assert forjado_query.status_code == 200
    assert forjado_query.json()["descripcion"] == (
        "Material de A actualizado"
    )

    forjado_body = await a.post(
        "/api/v1/catalogo",
        json={
            "codigo": "ISO-FORJADO-A",
            "descripcion": "Payload con selectores",
            "u_m": "PZ",
            **_ORG_BODY,
        },
    )
    assert forjado_body.status_code == 422

    forjado_patch = await a.patch(
        "/api/v1/catalogo/1",
        json={"descripcion": "No debe aplicarse", **_ORG_BODY},
    )
    assert forjado_patch.status_code == 422
    assert (
        await a.get("/api/v1/catalogo/1")
    ).json()["descripcion"] == "Material de A actualizado"

    forjado_path = await a.patch(
        "/api/v1/catalogo/4", json={"descripcion": "Intento sobre B"}
    )
    assert forjado_path.status_code == 404

    forjado_unidad = await a.patch(
        "/api/v1/equipos/3", json={"nombre": "Intento sobre B"}
    )
    assert forjado_unidad.status_code == 404

    transferencia_forjada = await a.post(
        "/api/v1/movimientos",
        json={
            "tipo_movimiento": "TEAMS",
            "origen_almacen_id": 2,
            "destino_equipo_id": 3,
            "detalle": [{"material_id": 1, "cantidad": 1}],
        },
    )
    assert transferencia_forjada.status_code == 422
    assert _code(transferencia_forjada) == "BUSINESS_RULE_VIOLATION"

    plataforma = await a.get("/api/v1/plataforma/organizaciones")
    assert plataforma.status_code == 403
    assert _code(plataforma) == "PERMISSION_DENIED"
    plataforma_b = await a.patch(
        f"/api/v1/plataforma/organizaciones/{world.organizations['b']}/estado",
        json={"state": "SUSPENDED"},
    )
    assert plataforma_b.status_code == 403
    assert _code(plataforma_b) == "PERMISSION_DENIED"
    assert _sql(
        world.control_native,
        "SELECT state FROM organizations WHERE id = %s",
        (world.organizations["b"],),
    ) == [("ACTIVE",)]
    assert (
        world.organizations["b"]
        not in world.context.resolver.cache.snapshot()
    )

    assert (
        await b.get("/api/v1/catalogo/1")
    ).json()["descripcion"] == "Material de B"
    assert (
        await b.get(f"/api/v1/catalogo/{nuevo_id}")
    ).json()["codigo"] == "ISO-B-3"
    assert (
        await b.get("/api/v1/catalogo/4")
    ).json()["descripcion"] == "Exclusivo B 4"
    assert (
        await b.get("/api/v1/equipos/3")
    ).json()["nombre"] == "Unidad Exclusiva B"

    fingerprint_a = _fingerprint(world.tenant_a_native)
    b_actualizado = await b.patch(
        "/api/v1/catalogo/1",
        json={"descripcion": "Material de B actualizado"},
    )
    assert b_actualizado.status_code == 200, b_actualizado.text
    assert _fingerprint(world.tenant_a_native) == fingerprint_a
    assert _fingerprint(world.tenant_b_native) != fingerprint_b


async def test_REQ_ISO_002_identidad_desactivada_sesion_expirada_y_revocada(
    world: _World,
) -> None:
    """AC-ISO-005.1 / AC-AUTHN-004.1/007.1: identidad desactivada, sesión
    expirada o revocada se rechazan antes de abrir cualquier conexión."""
    a = await world.client("iso-admin-a")
    b = await world.client("iso-admin-b")
    fingerprint_b = _fingerprint(world.tenant_b_native)

    world.set_account_active("iso-admin-a", False)
    desactivada = await a.get("/api/v1/catalogo/1")
    assert desactivada.status_code == 401
    assert _code(desactivada) == "SESSION_INVALID"
    assert world.checkout_count() == 0
    world.set_account_active("iso-admin-a", True)

    world.expire_session(b)
    expirada = await b.get("/api/v1/catalogo/1")
    assert expirada.status_code == 401
    assert _code(expirada) == "SESSION_INVALID"
    assert world.checkout_count() == 0

    b2 = await world.client("iso-admin-b")
    world.revoke_session(b2)
    revocada = await b2.get("/api/v1/catalogo/1")
    assert revocada.status_code == 401
    assert _code(revocada) == "SESSION_INVALID"
    assert world.checkout_count() == 0

    sano = await a.get("/api/v1/catalogo/1")
    assert sano.status_code == 200
    assert sano.json()["descripcion"] == "Material de A"
    assert world.checkout_count() == 1
    assert _fingerprint(world.tenant_b_native) == fingerprint_b


async def test_REQ_ISO_002_scope_de_unidad_forjado(
    world: _World,
) -> None:
    """AC-ISO-002.1 / AC-ROUTE-001.1: el scope de Unidad se resuelve solo en
    la base del tenant del principal; ids de B no se alcanzan."""
    fingerprint_b = _fingerprint(world.tenant_b_native)
    sz = await world.client("iso-sz-a")
    b = await world.client("iso-admin-b")

    asignada = await sz.get("/api/v1/equipos/1")
    assert asignada.status_code == 200
    assert asignada.json()["descripcion"] == "Unidad A"
    assert (
        await sz.get("/api/v1/equipos/1/inventario")
    ).status_code == 200

    no_asignada = await sz.get("/api/v1/equipos/2")
    assert no_asignada.status_code == 403
    assert _code(no_asignada) == "AUTHORIZATION_FAILED"
    assert (
        await sz.get("/api/v1/equipos/2/inventario")
    ).status_code == 403

    forjada_existente = await sz.post(
        "/api/v1/movimientos",
        json={
            "tipo_movimiento": "TEAMS",
            "origen_almacen_id": 2,
            "destino_equipo_id": 2,
            "detalle": [{"material_id": 1, "cantidad": 1}],
        },
    )
    assert forjada_existente.status_code == 403

    forjada_inexistente = await sz.post(
        "/api/v1/movimientos",
        json={
            "tipo_movimiento": "TEAMS",
            "origen_almacen_id": 2,
            "destino_equipo_id": 3,
            "detalle": [{"material_id": 1, "cantidad": 1}],
        },
    )
    assert forjada_inexistente.status_code == 422
    assert _code(forjada_inexistente) == "BUSINESS_RULE_VIOLATION"

    propia = await sz.post(
        "/api/v1/movimientos",
        json={
            "tipo_movimiento": "TEAMS",
            "origen_almacen_id": 2,
            "destino_equipo_id": 1,
            "detalle": [{"material_id": 1, "cantidad": 1}],
        },
    )
    assert propia.status_code == 201, propia.text
    assert propia.json()["usuario"] == "iso-sz-a"

    movimiento_a = await sz.get(
        f"/api/v1/movimientos/{propia.json()['id']}"
    )
    assert movimiento_a.status_code == 200
    assert movimiento_a.json()["usuario"] == "iso-sz-a"
    assert (
        await b.get(f"/api/v1/movimientos/{propia.json()['id']}")
    ).json()["usuario"] == "usuario-b-exclusivo"

    assert _fingerprint(world.tenant_b_native) == fingerprint_b


async def test_REQ_ISO_002_fallo_cerrado_sin_tenant_por_defecto(
    world: _World,
) -> None:
    """AC-ROUTE-002.1/004.1/004.2: caída de control, mapeo ausente, tenant no
    ACTIVE y base inalcanzable fallan cerrado; A sigue operando y no hay
    fallback a una base por defecto."""
    a = await world.client("iso-admin-a")
    b = await world.client("iso-admin-b")
    assert (await b.get("/api/v1/catalogo/1")).status_code == 200
    fingerprint_b = _fingerprint(world.tenant_b_native)
    checkouts = world.checkout_count()

    bad_engine = create_async_engine(
        "postgresql+psycopg://p2admin@/dms_ctl_test?host="
        + world.info["sock"]
        + "-inexistente",
        poolclass=NullPool,
    )
    bad_sm = async_sessionmaker(bad_engine, expire_on_commit=False)

    async def control_caido() -> AsyncIterator[Any]:
        async with bad_sm() as session:
            yield session

    previous = app.dependency_overrides[get_control_session]
    app.dependency_overrides[get_control_session] = control_caido
    try:
        caida = await a.get("/api/v1/catalogo/1")
    finally:
        app.dependency_overrides[get_control_session] = previous
        await bad_engine.dispose()
    assert caida.status_code == 503
    assert _code(caida) == "CONTROL_UNAVAILABLE"
    assert world.checkout_count() == checkouts

    organization = world.accounts["admin_a"].organization_id
    assert organization is not None
    with psycopg.connect(world.control_native, autocommit=True) as conn:
        conn.execute("SET session_replication_role = replica")
        conn.execute(
            "UPDATE accounts SET organization_id = %s WHERE login = %s",
            (str(uuid4()), "iso-admin-a"),
        )
    try:
        sin_mapeo = await a.get("/api/v1/catalogo/1")
    finally:
        with psycopg.connect(world.control_native, autocommit=True) as conn:
            conn.execute("SET session_replication_role = replica")
            conn.execute(
                "UPDATE accounts SET organization_id = %s WHERE login = %s",
                (organization, "iso-admin-a"),
            )
    assert sin_mapeo.status_code == 403
    assert _code(sin_mapeo) == "TENANT_NOT_REGISTERED"
    assert world.checkout_count() == checkouts

    for estado in (
        "SUSPENDED",
        "PENDING_ADMIN_ACTIVATION",
        "PROVISIONING",
        "FAILED",
    ):
        antes = world.checkout_count()
        world.set_org("b", state=estado)
        no_activo = await b.get("/api/v1/catalogo/1")
        assert no_activo.status_code == 403
        assert _code(no_activo) == "TENANT_NOT_ACTIVE"
        assert world.organizations["b"] not in world.context.resolver.cache.snapshot()
        assert world.checkout_count() == antes
        assert (await a.get("/api/v1/catalogo/1")).status_code == 200
    world.set_org("b", state="ACTIVE")
    assert (await b.get("/api/v1/catalogo/1")).status_code == 200

    world.set_org("b", db_host="/noexiste")
    inalcanzable = await b.get("/api/v1/catalogo/1")
    assert inalcanzable.status_code == 503
    assert _code(inalcanzable) == "TENANT_UNAVAILABLE"
    assert world.organizations["b"] not in world.context.resolver.cache.snapshot()
    assert (await a.get("/api/v1/catalogo/1")).status_code == 200
    world.set_org("b", db_host=world.info["sock"])

    _sql(
        world.tenant_b_native,
        "UPDATE alembic_version SET version_num = '9999_desconocida'",
    )
    try:
        revision = await b.get("/api/v1/catalogo/1")
    finally:
        _sql(
            world.tenant_b_native,
            "UPDATE alembic_version SET version_num = %s",
            (EXPECTED_TENANT_REVISION,),
        )
    assert revision.status_code == 503
    assert _code(revision) == "TENANT_SCHEMA_MISMATCH"
    assert (await a.get("/api/v1/catalogo/1")).status_code == 200
    assert _fingerprint(world.tenant_b_native) == fingerprint_b


async def test_REQ_ISO_002_api_directa_y_plataforma_sin_contexto(
    world: _World,
) -> None:
    """AC-RBAC-012.1 / AC-ROUTE-001.1: acceso anónimo, X-Actor forjado y PA
    no obtienen contexto operativo ni abren conexiones de tenant."""
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://localhost",
        headers={"Origin": "http://localhost:5173"},
    ) as anonimo:
        sin_sesion = await anonimo.get("/api/v1/catalogo/1")
        con_actor_forjado = await anonimo.get(
            "/api/v1/catalogo/1", headers={"X-Actor": "iso-admin-b"}
        )
    assert sin_sesion.status_code == 401
    assert _code(sin_sesion) == "AUTHENTICATION_REQUIRED"
    assert con_actor_forjado.status_code == 401
    assert _code(con_actor_forjado) == "AUTHENTICATION_REQUIRED"
    assert world.checkout_count() == 0

    pa = await world.client("iso-pa")
    plataforma = await pa.get("/api/v1/catalogo/1")
    assert plataforma.status_code == 403
    assert _code(plataforma) == "PERMISSION_DENIED"
    assert world.checkout_count() == 0

    health = await pa.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}
    assert world.checkout_count() == 0


async def test_REQ_ISO_002_concurrencia_y_reuso_secuencial(
    world: _World,
) -> None:
    """AC-ROUTE-003.1/.2 y AC-ISO-004.1: concurrencia y reuso del pool no
    mezclan contexto; cada respuesta contiene solo datos de su tenant."""
    fingerprint_b = _fingerprint(world.tenant_b_native)
    a = await world.client("iso-admin-a")
    b = await world.client("iso-admin-b")

    async def leer(indice: int) -> tuple[str, str, str]:
        cliente, esperado = (
            (a, "Material de A") if indice % 2 == 0 else (b, "Material de B")
        )
        respuesta = await cliente.get("/api/v1/catalogo/1")
        assert respuesta.status_code == 200, respuesta.text
        return (
            "A" if indice % 2 == 0 else "B",
            respuesta.json()["descripcion"],
            esperado,
        )

    resultados = await asyncio.gather(*(leer(i) for i in range(40)))
    for tenant, observado, esperado in resultados:
        assert observado == esperado, tenant

    secuencia = []
    for cliente, esperado in (
        (a, "Material de A"),
        (b, "Material de B"),
        (a, "Material de A"),
        (b, "Material de B"),
    ):
        respuesta = await cliente.get("/api/v1/catalogo/1")
        assert respuesta.status_code == 200
        secuencia.append(respuesta.json()["descripcion"])
        assert secuencia[-1] == esperado

    snapshot = world.context.resolver.cache.snapshot()
    assert set(snapshot) == {
        world.organizations["a"],
        world.organizations["b"],
    }
    assert len(set(snapshot.values())) == 2
    assert _fingerprint(world.tenant_b_native) == fingerprint_b
