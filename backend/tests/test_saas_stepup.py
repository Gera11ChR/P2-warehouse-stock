"""T02 destructive step-up against the suite's disposable PostgreSQL cluster."""

import psycopg
from psycopg import sql

from app.auth.permissions import ROUTE_MFA
from app.auth.sessions import SESSION_COOKIE_NAME
from app.auth.tokens import hash_opaque_token
from tests.helpers.authenticated import AuthContext, AuthenticatedClient
from tests.helpers.fabrica import (
    ALMACEN_GENERAL,
    borrador_teams,
    carga_inicial,
    crear_equipo,
    crear_material,
    fibra_carga_inicial,
    inventario_fo,
    procesar,
    stock_seccion,
)


def _expire_elevation(admin: AuthenticatedClient) -> None:
    token_hash = hash_opaque_token(admin.cookies[SESSION_COOKIE_NAME])
    updated = admin.context.execute(
        "UPDATE sessions SET elevated_until = now() - interval '1 second' "
        "WHERE token_hash = %s AND revoked_at IS NULL RETURNING 1",
        (token_hash,),
    )
    assert updated == [(1,)]


def _fingerprint(context: AuthContext) -> dict[str, str]:
    """Hash tenant rows, including valuation and the append-only ledger."""
    tables = (
        "catalogo_materiales",
        "inventario_almacen",
        "inventario_fibra",
        "inventario_equipos",
        "movimientos_cabecera",
        "movimientos_detalle",
        "equipos",
        "equipos_integrantes",
        "auditoria_eventos",
        "actas_reportes",
        "operaciones_idempotencia",
    )
    result: dict[str, str] = {}
    with psycopg.connect(context.info["legacy_native_url"]) as connection:
        for table in tables:
            row = connection.execute(sql.SQL(
                "SELECT md5(COALESCE(jsonb_agg(to_jsonb(t) ORDER BY "
                "to_jsonb(t)::text)::text, '[]')) FROM public.{} AS t"
            ).format(sql.Identifier(table))).fetchone()
            assert row is not None
            result[table] = row[0]
    return result


def test_STEP_001_4_exact_route_set() -> None:
    assert ROUTE_MFA == {
        ("POST", "/api/v1/usuarios"),
        ("PATCH", "/api/v1/usuarios/{account_id}"),
        ("PUT", "/api/v1/permisos/{account_id}"),
        ("POST", "/api/v1/plataforma/organizaciones"),
        ("PATCH", "/api/v1/plataforma/organizaciones/{organizacion_id}/estado"),
        ("GET", "/api/v1/plataforma/auditoria"),
        ("POST", "/api/v1/ajustes/stock-almacen"),
        ("POST", "/api/v1/fibra/ajuste"),
        ("PATCH", "/api/v1/fibra/materiales/{material_id}"),
        ("DELETE", "/api/v1/fibra/materiales/{material_id}"),
        ("POST", "/api/v1/inventario/mover"),
        ("POST", "/api/v1/movimientos/{movimiento_id}/cancelar"),
        ("DELETE", "/api/v1/equipos/{equipo_id}"),
    }


async def test_STEP_001_destructive_routes_deny_then_allow_elevated_oa(
    client_admin: AuthenticatedClient,
) -> None:
    admin = client_admin
    # clean_db conserva secciones de otros tests; mover requiere una sola GENERAL activa.
    with psycopg.connect(admin.context.info["legacy_native_url"]) as connection:
        connection.execute(
            "UPDATE secciones SET is_active = FALSE "
            "WHERE tipo = 'GENERAL' AND is_active = TRUE AND almacen_id <> %s",
            (ALMACEN_GENERAL,),
        )
    material = await crear_material(admin, descripcion="Material Step-Up")
    material_id = material["id_lista"]
    await carga_inicial(admin, material_id=material_id, cantidad=30)
    await fibra_carga_inicial(admin, material_id=material_id, cantidad=15)

    fo_delete = await crear_material(admin, descripcion="Material Step-Up Baja FO")
    fo_delete_id = fo_delete["id_lista"]
    await fibra_carga_inicial(admin, material_id=fo_delete_id, cantidad=4)

    team = await crear_equipo(admin, nombre="Unidad Step-Up Transferencia")
    unit = await crear_equipo(admin, nombre="Unidad Step-Up Baja")
    movement = await borrador_teams(
        admin,
        almacen_id=ALMACEN_GENERAL,
        equipo_id=team["equipo_id"],
        material_id=material_id,
        cantidad=5,
    )
    confirmed = await procesar(admin, movement["id"])
    assert confirmed["estado"] == "CONFIRMADO"

    requests = [
        ("POST", "/api/v1/ajustes/stock-almacen", {"json": {
            "almacen_id": ALMACEN_GENERAL, "material_id": material_id,
            "nuevo_stock": 20,
        }}, 200, "inventario_almacen"),
        ("POST", "/api/v1/fibra/ajuste", {"json": {
            "material_id": material_id, "nuevo_stock": 12,
        }}, 200, "inventario_fibra"),
        ("PATCH", f"/api/v1/fibra/materiales/{material_id}", {"json": {
            "stock_actual": 10, "valor_unitario": 8,
        }}, 200, "catalogo_materiales"),
        ("DELETE", f"/api/v1/fibra/materiales/{fo_delete_id}", {
            "params": {"motivo": "Baja administrativa Step-Up"},
        }, 204, "inventario_fibra"),
        ("POST", "/api/v1/inventario/mover", {"json": {
            "origen": "GENERAL", "destino": "FO", "material_id": material_id,
            "cantidad": 2,
        }}, 200, "inventario_almacen"),
        ("POST", f"/api/v1/movimientos/{movement['id']}/cancelar", {
            "json": {"motivo": "Reversión Step-Up"},
        }, 200, "movimientos_cabecera"),
        ("DELETE", f"/api/v1/equipos/{unit['equipo_id']}", {}, 204, "equipos"),
    ]

    _expire_elevation(admin)
    before = _fingerprint(admin.context)
    for method, path, kwargs, _, _ in requests:
        response = await admin.request(method, path, **kwargs)
        assert response.status_code == 403, (method, path, response.text)
        assert response.json()["error"]["code"] == "MFA_REQUIRED", (method, path)
        # MFA denials are audited in the control DB. Tenant rows must stay intact.
        assert _fingerprint(admin.context) == before, (method, path)

    elevation = await admin.elevate()
    assert elevation.status_code == 200, elevation.text
    for method, path, kwargs, status, table in requests:
        response = await admin.request(method, path, **kwargs)
        assert response.status_code == status, (method, path, response.text)
        after = _fingerprint(admin.context)
        assert after[table] != before[table], (method, path, table)
        before = after


async def test_STEP_001_4_additive_routes_require_no_elevation(
    client_admin: AuthenticatedClient,
) -> None:
    admin = client_admin
    material = await crear_material(admin, descripcion="Material Step-Up Aditivo")
    material_id = material["id_lista"]
    _expire_elevation(admin)

    await carga_inicial(admin, material_id=material_id, cantidad=3)
    await fibra_carga_inicial(admin, material_id=material_id, cantidad=4)
    response = await admin.post("/api/v1/inventario/sumar-cantidad", json={
        "destino": "GENERAL", "material_id": material_id, "cantidad": 2,
    })
    assert response.status_code == 200, response.text
    assert response.json()["stock_nuevo"] == 5
    assert (await stock_seccion(admin, ALMACEN_GENERAL))[material_id] == 5
    assert (await inventario_fo(admin))[material_id]["stock_actual"] == 4
