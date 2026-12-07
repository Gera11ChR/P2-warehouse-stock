"""Límites de clasificación S02 en fn_estado_stock y su exposición en las
lecturas de inventario (General, FO lista, FO post-PATCH y Unidad)."""

from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import text

from tests.helpers.fabrica import (
    borrador_teams,
    crear_equipo,
    crear_material,
    fibra_carga_inicial,
    inventario_equipo,
    inventario_fo,
    procesar,
)
from tests.helpers.migraciones import sql


@pytest.mark.parametrize(
    ("stock", "minimo", "estado"),
    [
        pytest.param("8.000", 8, "CRITICO", id="AC-HEALTH-001.1-igual"),
        pytest.param("8.001", 8, "BAJO", id="AC-HEALTH-001.1-sobre-minimo"),
        pytest.param("10.000", 8, "BAJO", id="AC-HEALTH-001.1-igual-al-umbral"),
        pytest.param("10.001", 8, "OPTIMO", id="AC-HEALTH-001.1-sobre-umbral"),
        pytest.param("0.000", 0, "CRITICO", id="AC-HEALTH-001.2-cero"),
        pytest.param("0.001", 0, "OPTIMO", id="AC-HEALTH-001.2-sobre-cero"),
        pytest.param("3.750", 3, "BAJO", id="AC-HEALTH-001.3-igual-al-umbral"),
        pytest.param("3.751", 3, "OPTIMO", id="AC-HEALTH-001.3-sobre-umbral"),
        pytest.param("0.000", None, "SIN_MINIMO", id="AC-HEALTH-002.1"),
    ],
)
def test_fn_estado_stock(stock: str, minimo: int | None, estado: str) -> None:
    assert sql(
        "SELECT fn_estado_stock(%s::NUMERIC, %s::INTEGER)",
        (Decimal(stock), minimo),
    ) == [(estado,)]


# ── API level (T06 / plan §3.1) ────────────────────────────────────────────
# El estado de stock lo dicta PostgreSQL (fn_estado_stock, migración 0032);
# las cuatro respuestas de inventario solo lo transportan.

GENERAL_KEYS = {
    "material_id",
    "codigo",
    "descripcion",
    "u_m",
    "stock_minimo",
    "stock_actual",
    "valor_unitario",
    "alerta_stock",
    "estado_stock",
}

FO_LIST_KEYS = GENERAL_KEYS

FO_MATERIAL_KEYS = GENERAL_KEYS | {"categoria", "categoria_id"}


async def _leer_seccion(
    client: AsyncClient, almacen_id: int = 1
) -> dict[int, dict]:
    resp = await client.get(f"/api/v1/inventario/secciones/{almacen_id}")
    assert resp.status_code == 200, resp.text
    return {f["material_id"]: f for f in resp.json()}


def _alerta(stock: int, minimo: int | None) -> bool:
    """Semántica PREVIA de `alerta_stock`, congelada por este test."""
    return stock <= minimo if minimo is not None else False


async def test_general_read_estado_stock_y_campos_previos_intactos(
    client_admin: AsyncClient,
) -> None:
    """AC-HEALTH-001/002 + AC-HEALTH-006.1: `GET /inventario/secciones/{id}`
    transporta el estado de `fn_estado_stock` (igual al mínimo, umbral ×1.25
    y sin mínimo) sin alterar `alerta_stock` ni ningún otro campo."""
    casos = [
        ("General Critico", 8, 8, "CRITICO"),
        ("General Bajo", 8, 10, "BAJO"),
        ("General Optimo", 8, 11, "OPTIMO"),
        ("General Sin Minimo", None, 5, "SIN_MINIMO"),
    ]
    esperado: dict[int, dict] = {}
    for descripcion, minimo, stock, estado in casos:
        material = await crear_material(
            client_admin,
            descripcion=descripcion,
            stock_minimo=minimo,
            stock_inicial=stock,
            seccion_id=1,
        )
        esperado[material["id_lista"]] = {
            "material_id": material["id_lista"],
            "codigo": None,
            "descripcion": descripcion,
            "u_m": "PZ",
            "stock_minimo": minimo,
            "stock_actual": stock,
            "valor_unitario": 1.0,
            "alerta_stock": _alerta(stock, minimo),
            "estado_stock": estado,
        }

    filas = await _leer_seccion(client_admin)
    for material_id, fila_esperada in esperado.items():
        fila = filas[material_id]
        assert set(fila) == GENERAL_KEYS
        assert fila == fila_esperada


async def test_fo_list_estado_stock_y_campos_previos_intactos(
    client_admin: AsyncClient,
) -> None:
    """AC-HEALTH-001/002 + AC-HEALTH-006.1: `GET /fibra` transporta el
    estado de `fn_estado_stock` en las mismas fronteras, sin alterar
    `alerta_stock` ni ningún otro campo."""
    casos = [
        ("FO Critico", 8, 8, "CRITICO"),
        ("FO Bajo", 8, 10, "BAJO"),
        ("FO Optimo", 8, 11, "OPTIMO"),
        ("FO Sin Minimo", None, 5, "SIN_MINIMO"),
    ]
    esperado: dict[int, dict] = {}
    for descripcion, minimo, stock, estado in casos:
        material = await crear_material(
            client_admin, descripcion=descripcion, stock_minimo=minimo
        )
        await fibra_carga_inicial(
            client_admin, material_id=material["id_lista"], cantidad=stock
        )
        esperado[material["id_lista"]] = {
            "material_id": material["id_lista"],
            "codigo": None,
            "descripcion": descripcion,
            "u_m": "PZ",
            "stock_minimo": minimo,
            "stock_actual": stock,
            "valor_unitario": 1.0,
            "alerta_stock": _alerta(stock, minimo),
            "estado_stock": estado,
        }

    filas = await inventario_fo(client_admin)
    for material_id, fila_esperada in esperado.items():
        fila = filas[material_id]
        assert set(fila) == FO_LIST_KEYS
        assert fila == fila_esperada


async def test_fo_patch_response_estado_stock_refleja_stock_y_minimo(
    client_admin: AsyncClient,
) -> None:
    """AC-HEALTH-001.1/003.1 + AC-HEALTH-006.1: la respuesta de
    `PATCH /fibra/materiales/{id}` obtiene su estado de `fn_estado_stock`
    con el stock refrescado y el mínimo vigente, sin tocar `alerta_stock`
    ni los demás campos."""
    material = await crear_material(
        client_admin, descripcion="FO Patch Estado", stock_minimo=8
    )
    await fibra_carga_inicial(
        client_admin, material_id=material["id_lista"], cantidad=8
    )
    url = f"/api/v1/fibra/materiales/{material['id_lista']}"

    # Igual al mínimo → CRITICO.
    resp = await client_admin.patch(url, json={"stock_actual": 10})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert set(body) == FO_MATERIAL_KEYS
    assert body == {
        "material_id": material["id_lista"],
        "codigo": None,
        "descripcion": "FO Patch Estado",
        "u_m": "PZ",
        "stock_minimo": 8,
        "stock_actual": 10,
        "valor_unitario": 1.0,
        "alerta_stock": False,
        "estado_stock": "BAJO",
        "categoria": None,
        "categoria_id": None,
    }

    # Sube el mínimo a 10 → stock 10 = mínimo → CRITICO (y alerta previa).
    resp = await client_admin.patch(url, json={"stock_minimo": 10})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["stock_minimo"] == 10
    assert body["stock_actual"] == 10
    assert body["alerta_stock"] is True
    assert body["estado_stock"] == "CRITICO"
    assert body["descripcion"] == "FO Patch Estado"

    # Sin mínimo → SIN_MINIMO y alerta previa false.
    resp = await client_admin.patch(url, json={"stock_minimo": None})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["stock_minimo"] is None
    assert body["stock_actual"] == 10
    assert body["alerta_stock"] is False
    assert body["estado_stock"] == "SIN_MINIMO"


async def test_unidad_read_estado_stock_usa_minimo_efectivo(
    client_admin: AsyncClient,
) -> None:
    """AC-HEALTH-003.1/003.2 + AC-HEALTH-006.1: el inventario de una Unidad
    usa `stock_minimo_efectivo` (override local con fallback al catálogo);
    cambiar la configuración local cambia el estado sin tocar el maestro."""
    material = await crear_material(
        client_admin,
        descripcion="Unidad Estado",
        stock_minimo=10,
        stock_inicial=100,
        seccion_id=1,
    )
    equipo = await crear_equipo(client_admin, nombre="Unidad Estado")
    borrador = await borrador_teams(
        client_admin,
        almacen_id=1,
        equipo_id=equipo["equipo_id"],
        material_id=material["id_lista"],
        cantidad=10,
    )
    await procesar(client_admin, borrador["id"])
    url = (
        f"/api/v1/equipos/{equipo['equipo_id']}"
        f"/inventario/{material['id_lista']}"
    )

    # Sin configuración local: fallback al mínimo del catálogo (10).
    fila = (await inventario_equipo(client_admin, equipo["equipo_id"]))[
        material["id_lista"]
    ]
    assert fila["stock_minimo"] == 10
    assert fila["stock_minimo_local"] is None
    assert fila["stock_minimo_efectivo"] == 10
    assert fila["alerta_stock"] is True
    assert fila["estado_stock"] == "CRITICO"

    # Override 5: stock 10 > 6.25 → OPTIMO.
    resp = await client_admin.patch(url, json={"stock_minimo_local": 5})
    assert resp.status_code == 200, resp.text
    fila = (await inventario_equipo(client_admin, equipo["equipo_id"]))[
        material["id_lista"]
    ]
    assert fila["stock_minimo"] == 10  # el maestro no cambia
    assert fila["stock_minimo_efectivo"] == 5
    assert fila["alerta_stock"] is False
    assert fila["estado_stock"] == "OPTIMO"

    # Override 8: stock 10 = 8 × 1.25 → BAJO.
    resp = await client_admin.patch(url, json={"stock_minimo_local": 8})
    assert resp.status_code == 200, resp.text
    fila = (await inventario_equipo(client_admin, equipo["equipo_id"]))[
        material["id_lista"]
    ]
    assert fila["stock_minimo_efectivo"] == 8
    assert fila["alerta_stock"] is False
    assert fila["estado_stock"] == "BAJO"

    # Override 10: stock 10 = mínimo → CRITICO.
    resp = await client_admin.patch(url, json={"stock_minimo_local": 10})
    assert resp.status_code == 200, resp.text
    fila = (await inventario_equipo(client_admin, equipo["equipo_id"]))[
        material["id_lista"]
    ]
    assert fila["stock_minimo_efectivo"] == 10
    assert fila["alerta_stock"] is True
    assert fila["estado_stock"] == "CRITICO"


async def test_general_fo_unidad_concuerdan_con_igual_stock_y_minimo(
    client_admin: AsyncClient,
) -> None:
    """AC-HEALTH-004.1: con el mismo stock y mínimo, General, FO y Unidad
    devuelven el mismo estado (se comprueba en las dos fronteras)."""
    minimo = 8
    equipo = await crear_equipo(client_admin, nombre="Unidad Concordancia")

    for stock, estado in ((8, "CRITICO"), (10, "BAJO")):
        general = await crear_material(
            client_admin,
            descripcion=f"Concuerda General {stock}",
            stock_minimo=minimo,
            stock_inicial=stock,
            seccion_id=1,
        )
        fo = await crear_material(
            client_admin,
            descripcion=f"Concuerda FO {stock}",
            stock_minimo=minimo,
        )
        await fibra_carga_inicial(
            client_admin, material_id=fo["id_lista"], cantidad=stock
        )
        unidad = await crear_material(
            client_admin,
            descripcion=f"Concuerda Unidad {stock}",
            stock_minimo=minimo,
            stock_inicial=100 + stock,
            seccion_id=1,
        )
        borrador = await borrador_teams(
            client_admin,
            almacen_id=1,
            equipo_id=equipo["equipo_id"],
            material_id=unidad["id_lista"],
            cantidad=stock,
        )
        await procesar(client_admin, borrador["id"])

        fila_general = (await _leer_seccion(client_admin))[general["id_lista"]]
        fila_fo = (await inventario_fo(client_admin))[fo["id_lista"]]
        fila_unidad = (
            await inventario_equipo(client_admin, equipo["equipo_id"])
        )[unidad["id_lista"]]

        for fila in (fila_general, fila_fo, fila_unidad):
            assert fila["stock_actual"] == stock
            assert fila["stock_minimo"] == minimo
        assert {
            fila_general["estado_stock"],
            fila_fo["estado_stock"],
            fila_unidad["estado_stock"],
        } == {estado}


_TABLAS_OPERATIVAS = (
    "secciones",
    "categorias",
    "ums",
    "catalogo_materiales",
    "equipos",
    "equipos_integrantes",
    "equipo_material_config",
    "inventario_almacen",
    "inventario_fibra",
    "inventario_equipos",
    "movimientos_cabecera",
    "movimientos_detalle",
    "operaciones_idempotencia",
    "auditoria_eventos",
    "stock_episodios_criticos",
)


async def _snapshot_operativo(session) -> dict[str, list[str]]:
    snapshot: dict[str, list[str]] = {}
    async with session.begin():
        for tabla in _TABLAS_OPERATIVAS:
            snapshot[tabla] = list(
                (
                    await session.execute(
                        text(
                            f"SELECT row_to_json(t)::text FROM {tabla} t "
                            "ORDER BY row_to_json(t)::text"
                        )
                    )
                )
                .scalars()
                .all()
            )
    return snapshot


async def test_lecturas_no_escriben_en_la_base(
    client_admin: AsyncClient, session
) -> None:
    """AC-HEALTH-006.1: las lecturas de General, FO y Unidad no escriben
    nada (ni stock, ni catálogo, ni auditoría, ni episodios)."""
    material = await crear_material(
        client_admin,
        descripcion="Lectura Inmutable",
        stock_minimo=10,
        stock_inicial=100,
        seccion_id=1,
    )
    await fibra_carga_inicial(
        client_admin, material_id=material["id_lista"], cantidad=10
    )
    equipo = await crear_equipo(client_admin, nombre="Unidad Lectura")
    borrador = await borrador_teams(
        client_admin,
        almacen_id=1,
        equipo_id=equipo["equipo_id"],
        material_id=material["id_lista"],
        cantidad=10,
    )
    await procesar(client_admin, borrador["id"])
    resp = await client_admin.patch(
        f"/api/v1/equipos/{equipo['equipo_id']}"
        f"/inventario/{material['id_lista']}",
        json={"stock_minimo_local": 8},
    )
    assert resp.status_code == 200, resp.text

    antes = await _snapshot_operativo(session)
    await _leer_seccion(client_admin)
    await inventario_fo(client_admin)
    await inventario_equipo(client_admin, equipo["equipo_id"])
    despues = await _snapshot_operativo(session)

    assert despues == antes
