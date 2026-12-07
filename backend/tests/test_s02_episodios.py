"""Episodios S02 en transacciones reales del tenant descartable."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime
from time import monotonic, sleep
from typing import Iterator
from uuid import uuid4

import psycopg
import pytest
from psycopg.types.json import Jsonb

from tests.helpers.migraciones import PSY_TEST_URL, sql


@pytest.fixture
def conn() -> Iterator[psycopg.Connection]:
    with psycopg.connect(PSY_TEST_URL, autocommit=True) as conexion:
        yield conexion


@pytest.fixture
def material() -> int:
    return sql(
        "INSERT INTO catalogo_materiales (descripcion, u_m, stock_minimo) "
        "VALUES ('Material T02', 'PZ', 4) RETURNING id_lista"
    )[0][0]


def _libros(conn):
    return conn.execute(
        "SELECT (SELECT count(*) FROM auditoria_eventos), "
        "(SELECT count(*) FROM actas_reportes)"
    ).fetchone()


@contextmanager
def _transaccion(conn) -> Iterator[datetime]:
    with conn.transaction():
        yield conn.execute("SELECT now()").fetchone()[0]
        # Los flujos ya emitieron su auditoría. Los triggers diferidos no la amplían.
        antes_del_commit = _libros(conn)
    assert _libros(conn) == antes_del_commit


def _episodios(conn, material, origen, origen_id):
    return conn.execute(
        "SELECT id, iniciado_en, cerrado_en FROM stock_episodios_criticos "
        "WHERE material_id = %s AND origen = %s AND origen_id = %s ORDER BY id",
        (material, origen, origen_id),
    ).fetchall()


def _unidad(nombre):
    return sql(
        "INSERT INTO equipos (nombre) VALUES (%s) RETURNING equipo_id",
        (f"{nombre}-{uuid4().hex}",),
    )[0][0]


@pytest.fixture
def transferencia(material) -> tuple[int, int, int]:
    seccion = sql(
        "INSERT INTO secciones (nombre, tipo) VALUES (%s, 'GENERAL') "
        "RETURNING almacen_id",
        (f"General T02-{uuid4().hex}",),
    )[0][0]
    equipo = _unidad("Unidad T02")
    sql("SELECT fn_cargar_stock_inicial(%s, %s, 12)", (seccion, material))
    movimiento = sql(
        "INSERT INTO movimientos_cabecera "
        "(tipo_movimiento, usuario, origen_almacen_id, destino_equipo_id) "
        "VALUES ('TEAMS', 'qa', %s, %s) RETURNING id",
        (seccion, equipo),
    )[0][0]
    sql(
        "INSERT INTO movimientos_detalle (movimiento_id, material_id, cantidad) "
        "VALUES (%s, %s, 8)", (movimiento, material),
    )
    return seccion, equipo, movimiento


def test_transferencia_continuidad_resolucion_y_reingreso(conn, material, transferencia):
    seccion, _, movimiento = transferencia
    with _transaccion(conn) as apertura:
        conn.execute("SELECT fn_procesar_movimiento(%s)", (movimiento,))
        assert _episodios(conn, material, "GENERAL", seccion) == []
    [(primero, inicio, cierre)] = _episodios(conn, material, "GENERAL", seccion)
    assert (inicio, cierre) == (apertura, None)
    assert sql(
        "SELECT created_at FROM auditoria_eventos "
        "WHERE material_id = %s AND tipo_accion = 'TEAMS_TRANSFERENCIA'", (material,)
    ) == [(apertura,)]

    ajustar = "SELECT fn_ajustar_stock_almacen(%s, %s, %s, 'Ajuste T02')"
    with _transaccion(conn):
        conn.execute(ajustar, (seccion, material, 3))
    assert _episodios(conn, material, "GENERAL", seccion) == [(primero, inicio, None)]

    with _transaccion(conn) as resuelto:
        conn.execute(ajustar, (seccion, material, 5))
    with _transaccion(conn) as reingreso:
        conn.execute(ajustar, (seccion, material, 4))
    anterior, nuevo = _episodios(conn, material, "GENERAL", seccion)
    assert anterior == (primero, inicio, resuelto)
    assert nuevo[0] != primero
    assert nuevo[1:] == (reingreso, None)


def test_transferencia_fallida_revierte_estado_y_episodio(conn, material, transferencia):
    seccion, equipo, movimiento = transferencia
    with pytest.raises(psycopg.errors.RaiseException, match="BORRADOR"):
        with conn.transaction():
            conn.execute("SELECT fn_procesar_movimiento(%s)", (movimiento,))
            conn.execute("SET CONSTRAINTS ALL IMMEDIATE")
            assert len(_episodios(conn, material, "GENERAL", seccion)) == 1
            # La segunda confirmación falla y revierte la transacción completa.
            conn.execute("SELECT fn_procesar_movimiento(%s)", (movimiento,))
    assert _episodios(conn, material, "GENERAL", seccion) == []
    assert sql("SELECT estado FROM movimientos_cabecera WHERE id = %s", (movimiento,)) == [
        ("BORRADOR",)
    ]
    assert sql(
        "SELECT stock_actual FROM inventario_almacen WHERE almacen_id = %s AND material_id = %s",
        (seccion, material),
    ) == [(12,)]
    assert sql(
        "SELECT stock_actual FROM inventario_equipos WHERE equipo_id = %s AND material_id = %s",
        (equipo, material),
    ) == []


def test_minimo_catalogo_reconcilia_todos_los_origenes(conn, material, transferencia):
    seccion, equipo, movimiento = transferencia
    sql("SELECT fn_procesar_movimiento(%s)", (movimiento,))
    sql("SELECT fn_ajustar_stock_almacen(%s, %s, 8, 'Ajuste T02')", (seccion, material))
    sql("SELECT fn_cargar_stock_inicial_fibra(%s, 8)", (material,))
    with _transaccion(conn) as apertura:
        conn.execute("UPDATE catalogo_materiales SET stock_minimo = 8 WHERE id_lista = %s", (material,))
    claves = [("GENERAL", seccion), ("FO", 0), ("UNIDAD", equipo)]
    for origen, clave in claves:
        assert _episodios(conn, material, origen, clave)[-1][1:] == (apertura, None)
    with _transaccion(conn) as cierre:
        conn.execute("UPDATE catalogo_materiales SET stock_minimo = NULL WHERE id_lista = %s", (material,))
    for origen, clave in claves:
        assert _episodios(conn, material, origen, clave)[-1][1:] == (apertura, cierre)


def test_patch_fibra_y_eliminacion(conn, material):
    sql("SELECT fn_cargar_stock_inicial_fibra(%s, 5)", (material,))
    with _transaccion(conn):
        conn.execute("UPDATE catalogo_materiales SET stock_minimo = 6 WHERE id_lista = %s", (material,))
        conn.execute("SELECT fn_ajustar_stock_fibra(%s, 9, 'Ajuste T02')", (material,))
    assert _episodios(conn, material, "FO", 0) == []
    with _transaccion(conn) as apertura:
        conn.execute("UPDATE catalogo_materiales SET stock_minimo = 7 WHERE id_lista = %s", (material,))
        conn.execute("SELECT fn_ajustar_stock_fibra(%s, 7, 'Ajuste T02')", (material,))
    [(episodio, inicio, fin)] = _episodios(conn, material, "FO", 0)
    assert (inicio, fin) == (apertura, None)
    with _transaccion(conn) as cierre:
        conn.execute("SELECT fn_eliminar_inventario_fibra(%s, 'Baja T02')", (material,))
    assert _episodios(conn, material, "FO", 0) == [(episodio, apertura, cierre)]


def test_minimos_por_unidad_y_retorno_al_minimo_del_catalogo(conn, material):
    a, b = _unidad("T02 A"), _unidad("T02 B")
    with _transaccion(conn) as apertura:
        for equipo, minimo in ((a, 5), (b, 2)):
            conn.execute(
                "INSERT INTO inventario_equipos (equipo_id, material_id, stock_actual) VALUES (%s, %s, 5)",
                (equipo, material),
            )
            conn.execute(
                "INSERT INTO equipo_material_config (equipo_id, material_id, stock_minimo_local) "
                "VALUES (%s, %s, %s)", (equipo, material, minimo),
            )
    [(episodio, inicio, fin)] = _episodios(conn, material, "UNIDAD", a)
    assert (inicio, fin) == (apertura, None)
    assert _episodios(conn, material, "UNIDAD", b) == []
    with _transaccion(conn) as cierre:
        conn.execute(
            "UPDATE equipo_material_config SET stock_minimo_local = NULL "
            "WHERE equipo_id = %s AND material_id = %s", (a, material),
        )
    assert _episodios(conn, material, "UNIDAD", a) == [(episodio, apertura, cierre)]
    with _transaccion(conn):
        conn.execute(
            "UPDATE inventario_equipos SET stock_actual = 4 WHERE equipo_id = %s AND material_id = %s",
            (b, material),
        )
    assert _episodios(conn, material, "UNIDAD", b) == []
    with _transaccion(conn) as fallback:
        conn.execute(
            "DELETE FROM equipo_material_config WHERE equipo_id = %s AND material_id = %s",
            (b, material),
        )
    [reabierto] = _episodios(conn, material, "UNIDAD", b)
    assert reabierto[1:] == (fallback, None)


# Concurrencia: REQ-NOTIF-002, plan §2.5.
_PROCESAR = "SELECT fn_procesar_movimiento(%s)"
_OPCIONES = "-c lock_timeout=15000 -c statement_timeout=30000"


def _libros_de_transaccion(conn, xid):
    return conn.execute(
        "SELECT (SELECT count(*) FROM auditoria_eventos WHERE xmin::text = %s), "
        "(SELECT count(*) FROM actas_reportes WHERE xmin::text = %s)",
        (xid, xid),
    ).fetchone()


def _ejecutar_y_confirmar(conn, operacion):
    with conn.transaction():
        conn.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
        conn.execute(*operacion)
        xid = conn.execute("SELECT pg_current_xact_id()::text").fetchone()[0]
        libros = _libros_de_transaccion(conn, xid)
    return xid, libros


def _esperar(conn, futuro, consulta, parametros):
    limite = monotonic() + 8
    while monotonic() < limite:
        if futuro.done():
            futuro.result()  # Propaga el error real de la sesión.
            pytest.fail("La transacción terminó sin el bloqueo esperado")
        if conn.execute(consulta, parametros).fetchone():
            return
        sleep(0.02)
    pytest.fail(f"No se observó la espera en PostgreSQL: {parametros}")


def _intercalar(material, primera, segunda, modos):
    """Encola los commits en el orden solicitado y verifica quién los bloquea."""
    with (
        psycopg.connect(PSY_TEST_URL, autocommit=True) as puerta,
        psycopg.connect(PSY_TEST_URL, autocommit=True, options=_OPCIONES) as a,
        psycopg.connect(PSY_TEST_URL, autocommit=True, options=_OPCIONES) as b,
        ThreadPoolExecutor(max_workers=2) as hilos,
    ):
        futuros = []
        with puerta.transaction():
            puerta.execute(
                "SELECT pg_advisory_xact_lock(hashtext('s02:material'), %s)", (material,)
            )
            for sesion, operacion, modo in zip((a, b), (primera, segunda), modos, strict=True):
                futuro = hilos.submit(_ejecutar_y_confirmar, sesion, operacion)
                futuros.append(futuro)
                if modo == "fila":
                    # La segunda transferencia espera dentro del upsert de la Unidad.
                    _esperar(
                        puerta, futuro, "SELECT 1 WHERE %s = ANY(pg_blocking_pids(%s))",
                        (a.info.backend_pid, sesion.info.backend_pid),
                    )
                else:
                    _esperar(
                        puerta, futuro,
                        "SELECT 1 FROM pg_locks WHERE pid = %s AND NOT granted "
                        "AND locktype = 'advisory' AND mode = %s "
                        "AND classid = hashtext('s02:material')::oid "
                        "AND objid = %s::oid AND objsubid = 2 "
                        "AND %s = ANY(pg_blocking_pids(pid))",
                        (sesion.info.backend_pid, modo, material, puerta.info.backend_pid),
                    )
        for futuro in futuros:
            xid, libros = futuro.result(timeout=30)
            assert _libros_de_transaccion(puerta, xid) == libros


def _comprobar_episodios(material):
    """Compara todas las claves del material, incluso posibles episodios huérfanos."""
    criticos = sql(
        """
        WITH saldos(origen, clave, material_id, stock, minimo_local) AS (
            SELECT 'GENERAL', almacen_id, material_id, stock_actual, NULL::int
            FROM inventario_almacen
            UNION ALL
            SELECT 'FO', 0, material_id, stock_actual, NULL::int FROM inventario_fibra
            UNION ALL
            SELECT 'UNIDAD', equipo_id, material_id, stock_actual, stock_minimo_local
            FROM inventario_equipos LEFT JOIN equipo_material_config USING (equipo_id, material_id)
        )
        SELECT origen, clave FROM saldos JOIN catalogo_materiales ON id_lista = material_id
        WHERE material_id = %s
          AND fn_estado_stock(stock, COALESCE(minimo_local, stock_minimo)) = 'CRITICO'
        ORDER BY origen, clave
        """, (material,),
    )
    abiertos = sql(
        "SELECT origen, origen_id FROM stock_episodios_criticos "
        "WHERE material_id = %s AND cerrado_en IS NULL ORDER BY origen, origen_id",
        (material,),
    )
    assert len(abiertos) == len(set(abiertos))
    assert abiertos == criticos


@pytest.fixture(params=["stock", "minimo"], ids=["stock-primero", "minimo-primero"])
def primero(request):
    return request.param


def _preparar_operacion(ruta, material, transferencia, minimo):
    seccion, equipo, movimiento = transferencia
    if ruta in ("transferencia", "cancelacion"):
        inicial = 2 if ruta == "transferencia" else 6
        sql(
            "INSERT INTO inventario_equipos (equipo_id, material_id, stock_actual) VALUES (%s, %s, %s)",
            (equipo, material, inicial),
        )
    if ruta in ("transferencia", "primera_transferencia"):
        return _PROCESAR, (movimiento,)

    sql(_PROCESAR, (movimiento,))
    if ruta == "cancelacion":
        return "SELECT fn_cancelar_movimiento(%s, 'Cancelación T04')", (movimiento,)
    if ruta == "devolucion":
        devolucion = sql(
            "INSERT INTO movimientos_cabecera "
            "(tipo_movimiento, usuario, origen_equipo_id, destino_almacen_id) "
            "VALUES ('DEVOL', 'qa', %s, %s) RETURNING id", (equipo, seccion),
        )[0][0]
        sql(
            "INSERT INTO movimientos_detalle (movimiento_id, material_id, cantidad) VALUES (%s, %s, 2)",
            (devolucion, material),
        )
        return _PROCESAR, (devolucion,)
    if ruta == "cierre_consumo":
        seguimiento = sql(
            "SELECT fn_crear_seguimiento(%s, 'T04', %s, 'qa')",
            (equipo, Jsonb([{"material_id": material, "cantidad_tomada": 2}])),
        )[0][0]
        return (
            "SELECT fn_cerrar_seguimiento(%s, %s, 'qa', 'Cierre T04')",
            (seguimiento, Jsonb([{"material_id": material, "cantidad_consumida": 2}])),
        )
    assert ruta == "ajuste_fo"
    sql("SELECT fn_cargar_stock_inicial_fibra(%s, 10)", (material,))
    # El override afecta a la Unidad, pero el ajuste FO conserva el mínimo global.
    saldo = 3 if minimo == "unidad" else 6
    return "SELECT fn_ajustar_stock_fibra(%s, %s, 'Ajuste T04')", (material, saldo)


def _matriz(ruta, minimo, material, transferencia, primero):
    _, equipo, _ = transferencia
    stock = _preparar_operacion(ruta, material, transferencia, minimo)
    umbral = {
        "transferencia": 10, "primera_transferencia": 8, "cancelacion": 6,
        "devolucion": 6, "cierre_consumo": 6, "ajuste_fo": 8,
    }[ruta]
    if minimo == "catalogo":
        editar = "UPDATE catalogo_materiales SET stock_minimo = %s WHERE id_lista = %s", (umbral, material)
    else:
        editar = (
            "INSERT INTO equipo_material_config (equipo_id, material_id, stock_minimo_local) "
            "VALUES (%s, %s, %s)", (equipo, material, umbral),
        )
    if ruta == "primera_transferencia":
        assert sql(
            "SELECT 1 FROM inventario_equipos WHERE equipo_id = %s AND material_id = %s",
            (equipo, material),
        ) == []
    if primero == "stock":
        _intercalar(material, stock, editar, ("ShareLock", "ExclusiveLock"))
    else:
        _intercalar(material, editar, stock, ("ExclusiveLock", "ShareLock"))
    _comprobar_episodios(material)


def test_concurr_transferencia_vs_minimo_catalogo(material, transferencia, primero):
    _matriz("transferencia", "catalogo", material, transferencia, primero)


def test_concurr_transferencia_vs_minimo_unidad(material, transferencia, primero):
    _matriz("transferencia", "unidad", material, transferencia, primero)


def test_concurr_cancelacion_vs_minimo_catalogo(material, transferencia, primero):
    _matriz("cancelacion", "catalogo", material, transferencia, primero)


def test_concurr_cancelacion_vs_minimo_unidad(material, transferencia, primero):
    _matriz("cancelacion", "unidad", material, transferencia, primero)


def test_concurr_devolucion_vs_minimo_catalogo(material, transferencia, primero):
    _matriz("devolucion", "catalogo", material, transferencia, primero)


def test_concurr_devolucion_vs_minimo_unidad(material, transferencia, primero):
    _matriz("devolucion", "unidad", material, transferencia, primero)


def test_concurr_cierre_consumo_vs_minimo_catalogo(material, transferencia, primero):
    _matriz("cierre_consumo", "catalogo", material, transferencia, primero)


def test_concurr_cierre_consumo_vs_minimo_unidad(material, transferencia, primero):
    _matriz("cierre_consumo", "unidad", material, transferencia, primero)


def test_concurr_ajuste_fo_vs_minimo_catalogo(material, transferencia, primero):
    _matriz("ajuste_fo", "catalogo", material, transferencia, primero)


def test_concurr_ajuste_fo_vs_minimo_unidad(material, transferencia, primero):
    _matriz("ajuste_fo", "unidad", material, transferencia, primero)


def test_concurr_primera_transferencia_vs_minimo_catalogo(material, transferencia, primero):
    _matriz("primera_transferencia", "catalogo", material, transferencia, primero)


def test_concurr_transferencias_misma_unidad(material, transferencia):
    _, equipo, primero = transferencia
    otro_origen = sql(
        "INSERT INTO secciones (nombre, tipo) VALUES (%s, 'GENERAL') RETURNING almacen_id",
        (f"General T04-{uuid4().hex}",),
    )[0][0]
    sql("SELECT fn_cargar_stock_inicial(%s, %s, 12)", (otro_origen, material))
    segundo = sql(
        "INSERT INTO movimientos_cabecera "
        "(tipo_movimiento, usuario, origen_almacen_id, destino_equipo_id) "
        "VALUES ('TEAMS', 'qa', %s, %s) RETURNING id", (otro_origen, equipo),
    )[0][0]
    sql(
        "INSERT INTO movimientos_detalle (movimiento_id, material_id, cantidad) VALUES (%s, %s, 8)",
        (segundo, material),
    )
    sql("UPDATE catalogo_materiales SET stock_minimo = 16 WHERE id_lista = %s", (material,))
    _intercalar(material, (_PROCESAR, (primero,)), (_PROCESAR, (segundo,)), ("ShareLock", "fila"))
    assert sql(
        "SELECT stock_actual FROM inventario_equipos WHERE equipo_id = %s AND material_id = %s",
        (equipo, material),
    ) == [(16,)]
    assert sql(
        "SELECT cerrado_en FROM stock_episodios_criticos "
        "WHERE origen = 'UNIDAD' AND origen_id = %s AND material_id = %s",
        (equipo, material),
    ) == [(None,)]
    _comprobar_episodios(material)
