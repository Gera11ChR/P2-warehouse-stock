"""S06/T01: cálculo, alcance y volumen en el clúster descartable."""

import json
from datetime import datetime
from decimal import Decimal
from time import perf_counter

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.auth.permissions import ROLE_DEFAULT_PERMISSIONS, ROLE_SZ, Permission
from app.config import REPORTES_TZ
from app.services import metricas
from tests.helpers.fabrica import (
    ajustar_stock,
    borrador_devol,
    borrador_teams,
    cancelar,
    procesar,
    sembrar_seguimiento_legado,
)

BASE = "/api/v1/metricas"
RUTAS = ("estado-stock", "cobertura", "valor-categoria")


async def _sql(session, consulta, **params):
    return await session.execute(text(consulta), params)


async def _general(session):
    return (await _sql(session, """
        SELECT almacen_id FROM secciones WHERE nombre = 'Inventario General'
    """)).scalar_one()


async def _seccion(session, nombre, activa=True):
    return (await _sql(session, """
        INSERT INTO secciones (nombre, tipo, is_active)
        VALUES (:nombre, 'GENERAL', :activa)
        ON CONFLICT (nombre) DO UPDATE SET is_active = excluded.is_active
        RETURNING almacen_id
    """, nombre=f"S06 {nombre}", activa=activa)).scalar_one()


async def _unidad(session, nombre, activa=True, *, identificador=None):
    return (await _sql(session, """
        INSERT INTO equipos (equipo_id, nombre, is_active)
        VALUES (coalesce(:id, nextval(pg_get_serial_sequence('equipos', 'equipo_id'))),
                :nombre, :activa)
        RETURNING equipo_id
    """, nombre=nombre, activa=activa, id=identificador)).scalar_one()


async def _material(
    session, codigo, minimo=None, *, categoria=None, precio=None, activo=True, descripcion=None,
):
    material = (await _sql(session, """
        INSERT INTO catalogo_materiales (codigo, descripcion, u_m, stock_minimo, categoria_id, is_active)
        VALUES (:codigo, :descripcion, 'PZ', :minimo, :categoria, :activo) RETURNING id_lista
    """, codigo=codigo, descripcion=descripcion if descripcion is not None else codigo,
        minimo=minimo, categoria=categoria, activo=activo)).scalar_one()
    if precio is not None:
        await _sql(session, """
            UPDATE catalogo_materiales SET valor_unitario = :precio WHERE id_lista = :id
        """, id=material, precio=precio)
    return material


async def _stock(session, origen, material, stock, *, almacen=None, unidad=None):
    sentencia = {
        "GENERAL": "INSERT INTO inventario_almacen (almacen_id, material_id, stock_actual) "
                   "VALUES (:almacen, :material, :stock)",
        "FO": "INSERT INTO inventario_fibra (material_id, stock_actual) VALUES (:material, :stock)",
        "UNIDAD": "INSERT INTO inventario_equipos (equipo_id, material_id, stock_actual) "
                  "VALUES (:unidad, :material, :stock)",
    }[origen]
    await _sql(session, sentencia, material=material, stock=stock, almacen=almacen, unidad=unidad)


def _params(unidad):
    return {"scope": "unidad", "equipo_id": unidad}


async def _respuesta(cliente, ruta, params=None):
    respuesta = await cliente.get(f"{BASE}/{ruta}", params=params)
    assert respuesta.status_code == 200, respuesta.text
    datos = json.loads(respuesta.content, parse_float=Decimal, parse_int=int)
    assert datetime.fromisoformat(datos["generated_at"]).utcoffset() is not None
    return datos


async def _rechazo(cliente, ruta, estado, params=None):
    respuesta = await cliente.get(f"{BASE}/{ruta}", params=params)
    assert respuesta.status_code == estado, respuesta.text
    assert respuesta.json().keys() == {"error"}


def _alerta(estado, origen, material, descripcion, *, almacen=None):
    return {
        "estado": estado, "origen": origen, "almacen_id": almacen,
        "material_id": material, "descripcion": descripcion,
    }


async def test_estado_stock_por_posicion(session, client_admin):
    general = await _general(session)
    inactiva = await _seccion(session, "Inactiva", False)
    unidad = await _unidad(session, "Stock Unidad")
    materiales_general = []
    for indice, (stock, minimo) in enumerate(((5, 10), (10, 10), (0, 0), (12, 10), (13, 10), (50, None))):
        material = await _material(session, f"General-{indice}", minimo)
        materiales_general.append(material)
        await _stock(session, "GENERAL", material, stock, almacen=general)
        if indice == 0:
            await _stock(session, "UNIDAD", material, 0, unidad=unidad)
            await _stock(session, "GENERAL", material, 1, almacen=inactiva)
    materiales_fo = []
    for indice, (stock, minimo) in enumerate(((2, 4), (5, 4), (100, 4))):
        material = await _material(session, f"FO-{indice}", minimo)
        materiales_fo.append(material)
        await _stock(session, "FO", material, stock)
    borrado = await _material(session, "Borrado", 10, activo=False)
    await _stock(session, "GENERAL", borrado, 1, almacen=general)
    await session.commit()

    datos = await _respuesta(client_admin, "estado-stock")
    assert datos.pop("generated_at")
    assert datos == {
        "scope": "general_fo", "equipo_id": None, "total": 8, "sin_minimo": 1,
        "estados": [
            {"estado": "CRITICO", "cantidad": 4, "porcentaje": Decimal("50.0")},
            {"estado": "BAJO", "cantidad": 2, "porcentaje": Decimal("25.0")},
            {"estado": "OPTIMO", "cantidad": 2, "porcentaje": Decimal("25.0")},
        ],
        "alertas": [
            _alerta("CRITICO", "FO", materiales_fo[0], "FO-0"),
            _alerta("CRITICO", "GENERAL", materiales_general[0], "General-0", almacen=general),
            _alerta("CRITICO", "GENERAL", materiales_general[1], "General-1", almacen=general),
            _alerta("CRITICO", "GENERAL", materiales_general[2], "General-2", almacen=general),
            _alerta("BAJO", "FO", materiales_fo[1], "FO-1"),
            _alerta("BAJO", "GENERAL", materiales_general[3], "General-3", almacen=general),
        ],
    }
    explicito = await _respuesta(client_admin, "estado-stock", {"scope": "general_fo"})
    explicito.pop("generated_at")
    assert explicito == datos


async def test_estado_stock_alertas_orden_y_una_fila_por_posicion(session, client_admin):
    primero, segundo = sorted((await _general(session), await _seccion(session, "Alertas")))
    a = await _material(session, "A", 10, descripcion="Cable")
    b = await _material(session, "B", 10, descripcion="Cable")
    zapata = await _material(session, "Zapata", 10)
    optimo = await _material(session, "Conector", 10)
    sin_minimo = await _material(session, "Sin mínimo")
    bajo = await _material(session, "Adaptador", 10)
    await _stock(session, "GENERAL", b, 0, almacen=primero)
    await _stock(session, "GENERAL", a, 10, almacen=segundo)
    await _stock(session, "GENERAL", a, 0, almacen=primero)
    await _stock(session, "FO", a, 10)
    await _stock(session, "FO", zapata, 0)
    await _stock(session, "FO", bajo, 12)
    await _stock(session, "FO", optimo, 20)
    await _stock(session, "FO", sin_minimo, 0)
    await session.commit()

    datos = await _respuesta(client_admin, "estado-stock")
    assert datos["sin_minimo"] == 1
    assert datos["alertas"] == [
        _alerta("CRITICO", "FO", a, "Cable"),
        _alerta("CRITICO", "GENERAL", a, "Cable", almacen=primero),
        _alerta("CRITICO", "GENERAL", b, "Cable", almacen=primero),
        _alerta("CRITICO", "GENERAL", a, "Cable", almacen=segundo),
        _alerta("CRITICO", "FO", zapata, "Zapata"),
        _alerta("BAJO", "FO", bajo, "Adaptador"),
    ]
    assert {estado["estado"]: estado["cantidad"] for estado in datos["estados"]} == {
        "CRITICO": 5, "BAJO": 1, "OPTIMO": 1,
    }


async def test_estado_stock_unidad_minimo_efectivo_y_patch(session, client_admin):
    unidad = await _unidad(session, "Unidad con alertas")
    otra = await _unidad(session, "Otra unidad")
    conector = await _material(session, "Conector", 4)
    roseta = await _material(session, "Roseta", 10)
    bobina = await _material(session, "Bobina", 1)
    sin_minimo = await _material(session, "Sin mínimo")
    inactivo = await _material(session, "Inactivo", 10, activo=False)
    sin_posicion = await _material(session, "Sin posición en Unidad", 10)
    posiciones = ((conector, 8), (roseta, Decimal("12.5")), (bobina, 0), (sin_minimo, 1), (inactivo, 0))
    for material, stock in posiciones:
        await _stock(session, "UNIDAD", material, stock, unidad=unidad)
    await _stock(session, "UNIDAD", conector, 3, unidad=otra)
    await _stock(session, "GENERAL", sin_posicion, 0, almacen=await _general(session))
    await _stock(session, "FO", sin_posicion, 0)
    await _sql(session, """
        INSERT INTO equipo_material_config (equipo_id, material_id, stock_minimo_local)
        VALUES (:unidad, :conector, 10), (:otra, :conector, 2),
               (:unidad, :roseta, NULL), (:unidad, :sin_posicion, 10)
    """, unidad=unidad, otra=otra, conector=conector, roseta=roseta, sin_posicion=sin_posicion)
    await session.commit()

    antes = await _respuesta(client_admin, "estado-stock", _params(unidad))
    antes.pop("generated_at")
    assert antes == {
        "scope": "unidad", "equipo_id": unidad, "total": 3, "sin_minimo": 1,
        "estados": [
            {"estado": "CRITICO", "cantidad": 2, "porcentaje": Decimal("66.7")},
            {"estado": "BAJO", "cantidad": 1, "porcentaje": Decimal("33.3")},
            {"estado": "OPTIMO", "cantidad": 0, "porcentaje": Decimal("0.0")},
        ],
        "alertas": [
            _alerta("CRITICO", "UNIDAD", bobina, "Bobina"),
            _alerta("CRITICO", "UNIDAD", conector, "Conector"),
            _alerta("BAJO", "UNIDAD", roseta, "Roseta"),
        ],
    }

    respuesta = await client_admin.patch(
        f"/api/v1/equipos/{unidad}/inventario/{conector}", json={"stock_minimo_local": 5},
    )
    assert respuesta.status_code == 200, respuesta.text
    despues = await _respuesta(client_admin, "estado-stock", _params(unidad))
    despues.pop("generated_at")
    assert despues == {
        **antes,
        "estados": [
            {"estado": estado, "cantidad": 1, "porcentaje": Decimal("33.3")}
            for estado in ("CRITICO", "BAJO", "OPTIMO")
        ],
        "alertas": [
            _alerta("CRITICO", "UNIDAD", bobina, "Bobina"),
            _alerta("BAJO", "UNIDAD", roseta, "Roseta"),
        ],
    }
    datos_otra = await _respuesta(client_admin, "estado-stock", _params(otra))
    assert datos_otra["equipo_id"] == otra
    assert (datos_otra["total"], datos_otra["sin_minimo"], datos_otra["alertas"]) == (1, 0, [])
    assert [estado["cantidad"] for estado in datos_otra["estados"]] == [0, 0, 1]


@pytest.mark.parametrize("sin_minimo", [0, 1])
async def test_estado_stock_sin_clasificados(session, client_admin, sin_minimo):
    if sin_minimo:
        await _stock(session, "FO", await _material(session, "Sin mínimo"), 50)
        await session.commit()
    datos = await _respuesta(client_admin, "estado-stock")
    assert datos["total"] == 0
    assert datos["sin_minimo"] == sin_minimo
    assert datos["alertas"] == []
    assert datos["estados"] == [
        {"estado": estado, "cantidad": 0, "porcentaje": None}
        for estado in ("CRITICO", "BAJO", "OPTIMO")
    ]


async def _transferir(cliente, almacen, unidad, material, cantidad):
    movimiento = await borrador_teams(
        cliente, almacen_id=almacen, equipo_id=unidad, material_id=material, cantidad=cantidad,
    )
    await procesar(cliente, movimiento["id"])
    return movimiento["id"]


async def _devolver(cliente, unidad, almacen, material, cantidad):
    movimiento = await borrador_devol(
        cliente, equipo_id=unidad, almacen_id=almacen, material_id=material, cantidad=cantidad,
    )
    await procesar(cliente, movimiento["id"])


async def _auditar_transferencia(session, movimiento, dias):
    await _sql(session, """
        INSERT INTO auditoria_eventos (tipo_accion, detalles, created_at)
        VALUES ('TEAMS_TRANSFERENCIA', json_build_object('movimiento_id', CAST(:movimiento AS integer)),
                now() - make_interval(days => :dias))
    """, movimiento=movimiento, dias=dias)


@pytest.fixture
async def cobertura_general(session, client_admin):
    general = await _general(session)
    otro = await _seccion(session, "Otro General")
    fo = (await _sql(session, "SELECT almacen_id FROM secciones WHERE tipo = 'FO'")).scalar_one()
    unidad = await _unidad(session, "Destino General")
    drop = await _material(session, "DROP")
    modem = await _material(session, "Módem", 10)
    agotado = await _material(session, "Agotado", 1)
    sin_salida = await _material(session, "Sin salida")
    inactivo = await _material(session, "Inactivo", 1, activo=False)
    await _stock(session, "FO", drop, 15600)
    await _stock(session, "GENERAL", modem, 270, almacen=general)
    await _stock(session, "GENERAL", modem, 61, almacen=otro)
    await _stock(session, "GENERAL", agotado, 30, almacen=general)
    await _stock(session, "GENERAL", sin_salida, 50, almacen=general)
    await _stock(session, "FO", inactivo, 10)
    await session.commit()

    # Una transferencia mixta distingue el origen de línea del de cabecera.
    mezcla = await client_admin.post("/api/v1/movimientos", json={
        "tipo_movimiento": "TEAMS", "origen_almacen_id": general, "destino_equipo_id": unidad,
        "detalle": [
            {"material_id": modem, "cantidad": 180},
            {"material_id": drop, "cantidad": 3600, "origen_almacen_id": fo},
        ],
    })
    assert mezcla.status_code == 201, mezcla.text
    movimiento = mezcla.json()["id"]
    await procesar(client_admin, movimiento)
    await _transferir(client_admin, general, unidad, agotado, 30)
    await _transferir(client_admin, otro, unidad, modem, 1)
    await borrador_teams(client_admin, almacen_id=general, equipo_id=unidad, material_id=modem, cantidad=7)
    cancelado = await _transferir(client_admin, general, unidad, modem, 5)
    await cancelar(client_admin, cancelado)
    await _devolver(client_admin, unidad, general, modem, 10)
    await ajustar_stock(client_admin, almacen_id=general, material_id=modem, nuevo_stock=90)

    # Un evento repetido no duplica líneas. Una confirmación antigua o futura no cuenta.
    await _auditar_transferencia(session, movimiento, 0)
    for dias in (31, -1):
        antiguo = (await _sql(session, """
            INSERT INTO movimientos_cabecera
                (tipo_movimiento, estado, usuario, origen_almacen_id, destino_equipo_id, created_at)
            VALUES ('TEAMS', 'CONFIRMADO', 'qa', :general, :unidad, now() - interval '40 days')
            RETURNING id
        """, general=general, unidad=unidad)).scalar_one()
        await _sql(session, """
            INSERT INTO movimientos_detalle (movimiento_id, material_id, cantidad)
            VALUES (:id, :modem, 11)
        """, id=antiguo, modem=modem)
        await _auditar_transferencia(session, antiguo, dias)
        if dias == 31:
            await _auditar_transferencia(session, antiguo, 1)
    await _sql(session, """
        INSERT INTO auditoria_eventos (tipo_accion, detalles)
        VALUES ('TEAMS_TRANSFERENCIA', '{"movimiento_id":"referencia inválida"}')
    """)
    await session.commit()
    return general, otro, unidad, drop, modem, agotado, sin_salida


def _item(material, codigo, origen, almacen, stock, outflow, promedio, dias):
    return {
        "material_id": material, "codigo": codigo, "descripcion": codigo, "u_m": "PZ",
        "origen": origen, "almacen_id": almacen, "stock_actual": stock,
        "salidas_ventana": outflow, "consumo_promedio_diario": Decimal(promedio),
        "dias_cobertura": None if dias is None else Decimal(dias),
        "sin_consumo_registrado": dias is None,
    }


async def test_cobertura_general_matriz_y_orden(client_admin, cobertura_general):
    general, otro, _, drop, modem, agotado, sin_salida = cobertura_general
    datos = await _respuesta(client_admin, "cobertura")
    datos.pop("generated_at")
    assert datos == {
        "scope": "general_fo", "equipo_id": None, "window_days": 30, "total": 5,
        "sin_consumo_registrado": 1,
        "items": [
            _item(agotado, "Agotado", "GENERAL", general, 0, 30, "1.000", "0.0"),
            _item(modem, "Módem", "GENERAL", general, 90, 180, "6.000", "15.0"),
            _item(drop, "DROP", "FO", None, 12000, 3600, "120.000", "100.0"),
            _item(modem, "Módem", "GENERAL", otro, 60, 1, "0.033", "1800.0"),
            _item(sin_salida, "Sin salida", "GENERAL", general, 50, 0, "0.000", None),
        ],
    }


async def _consumir(cliente, unidad, material, cantidad, clave):
    respuesta = await cliente.post(f"/api/v1/equipos/{unidad}/consumos", json={
        "items": [{"material_id": material, "cantidad_consumida": cantidad}],
        "clave_idempotencia": clave,
    })
    assert respuesta.status_code == 201, respuesta.text


async def test_cobertura_unidad_matriz_y_redondeo(session, client_admin):
    general = await _general(session)
    unidad = await _unidad(session, "Unidad A")
    otra = await _unidad(session, "Unidad B")
    material = await _material(session, "X")
    sin_salida = await _material(session, "Sin consumo")
    inactivo = await _material(session, "Borrado", activo=False)
    await _stock(session, "GENERAL", material, 10, almacen=general)
    await _stock(session, "UNIDAD", material, 40, unidad=unidad)
    await _stock(session, "UNIDAD", material, 70, unidad=otra)
    await _stock(session, "UNIDAD", sin_salida, 50, unidad=unidad)
    await _stock(session, "UNIDAD", inactivo, 100, unidad=unidad)
    await session.commit()

    await _transferir(client_admin, general, unidad, material, 2)
    await _devolver(client_admin, unidad, general, material, 7)
    legado = sembrar_seguimiento_legado(unidad, [{"material_id": material, "cantidad_tomada": 22}])
    respuesta = await client_admin.post(f"/api/v1/equipos/{unidad}/seguimientos/{legado}/cerrar", json={
        "consumidos": [{"material_id": material, "cantidad_consumida": 21}],
    })
    assert respuesta.status_code == 200, respuesta.text
    await _consumir(client_admin, otra, material, 70, "s06-unidad-b")
    sembrar_seguimiento_legado(unidad, [{"material_id": material, "cantidad_tomada": 10}])

    cerrado = (await _sql(session, """
        INSERT INTO seguimientos (equipo_id, usuario, estado, fecha, created_at, closed_at)
        VALUES (:unidad, 'qa', 'CERRADA', current_date - 8, now() - interval '8 days',
                now() - interval '8 days') RETURNING id
    """, unidad=unidad)).scalar_one()
    await _sql(session, """
        INSERT INTO seguimiento_items (seguimiento_id, material_id, cantidad_tomada, cantidad_consumida)
        VALUES (:id, :material, 9, 8)
    """, id=cerrado, material=material)
    await _sql(session, """
        INSERT INTO consumo_folios (folio_num, seguimiento_id, equipo_id, fecha_cierre, materiales)
        SELECT 99, id, equipo_id, closed_at, '[]' FROM seguimientos WHERE id = :id
    """, id=cerrado)
    await session.commit()

    datos = await _respuesta(client_admin, "cobertura", _params(unidad))
    datos.pop("generated_at")
    assert datos == {
        "scope": "unidad", "equipo_id": unidad, "window_days": 7,
        "total": 2, "sin_consumo_registrado": 1,
        "items": [
            _item(material, "X", "UNIDAD", None, 14, 21, "3.000", "4.7"),
            _item(sin_salida, "Sin consumo", "UNIDAD", None, 50, 0, "0.000", None),
        ],
    }


async def _categoria(session, nombre):
    return (await _sql(session, """
        INSERT INTO categorias (nombre) VALUES (:nombre) RETURNING id
    """, nombre=nombre)).scalar_one()


async def _valor(cliente, params=None):
    datos = await _respuesta(cliente, "valor-categoria", params)
    assert sum(categoria["valor"] for categoria in datos["categorias"]) == datos["total"]
    assert isinstance(datos["total"], (int, Decimal))
    datos.pop("generated_at")
    return datos


async def test_valor_por_categoria_general_y_unidad(session, client_admin):
    general = await _general(session)
    inactiva = await _seccion(session, "Inactiva", False)
    unidad_a = await _unidad(session, "Unidad A")
    unidad_b = await _unidad(session, "Unidad B")
    fibra = await _categoria(session, "Fibra Óptica")
    conectividad = await _categoria(session, "Conectividad")
    nula = await _categoria(session, "Valor cero")
    m1 = await _material(session, "M1", categoria=fibra, precio=100)
    m2 = await _material(session, "M2", categoria=conectividad, precio=Decimal("33.333"))
    m3 = await _material(session, "M3")
    m4 = await _material(session, "M4", categoria=conectividad, precio=50, activo=False)
    m5 = await _material(session, "M5", categoria=nula, precio=0)
    for material, stock in ((m1, 10), (m2, 3), (m4, 1), (m5, 99)):
        await _stock(session, "GENERAL", material, stock, almacen=general)
    await _stock(session, "GENERAL", m1, 99, almacen=inactiva)
    await _stock(session, "FO", m1, 5)
    await _stock(session, "FO", m3, 2)
    await _stock(session, "UNIDAD", m1, 50, unidad=unidad_a)
    await _stock(session, "UNIDAD", m2, 7, unidad=unidad_b)
    await _sql(session, """
        INSERT INTO equipo_material_config (equipo_id, material_id, categoria_local_id)
        VALUES (:unidad, :material, :categoria)
    """, unidad=unidad_a, material=m1, categoria=conectividad)
    await session.commit()

    assert await _valor(client_admin) == {
        "scope": "general_fo", "equipo_id": None, "moneda": "MXN", "total": Decimal("1651.999"),
        "categorias": [
            {"categoria_id": fibra, "categoria": "Fibra Óptica", "valor": Decimal("1500.000"),
             "porcentaje": Decimal("90.8")},
            {"categoria_id": conectividad, "categoria": "Conectividad", "valor": Decimal("149.999"),
             "porcentaje": Decimal("9.1")},
            {"categoria_id": None, "categoria": "Sin categoría", "valor": Decimal("2.000"),
             "porcentaje": Decimal("0.1")},
        ],
    }
    assert await _valor(client_admin, _params(unidad_a)) == {
        "scope": "unidad", "equipo_id": unidad_a, "moneda": "MXN", "total": Decimal("5000.000"),
        "categorias": [
            {"categoria_id": fibra, "categoria": "Fibra Óptica", "valor": Decimal("5000.000"),
             "porcentaje": Decimal("100.0")},
        ],
    }


async def test_valor_exacto_y_desempate(session, client_admin):
    primero = await _categoria(session, "Primero")
    segundo = await _categoria(session, "Segundo")
    grande = Decimal("999999999.999")
    for codigo, categoria in (("A", primero), ("B", segundo), ("C", None)):
        material = await _material(session, codigo, categoria=categoria, precio=grande)
        await _stock(session, "FO", material, grande)
    await session.commit()

    datos = await _valor(client_admin)
    assert datos["total"] == Decimal("2999999999994000000.000003")
    assert [categoria["categoria_id"] for categoria in datos["categorias"]] == [primero, segundo, None]
    assert [categoria["valor"] for categoria in datos["categorias"]] == [
        Decimal("999999999998000000.000001"),
    ] * 3


async def test_valor_porcentajes_desde_totales_exactos(session, client_admin):
    primero = await _categoria(session, "Porcentaje inferior al empate")
    segundo = await _categoria(session, "Porcentaje superior al empate")
    for codigo, categoria, stock, precio in (
        ("A", primero, 99_900_000, 10_000_000),
        ("B", segundo, 100_100_000, 10_000_000),
        ("C", segundo, Decimal("0.001"), Decimal("0.001")),
    ):
        material = await _material(session, codigo, categoria=categoria, precio=precio)
        await _stock(session, "FO", material, stock)
    await session.commit()

    datos = await _valor(client_admin)
    assert datos["total"] == Decimal("2000000000000000.000001")
    assert [(c["categoria_id"], c["porcentaje"]) for c in datos["categorias"]] == [
        (segundo, Decimal("50.1")), (primero, Decimal("49.9")),
    ]


@pytest.mark.parametrize("login", ["qa", "tc-qa"])
async def test_scope_general_exige_ambos_permisos(client_factory, auth_context, login):
    cliente = client_factory(login)
    for permisos in ((), ("inv_general.ver",), ("inv_fo.ver",), ("inv_general.ver", "inv_fo.ver")):
        auth_context.execute(
            "DELETE FROM account_permissions WHERE account_id = %s",
            (auth_context.accounts[login].id,),
        )
        auth_context.grant(login, *permisos)
        for ruta in RUTAS:
            if len(permisos) == 2:
                assert (await _respuesta(cliente, ruta))["scope"] == "general_fo"
            else:
                await _rechazo(cliente, ruta, 403)


@pytest.mark.parametrize("login", ["qa", "tc-qa"])
async def test_scope_unidad_asignacion_y_actividad(session, client_admin, client_factory, auth_context, login):
    asignada = await _unidad(session, "Asignada")
    ajena = await _unidad(session, "No asignada")
    inactiva = await _unidad(session, "Inactiva", False)
    inexistente = 987654321
    await session.commit()
    auth_context.assign_unit(login, asignada)
    cliente = client_factory(login)

    for ruta in RUTAS:
        assert (await _respuesta(cliente, ruta, _params(asignada)))["equipo_id"] == asignada
        assert (await _respuesta(client_admin, ruta, _params(ajena)))["equipo_id"] == ajena
        for unidad in (ajena, inexistente):
            await _rechazo(cliente, ruta, 403, _params(unidad))
        for unidad in (inactiva, inexistente):
            await _rechazo(client_admin, ruta, 404, _params(unidad))


async def test_scope_unidad_exige_permiso_inventario(session, client, auth_context, monkeypatch):
    unidad = await _unidad(session, "Unidad sin permiso")
    await session.commit()
    auth_context.assign_unit("qa", unidad)
    monkeypatch.setitem(
        ROLE_DEFAULT_PERMISSIONS, ROLE_SZ, ROLE_DEFAULT_PERMISSIONS[ROLE_SZ] - {Permission.UNIDAD_INV_VER},
    )

    for ruta in RUTAS:
        await _rechazo(client, ruta, 403, _params(unidad))


async def test_scope_validacion_y_vacios(session, client_admin):
    unidad = await _unidad(session, "Vacía")
    await session.commit()
    for ruta in RUTAS:
        for params in ({"scope": "otro"}, {"scope": "unidad"}, {"equipo_id": unidad},
                       {"scope": "general_fo", "equipo_id": unidad}, _params(0)):
            respuesta = await client_admin.get(f"{BASE}/{ruta}", params=params)
            assert respuesta.status_code == 422, respuesta.text
        for params in (None, _params(unidad)):
            datos = await _respuesta(client_admin, ruta, params)
            assert datos["total"] == 0
            if ruta == "cobertura":
                assert datos["items"] == [] and datos["sin_consumo_registrado"] == 0
            elif ruta == "valor-categoria":
                assert datos["categorias"] == []
            else:
                assert datos["scope"] == ("unidad" if params else "general_fo")
                assert datos["equipo_id"] == (unidad if params else None)
                assert datos["sin_minimo"] == 0 and datos["alertas"] == []
                assert datos["estados"] == [
                    {"estado": estado, "cantidad": 0, "porcentaje": None}
                    for estado in ("CRITICO", "BAJO", "OPTIMO")
                ]


@pytest.fixture
async def metricas_tenant_b(auth_context):
    # El tenant B de auth_context pertenece al mismo clúster privado que session.
    engine = create_async_engine(auth_context.info["tenant_b_url"])
    try:
        async with AsyncSession(engine) as session:
            yield session
    finally:
        await engine.dispose()


async def test_metricas_aislamiento_tenants(
    session, metricas_tenant_b, client_admin, client_factory, auth_context,
):
    tenant_b_session = metricas_tenant_b
    auth_context.account("metricas-oa-b", role="OA", tenant="b")
    cliente_b = client_factory("metricas-oa-b")
    unidad_a = await _unidad(session, "Unidad tenant A", identificador=61001)
    unidad_b = await _unidad(tenant_b_session, "Unidad tenant B", identificador=61002)
    try:
        for db, codigo, stocks, unidad, precio in (
            (session, "Privado-A", (9, 18), unidad_a, 2),
            (tenant_b_session, "Privado-B", (40,), unidad_b, None),
        ):
            general = await _general(db)
            for indice, stock in enumerate(stocks):
                material = await _material(db, f"{codigo}-{indice}", 10, precio=precio)
                await _stock(db, "GENERAL", material, stock, almacen=general)
                await _stock(db, "UNIDAD", material, stock, unidad=unidad)
            await db.commit()

        assert (await _respuesta(client_admin, "estado-stock"))["total"] == 2
        assert (await _valor(client_admin))["total"] == 54
        estado_b = await _respuesta(cliente_b, "estado-stock")
        assert (estado_b["total"], [e["cantidad"] for e in estado_b["estados"]]) == (1, [0, 0, 1])
        unidad_estado_a = await _respuesta(client_admin, "estado-stock", _params(unidad_a))
        assert [a["descripcion"] for a in unidad_estado_a["alertas"]] == ["Privado-A-0"]
        unidad_estado_b = await _respuesta(cliente_b, "estado-stock", _params(unidad_b))
        assert [e["cantidad"] for e in unidad_estado_b["estados"]] == [0, 0, 1]
        assert unidad_estado_b["alertas"] == []
        for params in (None, _params(unidad_b)):
            cobertura_b = await _respuesta(cliente_b, "cobertura", params)
            assert [(i["codigo"], i["stock_actual"]) for i in cobertura_b["items"]] == [("Privado-B-0", 40)]
            assert (await _valor(cliente_b, params))["total"] == 40
        for ruta in RUTAS:
            await _rechazo(cliente_b, ruta, 404, _params(unidad_a))
    finally:
        await tenant_b_session.rollback()
        await _sql(tenant_b_session, "DELETE FROM inventario_almacen WHERE material_id IN "
                   "(SELECT id_lista FROM catalogo_materiales WHERE codigo = 'Privado-B-0')")
        await _sql(tenant_b_session, "DELETE FROM inventario_equipos WHERE equipo_id = :id", id=unidad_b)
        await _sql(tenant_b_session, "DELETE FROM catalogo_materiales WHERE codigo = 'Privado-B-0'")
        await _sql(tenant_b_session, "DELETE FROM equipos WHERE equipo_id = :id", id=unidad_b)
        await tenant_b_session.commit()


async def _huella(session):
    tablas = (
        "inventario_almacen", "inventario_fibra", "inventario_equipos", "equipo_material_config",
        "movimientos_cabecera", "movimientos_detalle", "seguimientos", "seguimiento_items",
        "consumo_folios", "auditoria_eventos", "actas_reportes", "operaciones_idempotencia",
        "stock_episodios_criticos", "notificaciones_estado_usuario",
    )
    return {
        tabla: (await _sql(session, f"""
            SELECT count(*), md5(string_agg(fila, ',' ORDER BY fila))
            FROM (SELECT to_jsonb(t)::text AS fila FROM {tabla} t) filas
        """)).one()
        for tabla in tablas
    }


async def test_metricas_estables_y_solo_lectura(session, client_admin, cobertura_general):
    general, otro, unidad, _, modem, _, sin_salida = cobertura_general
    segundo = await _material(session, "Segundo sin salida")
    await _stock(session, "FO", sin_salida, 50)
    await _stock(session, "GENERAL", segundo, 50, almacen=general)
    await _stock(session, "GENERAL", sin_salida, 50, almacen=otro)
    await session.commit()
    await _consumir(client_admin, unidad, modem, 3, "s06-solo-lectura")
    antes = await _huella(session)
    for ruta, params in [(ruta, None) for ruta in RUTAS] + [
        (ruta, _params(unidad)) for ruta in RUTAS
    ]:
        primera = await _respuesta(client_admin, ruta, params)
        segunda = await _respuesta(client_admin, ruta, params)
        assert segunda.pop("generated_at") >= primera.pop("generated_at")
        assert primera == segunda
        if ruta == "cobertura" and params is None:
            assert [
                (i["origen"], i["almacen_id"], i["material_id"])
                for i in primera["items"] if i["sin_consumo_registrado"]
            ] == [
                ("FO", None, sin_salida), ("GENERAL", general, sin_salida),
                ("GENERAL", general, segundo), ("GENERAL", otro, sin_salida),
            ]
    assert await _huella(session) == antes


async def _sembrar_volumen(session):
    general = await _general(session)
    await _sql(session, """
        INSERT INTO categorias (id, nombre)
        SELECT i, 'Volumen ' || i FROM generate_series(1, 10) AS serie(i)
    """)
    await _sql(session, """
        INSERT INTO catalogo_materiales (id_lista, codigo, descripcion, u_m, categoria_id, stock_minimo)
        SELECT i, 'V-' || i, 'Material volumen ' || i, 'PZ', (i - 1) % 10 + 1, 10
        FROM generate_series(1, 2000) AS serie(i)
    """)
    await _sql(session, """
        INSERT INTO inventario_almacen (almacen_id, material_id, stock_actual)
        SELECT :general, i, 100 FROM generate_series(1, 2000) AS serie(i)
    """, general=general)
    await _sql(session, """
        INSERT INTO inventario_fibra (material_id, stock_actual)
        SELECT i, 200 FROM generate_series(1, 2000) AS serie(i)
    """)
    await _sql(session, """
        INSERT INTO equipos (equipo_id, nombre)
        SELECT i, 'Unidad volumen ' || i FROM generate_series(1, 50) AS serie(i)
    """)
    await _sql(session, """
        INSERT INTO inventario_equipos (equipo_id, material_id, stock_actual)
        SELECT u, (u - 1) % 10 * 200 + m, 30
        FROM generate_series(1, 50) AS unidades(u)
        CROSS JOIN generate_series(1, 200) AS materiales(m)
    """)
    await _sql(session, """
        WITH transferencias AS (
            INSERT INTO movimientos_cabecera
                (id, tipo_movimiento, estado, usuario, origen_almacen_id, destino_equipo_id, created_at)
            SELECT i, 'TEAMS', 'CONFIRMADO', 'qa',
                   CASE WHEN i % 2 = 0 THEN :general ELSE :fo END,
                   (i - 1) % 50 + 1, now() - make_interval(days => (i - 1) % 60)
            FROM generate_series(1, 20000) AS serie(i)
            RETURNING id, origen_almacen_id, destino_equipo_id, created_at
        ),
        lineas AS (
            INSERT INTO movimientos_detalle (movimiento_id, material_id, cantidad)
            SELECT id, (id - 1) % 2000 + 1, 1 FROM transferencias
        )
        INSERT INTO auditoria_eventos
            (tipo_accion, almacen_origen_id, equipo_destino_id, detalles, created_at)
        SELECT 'TEAMS_TRANSFERENCIA', origen_almacen_id, destino_equipo_id,
               json_build_object('movimiento_id', id), created_at
        FROM transferencias
    """, general=general, fo=(await _sql(
        session, "SELECT almacen_id FROM secciones WHERE tipo = 'FO'"
    )).scalar_one())
    await _sql(session, """
        WITH cierres AS (
            INSERT INTO seguimientos (id, equipo_id, fecha, usuario, estado, created_at, closed_at)
            SELECT i, (i - 1) % 50 + 1, current_date - (i - 1) % 14, 'qa', 'CERRADA',
                   now() - make_interval(days => (i - 1) % 14),
                   now() - make_interval(days => (i - 1) % 14)
            FROM generate_series(1, 100) AS serie(i)
            RETURNING id, equipo_id, closed_at
        ),
        items AS (
            INSERT INTO seguimiento_items (seguimiento_id, material_id, cantidad_tomada, cantidad_consumida)
            SELECT c.id, (c.equipo_id - 1) % 10 * 200 + m, 1, 1
            FROM cierres c CROSS JOIN generate_series(1, 200) AS materiales(m)
        )
        INSERT INTO consumo_folios (folio_num, seguimiento_id, equipo_id, fecha_cierre, materiales)
        SELECT id, id, equipo_id, closed_at, '[]' FROM cierres
    """)
    await session.commit()


async def test_metricas_volumen(session, client_admin):
    await _sembrar_volumen(session)
    await client_admin.authenticate()
    pruebas = (
        ("estado-stock", "general_fo", metricas._ESTADO_STOCK_POR_SCOPE["general_fo"], 4000),
        ("estado-stock", "unidad", metricas._ESTADO_STOCK_POR_SCOPE["unidad"], 200),
        ("cobertura", "general_fo", metricas._COBERTURA_POR_SCOPE["general_fo"], 4000),
        ("cobertura", "unidad", metricas._COBERTURA_POR_SCOPE["unidad"], 200),
        ("valor-categoria", "general_fo", metricas._VALOR_POR_SCOPE["general_fo"], 10),
        ("valor-categoria", "unidad", metricas._VALOR_POR_SCOPE["unidad"], 10),
    )
    for ruta, scope, consulta, filas in pruebas:
        params = _params(1) if scope == "unidad" else {"scope": scope}
        inicio = perf_counter()
        respuesta = await client_admin.get(f"{BASE}/{ruta}", params=params)
        segundos = perf_counter() - inicio
        print(f"S06 volumen {ruta}/{scope}: {segundos:.3f} s")
        if segundos > 3:
            plan = await _sql(
                session, f"EXPLAIN (ANALYZE, BUFFERS) {consulta.text}",
                zona=REPORTES_TZ, dias=7 if scope == "unidad" else 30, equipo_id=1,
            )
            pytest.fail(f"{ruta}/{scope} tardó {segundos:.3f} s\n" + "\n".join(plan.scalars()))
        assert respuesta.status_code == 200, respuesta.text
        datos = respuesta.json()
        if ruta == "valor-categoria":
            assert len(datos["categorias"]) == filas
            exactos = json.loads(respuesta.content, parse_float=Decimal)
            assert sum(c["valor"] for c in exactos["categorias"]) == exactos["total"]
        else:
            assert datos["total"] == filas
