"""Evidencia S03 contra PostgreSQL real en el clúster descartable de pytest."""

from concurrent.futures import Future, ThreadPoolExecutor
from datetime import date, datetime, timezone
from decimal import Decimal
from time import monotonic, sleep
from uuid import uuid4

import psycopg
import pytest
from psycopg.errors import LockNotAvailable, RaiseException, UniqueViolation
from psycopg.types.json import Jsonb

from app.config import REPORTES_TZ
from tests.conftest import ACTOR_QA, ACTOR_SIN_SCOPE
from tests.helpers.migraciones import PSY_TEST_URL, alembic, esquema_en, sql


_DIRECTO = "SELECT fn_cerrar_consumo_directo(%s, %s, %s, 'Cierre T02', %s, %s)"
_LEGADO = "SELECT fn_cerrar_seguimiento(%s, %s, %s, 'Drenaje T02')"
_PROCESAR = "SELECT fn_procesar_movimiento(%s)"
_CANCELAR = "SELECT fn_cancelar_movimiento(%s, 'Reversión T02')"
_REPLAY = "La operación CONSUMO_DIRECTO ya fue ejecutada para esta clave de idempotencia."
_OTRO_ACTOR = "La clave de idempotencia ya fue utilizada por otro actor."
_OTRA_UNIDAD = "La clave de idempotencia ya fue utilizada para otra Unidad."


def _conexion():
    return psycopg.connect(
        PSY_TEST_URL, autocommit=True,
        options="-c lock_timeout=12000 -c statement_timeout=18000",
    )


def _unidad(nombre="Unidad"):
    return sql("INSERT INTO equipos (nombre) VALUES (%s) RETURNING equipo_id", (nombre,))[0][0]


def _material(codigo, precio=15, minimo=None, *, activo=True):
    return sql(
        "INSERT INTO catalogo_materiales (codigo, descripcion, u_m, valor_unitario, stock_minimo, is_active) "
        "VALUES (%s, %s, 'PZ', %s, %s, %s) RETURNING id_lista",
        (codigo, f"Material {codigo}", precio, minimo, activo),
    )[0][0]


def _sembrar_stock(unidad, *saldos):
    with _conexion() as conn, conn.transaction(), conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO inventario_equipos (equipo_id, material_id, stock_actual) VALUES (%s, %s, %s)",
            [(unidad, material, cantidad) for material, cantidad in saldos],
        )


def _lineas(*cantidades, campo="cantidad_consumida"):
    return Jsonb([{"material_id": material, campo: cantidad} for material, cantidad in cantidades])


def _directo(unidad, clave, *cantidades, actor=ACTOR_QA):
    return _DIRECTO, (unidad, _lineas(*cantidades), actor, clave, REPORTES_TZ)


def _cerrar(conn, unidad, clave, *cantidades, actor=ACTOR_QA):
    return conn.execute(*_directo(unidad, clave, *cantidades, actor=actor)).fetchone()[0]


def _saldo(unidad):
    return sql(
        "SELECT material_id, stock_actual FROM inventario_equipos WHERE equipo_id = %s ORDER BY material_id",
        (unidad,),
    )


def _estado_cierres():
    return sql("""
        SELECT (SELECT count(*) FROM seguimientos), (SELECT count(*) FROM seguimiento_items),
               (SELECT count(*) FROM consumo_folios), (SELECT count(*) FROM auditoria_eventos),
               (SELECT count(*) FROM actas_reportes),
               (SELECT count(*) FROM operaciones_idempotencia WHERE tipo_operacion = 'CONSUMO_DIRECTO')
        """)[0]


def _abrir_legado(unidad, *cantidades):
    return sql(
        "SELECT fn_crear_seguimiento(%s, 'Apertura previa a S03', %s, %s)",
        (unidad, _lineas(*cantidades, campo="cantidad_tomada"), ACTOR_QA),
    )[0][0]


def _confirmar(conn, operacion):
    with conn.transaction():
        fila = conn.execute(*operacion).fetchone()
    return fila[0]


def _esperar_bloqueo(observador, futuro: Future, bloqueado, *bloqueadores):
    limite = monotonic() + 6
    while monotonic() < limite:
        if futuro.done():
            futuro.result()
            pytest.fail("La sesión terminó sin la espera esperada en PostgreSQL")
        if observador.execute(
            "SELECT pg_blocking_pids(%s) && %s::int[]", (bloqueado, list(bloqueadores)),
        ).fetchone()[0]:
            return
        sleep(0.02)
    pytest.fail(f"PostgreSQL no mostró el bloqueo de {bloqueado} por {bloqueadores}")


@pytest.mark.parametrize(("caso", "mensaje"), [
    ("desconocido", "no existe o está inactivo"),
    ("inactivo", "no existe o está inactivo"),
    ("duplicado", "duplicado"),
    ("cero", "mayor que cero"),
    ("negativo", "mayor que cero"),
    ("cuatro-decimales", "máximo 3 decimales"),
    ("insuficiente", r"Stock insuficiente.*Disponible: 5\.000"),
    ("sin-fila", r"Stock insuficiente.*Disponible: 0\.000"),
])
def test_linea_invalida_revierte_cierre_completo(caso, mensaje):
    unidad = _unidad()
    a, b, inactivo, sin_stock = _material("A"), _material("B"), _material("C", activo=False), _material("D")
    _sembrar_stock(unidad, (a, 10), (b, 5))
    invalida = {
        "desconocido": (-1, 1), "inactivo": (inactivo, 1), "duplicado": (a, 1),
        "cero": (b, 0), "negativo": (b, -1), "cuatro-decimales": (b, "1.2345"),
        "insuficiente": (b, 6), "sin-fila": (sin_stock, 1),
    }[caso]

    with _conexion() as conn, pytest.raises(RaiseException, match=mensaje), conn.transaction():
        _cerrar(conn, unidad, "invalido", (a, 2), invalida)

    assert _estado_cierres() == (0, 0, 0, 0, 0, 0)
    assert _saldo(unidad) == [(a, 10), (b, 5)]


@pytest.mark.parametrize("clave", [None, "", "  "])
def test_clave_obligatoria(clave):
    unidad, material = _unidad(), _material("A")
    _sembrar_stock(unidad, (material, 10))
    with _conexion() as conn, pytest.raises(RaiseException, match="clave de idempotencia es obligatoria"):
        _cerrar(conn, unidad, clave, (material, 2))
    assert _estado_cierres() == (0, 0, 0, 0, 0, 0)
    assert _saldo(unidad) == [(material, 10)]


def test_sobregiro_concurrente_solo_confirma_un_cierre():
    unidad, material = _unidad(), _material("A")
    _sembrar_stock(unidad, (material, 10))

    with _conexion() as a, _conexion() as b, _conexion() as observador, ThreadPoolExecutor(1) as hilos:
        with a.transaction():
            ganador = _cerrar(a, unidad, "ganador", (material, 6))
            perdedor = hilos.submit(_confirmar, b, _directo(unidad, "perdedor", (material, 6)))
            _esperar_bloqueo(observador, perdedor, b.info.backend_pid, a.info.backend_pid)
            assert _estado_cierres() == (0, 0, 0, 0, 0, 0)
        with pytest.raises(RaiseException, match=r"Stock insuficiente.*Disponible: 4\.000"):
            perdedor.result(timeout=20)

    assert _saldo(unidad) == [(material, 4)]
    assert _estado_cierres() == (1, 1, 1, 2, 1, 1)
    assert sql("SELECT seguimiento_id, folio_num FROM consumo_folios") == [(ganador["seguimiento_id"], 1)]
    assert sql("SELECT clave FROM operaciones_idempotencia") == [("ganador",)]


def test_directo_con_abierta_persiste_lineas_auditoria_y_acta_juntos():
    unidad = _unidad()
    a, b, c = (_material(codigo) for codigo in ("A", "B", "C"))
    _sembrar_stock(unidad, (a, 10), (b, 5), (c, 6))
    legado = _abrir_legado(unidad, (a, 9))
    antes = _estado_cierres()
    # La ABIERTA existente también impide cualquier inserción ABIERTA transitoria.
    with _conexion() as conn, conn.transaction():
        cierre = _cerrar(conn, unidad, "directo", (c, 6), (a, "2.125"), (b, 1))
        assert _estado_cierres() == antes == (1, 1, 0, 1, 0, 0)

    seguimiento = cierre["seguimiento_id"]
    assert set(cierre) == {"seguimiento_id", "equipo_id", "folio_num", "acta_id"}
    assert (cierre["equipo_id"], cierre["folio_num"]) == (unidad, 1)
    assert sql("SELECT id, estado, closed_at IS NOT NULL FROM seguimientos ORDER BY id") == [
        (legado, "ABIERTA", False), (seguimiento, "CERRADA", True),
    ]
    esperadas = [(a, Decimal("2.125")), (b, 1), (c, 6)]
    assert sql(
        "SELECT material_id, cantidad_tomada, cantidad_consumida FROM seguimiento_items "
        "WHERE seguimiento_id = %s ORDER BY material_id", (seguimiento,),
    ) == [(material, cantidad, cantidad) for material, cantidad in esperadas]
    saldos = [(a, Decimal("7.875")), (b, 4), (c, 0)]
    assert _saldo(unidad) == saldos
    assert sql("""
        SELECT material_id, cantidad, resultado, detalles->>'folio',
               (detalles->>'stock_remanente_equipo')::numeric
        FROM auditoria_eventos WHERE tipo_accion = 'SEGUIMIENTO_CERRADO'
          AND equipo_origen_id = %s AND (detalles->>'seguimiento_id')::int = %s
        ORDER BY material_id
        """, (unidad, seguimiento),
    ) == [
        (m, cantidad, "EXITO", "C-0001", saldo)
        for (m, cantidad), (_, saldo) in zip(esperadas, saldos, strict=True)
    ]
    [(acta, folio, lineas_folio, lineas_acta)] = sql("""
        SELECT a.id, a.snapshot->>'folio', f.materiales, a.snapshot->'items'
        FROM consumo_folios f JOIN seguimientos s ON s.id = f.seguimiento_id
        JOIN actas_reportes a ON a.id = f.acta_id AND a.seguimiento_id = s.id
        WHERE a.tipo = 'CONSUMO' AND f.equipo_id = %s AND s.id = %s
          AND f.fecha_cierre = s.closed_at AND f.folio_num = 1
        """, (unidad, seguimiento),
    )
    assert (acta, folio) == (cierre["acta_id"], "C-0001")
    assert [(l["material_id"], Decimal(str(l["cantidad_consumida"]))) for l in lineas_acta] == esperadas
    assert lineas_folio == [
        {"material_id": m, "codigo": codigo, "descripcion": f"Material {codigo}",
         "u_m": "PZ", "cantidad_consumida": float(cantidad), "valor_unitario": 15}
        for codigo, (m, cantidad) in zip(("A", "B", "C"), esperadas, strict=True)
    ]
    assert sql("""
        SELECT (detalles->>'acta_id')::int, (detalles->>'seguimiento_id')::int, resultado
        FROM auditoria_eventos WHERE tipo_accion = 'ACTA_CONSUMO_GENERADA'
        """) == [(acta, seguimiento, "EXITO")]
    assert _estado_cierres() == (2, 4, 1, 5, 1, 1)


def _leer_replay(conn, clave, actor, unidad):
    # Paso de solo lectura del contrato de replay de §2.3 y §3.
    filas = conn.execute("""
        SELECT resultado FROM operaciones_idempotencia
        WHERE tipo_operacion = 'CONSUMO_DIRECTO' AND clave = %s AND actor = %s
          AND (resultado->>'equipo_id')::int = %s
        """, (clave, actor, unidad),
    ).fetchall()
    return [resultado for (resultado,) in filas]


@pytest.mark.parametrize("concurrente", [False, True], ids=["serial", "concurrente"])
def test_replay_recupera_resultado_original_y_valida_unidad(concurrente):
    unidad, otra_unidad, material = _unidad(), _unidad("Otra Unidad"), _material("A")
    _sembrar_stock(unidad, (material, 10))
    _sembrar_stock(otra_unidad, (material, 10))
    operacion = _directo(unidad, "replay", (material, 5))
    otra_operacion = _directo(otra_unidad, "replay", (material, 5))
    with (
        _conexion() as a, _conexion() as b, _conexion() as c, _conexion() as observador,
        ThreadPoolExecutor(2) as hilos,
    ):
        with a.transaction():
            original = _cerrar(a, unidad, "replay", (material, 2))
            if concurrente:
                reenvio = hilos.submit(_confirmar, b, operacion)
                otra = hilos.submit(_confirmar, c, otra_operacion)
                _esperar_bloqueo(observador, reenvio, b.info.backend_pid, a.info.backend_pid)
                _esperar_bloqueo(observador, otra, c.info.backend_pid, a.info.backend_pid)
        with pytest.raises(RaiseException) as replay:
            if concurrente:
                reenvio.result(timeout=20)
            else:
                _confirmar(b, operacion)
        assert replay.value.diag.message_primary == _REPLAY
        assert _leer_replay(b, "replay", ACTOR_QA, unidad) == [original]
        with pytest.raises(UniqueViolation) as conflicto:
            if concurrente:
                otra.result(timeout=20)
            else:
                _confirmar(c, otra_operacion)
        assert conflicto.value.diag.message_primary == _OTRA_UNIDAD
        assert _leer_replay(c, "replay", ACTOR_QA, otra_unidad) == []

    assert _estado_cierres() == (1, 1, 1, 2, 1, 1)
    assert _saldo(unidad) == [(material, 8)]
    assert _saldo(otra_unidad) == [(material, 10)]
    assert sql("SELECT folio_num, seguimiento_id, acta_id FROM consumo_folios") == [
        (original["folio_num"], original["seguimiento_id"], original["acta_id"]),
    ]


def test_replay_de_otro_actor_no_divulga_resultado():
    unidad, material = _unidad(), _material("A")
    _sembrar_stock(unidad, (material, 10))
    with _conexion() as a, _conexion() as b:
        original = _cerrar(a, unidad, "otro-actor", (material, 2))
        with pytest.raises(RaiseException) as rechazo:
            _cerrar(b, unidad, "otro-actor", (material, 5), actor=ACTOR_SIN_SCOPE)
        assert rechazo.value.diag.message_primary == _OTRO_ACTOR
        assert rechazo.value.diag.message_detail is None
        assert _leer_replay(b, "otro-actor", ACTOR_SIN_SCOPE, unidad) == []
        assert _leer_replay(a, "otro-actor", ACTOR_QA, unidad) == [original]
    assert _estado_cierres() == (1, 1, 1, 2, 1, 1)
    assert _saldo(unidad) == [(material, 8)]


def test_folios_contiguos_con_concurrencia_y_rollback_despues_de_asignar():
    a, b, material = _unidad("A"), _unidad("B"), _material("A")
    _sembrar_stock(a, (material, 10))
    _sembrar_stock(b, (material, 10))
    with _conexion() as uno, _conexion() as dos, _conexion() as observador, ThreadPoolExecutor(1) as hilos:
        with uno.transaction():
            primero = _cerrar(uno, a, "primero", (material, 2))
            futuro = hilos.submit(_confirmar, dos, _directo(b, "segundo", (material, 3)))
            # Unidades distintas: la única espera compartida aquí es el folio.
            _esperar_bloqueo(observador, futuro, dos.info.backend_pid, uno.info.backend_pid)
        segundo = futuro.result(timeout=20)
        with uno.transaction(force_rollback=True):
            revertido = _cerrar(uno, a, "revertido", (material, 1))
            assert revertido["folio_num"] == 3
            assert uno.execute("SELECT count(*) FROM consumo_folios").fetchone() == (3,)
        assert _estado_cierres() == (2, 2, 2, 4, 2, 2)
        assert _saldo(a) == [(material, 8)]
        tercero = _cerrar(dos, b, "tercero", (material, 1))

    assert [cierre["folio_num"] for cierre in (primero, segundo, tercero)] == [1, 2, 3]
    assert sql("SELECT folio_num, equipo_id FROM consumo_folios ORDER BY folio_num") == [(1, a), (2, b), (3, b)]
    assert sql("SELECT id FROM actas_reportes WHERE id = %s", (revertido["acta_id"],)) == []
    assert _saldo(b) == [(material, 6)]


@pytest.mark.parametrize("sentencia", [
    "UPDATE consumo_folios SET materiales = '[]' WHERE folio_num = 1",
    "DELETE FROM consumo_folios WHERE folio_num = 1",
], ids=["update", "delete"])
def test_folio_es_append_only(sentencia):
    unidad, material = _unidad(), _material("A")
    _sembrar_stock(unidad, (material, 10))
    with _conexion() as conn:
        _cerrar(conn, unidad, "inmutable", (material, 2))
        antes = sql("SELECT * FROM consumo_folios")
        assert len(antes) == 1
        with pytest.raises(RaiseException, match="consumo_folios es append-only"):
            conn.execute(sentencia)
    assert sql("SELECT * FROM consumo_folios") == antes


def test_drenaje_legado_emite_folio_y_conserva_identidad():
    unidad, material = _unidad(), _material("A")
    _sembrar_stock(unidad, (material, 10))
    abierto = _abrir_legado(unidad, (material, 5))
    assert sql("SELECT id, estado, closed_at FROM seguimientos") == [(abierto, "ABIERTA", None)]
    assert sql("SELECT id FROM consumo_folios") == []
    sql(_LEGADO, (abierto, _lineas((material, 2)), ACTOR_QA))
    assert sql("""
        SELECT s.id, s.estado, f.folio_num, f.equipo_id, a.snapshot->>'folio',
               f.fecha_cierre = s.closed_at, (f.materiales->0->>'cantidad_consumida')::numeric
        FROM seguimientos s JOIN consumo_folios f ON f.seguimiento_id = s.id
        JOIN actas_reportes a ON a.id = f.acta_id AND a.seguimiento_id = s.id AND a.tipo = 'CONSUMO'
        """) == [(abierto, "CERRADA", 1, unidad, "C-0001", True, 2)]
    assert _saldo(unidad) == [(material, 8)]


def test_folio_con_cinco_digitos_no_se_trunca():
    unidad, material = _unidad(), _material("A")
    _sembrar_stock(unidad, (material, 10))
    with _conexion() as conn, conn.transaction(force_rollback=True):
        conn.execute("""
            WITH anterior AS (
                INSERT INTO seguimientos (equipo_id, usuario, estado, closed_at)
                VALUES (%s, %s, 'CERRADA', now()) RETURNING id, equipo_id, closed_at
            )
            INSERT INTO consumo_folios (folio_num, seguimiento_id, equipo_id, fecha_cierre, materiales)
            SELECT 9999, id, equipo_id, closed_at, '[]'::jsonb FROM anterior
            """, (unidad, ACTOR_QA),
        )
        cierre = _cerrar(conn, unidad, "cinco-digitos", (material, 2))
        assert cierre["folio_num"] == 10000
        assert conn.execute("SELECT snapshot->>'folio' FROM actas_reportes").fetchall() == [("C-10000",)]
        assert conn.execute(
            "SELECT detalles->>'folio' FROM auditoria_eventos WHERE tipo_accion = 'SEGUIMIENTO_CERRADO'",
        ).fetchall() == [("C-10000",)]


def test_actividad_precio_congelado_y_fallback_de_backfill_real():
    with esquema_en("0032"):
        historica, nueva = _unidad("Histórica"), _unidad("Nueva")
        a, b = _material("A", 15), _material("B", 27)
        _sembrar_stock(historica, (a, 10), (b, 10))
        _sembrar_stock(nueva, (a, 10), (b, 10))
        legado = _abrir_legado(historica, (a, 3), (b, 3))
        sql(_LEGADO, (legado, _lineas((a, 2), (b, 1)), ACTOR_QA))
        alembic("upgrade", "0033")

        with _conexion() as conn:
            cierre = _cerrar(conn, nueva, "precio", (a, 2), (b, 1))
            assert cierre["folio_num"] == 2
            conn.execute("UPDATE catalogo_materiales SET valor_unitario = 41 WHERE id_lista = %s", (a,))
            conn.execute("UPDATE catalogo_materiales SET valor_unitario = 63 WHERE id_lista = %s", (b,))
            for unidad, seguimiento, folio, precios_folio, precios_actividad in (
                (historica, legado, 1, [None, None], [41, 63]),
                (nueva, cierre["seguimiento_id"], 2, [15, 27], [15, 27]),
            ):
                [(numero, materiales)] = sql(
                    "SELECT folio_num, materiales FROM consumo_folios WHERE seguimiento_id = %s", (seguimiento,),
                )
                assert numero == folio
                assert [(m["material_id"], m["valor_unitario"]) for m in materiales] == list(zip((a, b), precios_folio))
                [(pendiente, lineas)] = sql(
                    "SELECT seguimiento_id, materiales FROM fn_actividad_pendiente(%s)", (unidad,),
                )
                assert pendiente == seguimiento
                assert [m["valor_unitario"] for m in lineas] == precios_actividad
                actividad = conn.execute("""
                    SELECT fn_crear_actividad(%s, %s, 'Camioneta', 'Solicitante', 'Dirección',
                                              '["Instalación"]'::jsonb, NULL, %s)
                    """, (unidad, seguimiento, ACTOR_QA),
                ).fetchone()[0]
                assert sql(
                    "SELECT seguimiento_id, equipo_id, materiales FROM actividades_reportes WHERE id = %s",
                    (actividad,),
                ) == [(seguimiento, unidad, lineas)]


def test_cierre_nocturno_usa_dia_de_reportes_tz():
    unidad, material = _unidad(), _material("A")
    _sembrar_stock(unidad, (material, 10))
    with _conexion() as conn, conn.transaction():
        conn.execute("SET LOCAL TIME ZONE 'UTC'")
        # Sustituye solo el reloj llamado por la función, sin modificar su cuerpo.
        conn.execute("""
            CREATE FUNCTION public.now() RETURNS timestamptz LANGUAGE sql STABLE
            AS $$ SELECT TIMESTAMPTZ '2026-12-09 05:30:00+00' $$
            """)
        conn.execute("SET LOCAL search_path = public, pg_catalog")
        cierre = _cerrar(conn, unidad, "nocturno", (material, 2))
        conn.execute("DROP FUNCTION public.now()")

    assert sql("""
        SELECT s.fecha, f.fecha_cierre, s.closed_at = f.fecha_cierre,
               (f.fecha_cierre AT TIME ZONE %s)::date, (f.fecha_cierre AT TIME ZONE 'UTC')::date,
               a.snapshot->>'fecha_apertura'
        FROM consumo_folios f JOIN seguimientos s ON s.id = f.seguimiento_id
        JOIN actas_reportes a ON a.id = f.acta_id
        WHERE f.seguimiento_id = %s
        """, (REPORTES_TZ, cierre["seguimiento_id"]),
    ) == [(date(2026, 12, 8), datetime(2026, 12, 9, 5, 30, tzinfo=timezone.utc), True,
           date(2026, 12, 8), date(2026, 12, 9), "2026-12-08")]


def _secciones_mixtas():
    general = sql("""
        INSERT INTO secciones (nombre, tipo) VALUES (%s, 'GENERAL') RETURNING almacen_id
        """, (f"General S03 {uuid4().hex}",),
    )[0][0]
    fo = sql("SELECT almacen_id FROM secciones WHERE nombre = 'Inventario FO'")[0][0]
    return general, fo


def _borrador_teams(unidad, por_origen):
    teams = sql("""
        INSERT INTO movimientos_cabecera (tipo_movimiento, usuario, destino_equipo_id)
        VALUES ('TEAMS', %s, %s) RETURNING id
        """, (ACTOR_QA, unidad),
    )[0][0]
    for origen, material in por_origen.items():
        sql("""
            INSERT INTO movimientos_detalle (movimiento_id, material_id, cantidad, origen_almacen_id)
            VALUES (%s, %s, 3, %s)
            """, (teams, material, origen),
        )
    return teams


def _bloquear_origen(conn, origen, general, material):
    if origen == general:
        conn.execute("""
            SELECT 1 FROM inventario_almacen WHERE almacen_id = %s AND material_id = %s FOR UPDATE
            """, (general, material),
        )
    else:
        conn.execute("SELECT 1 FROM inventario_fibra WHERE material_id = %s FOR UPDATE", (material,))


@pytest.mark.parametrize("orden_inverso", [False, True], ids=["orden-alineado", "orden-inverso"])
def test_cierre_con_drenaje_teams_multiorigen_y_devol_reconcilia_episodios(orden_inverso):
    unidad = _unidad()
    bajo, alto = _material("A", minimo=6), _material("B", minimo=6)
    _sembrar_stock(unidad, (bajo, 9), (alto, 9))
    legado = _abrir_legado(unidad, (bajo, 3), (alto, 3))
    general, fo = _secciones_mixtas()
    menor_origen, mayor_origen = sorted((general, fo))
    por_origen = {menor_origen: bajo, mayor_origen: alto}
    if orden_inverso:
        por_origen = {menor_origen: alto, mayor_origen: bajo}
    material_general, material_fo = por_origen[general], por_origen[fo]
    sql("SELECT fn_cargar_stock_inicial(%s, %s, 8)", (general, material_general))
    sql("SELECT fn_cargar_stock_inicial_fibra(%s, 8)", (material_fo,))
    teams = _borrador_teams(unidad, por_origen)
    devol = sql("""
        INSERT INTO movimientos_cabecera (tipo_movimiento, usuario, origen_equipo_id, destino_almacen_id)
        VALUES ('DEVOL', %s, %s, %s) RETURNING id
        """, (ACTOR_QA, unidad, general),
    )[0][0]
    for material in por_origen.values():
        sql("""
            INSERT INTO movimientos_detalle (movimiento_id, material_id, cantidad)
            VALUES (%s, %s, 2)
            """, (devol, material),
        )
    assert sql("SELECT id FROM stock_episodios_criticos") == []

    with (
        _conexion() as puerta, _conexion() as transferencia, _conexion() as directo,
        _conexion() as drenaje, _conexion() as retorno, ThreadPoolExecutor(4) as hilos,
    ):
        with puerta.transaction():
            # Pausa TEAMS al llegar al segundo origen, después del primer upsert
            # de Unidad. Los cuatro flujos usan los mismos dos materiales.
            _bloquear_origen(puerta, mayor_origen, general, por_origen[mayor_origen])
            ft = hilos.submit(_confirmar, transferencia, (_PROCESAR, (teams,)))
            pid_teams = transferencia.info.backend_pid
            _esperar_bloqueo(puerta, ft, pid_teams, puerta.info.backend_pid)
            fd = hilos.submit(_confirmar, directo, _directo(unidad, "mixto", (alto, 2), (bajo, 2)))
            pid_directo = directo.info.backend_pid
            _esperar_bloqueo(puerta, fd, pid_directo, pid_teams)
            fl = hilos.submit(_confirmar, drenaje, (_LEGADO, (legado, _lineas((alto, 3), (bajo, 3)), ACTOR_QA)))
            _esperar_bloqueo(puerta, fl, drenaje.info.backend_pid, pid_teams, pid_directo)
            fr = hilos.submit(_confirmar, retorno, (_PROCESAR, (devol,)))
            _esperar_bloqueo(puerta, fr, retorno.info.backend_pid, pid_teams, pid_directo, drenaje.info.backend_pid)
        cierre = fd.result(timeout=20)
        ft.result(timeout=20)
        fl.result(timeout=20)
        fr.result(timeout=20)

    assert _saldo(unidad) == [(bajo, 5), (alto, 5)]
    assert sql(
        "SELECT material_id, stock_actual FROM inventario_almacen WHERE almacen_id = %s ORDER BY material_id",
        (general,),
    ) == sorted([(material_general, 7), (material_fo, 2)])
    assert sql("SELECT material_id, stock_actual FROM inventario_fibra") == [(material_fo, 5)]
    assert sql("SELECT id, estado FROM movimientos_cabecera ORDER BY id") == [(teams, "CONFIRMADO"), (devol, "CONFIRMADO")]
    assert sql("""
        SELECT material_id, almacen_origen_id, cantidad, resultado FROM auditoria_eventos
        WHERE tipo_accion = 'TEAMS_TRANSFERENCIA' AND (detalles->>'movimiento_id')::int = %s
        ORDER BY id
        """, (teams,),
    ) == [(por_origen[origen], origen, 3, "EXITO") for origen in (menor_origen, mayor_origen)]
    assert sql("""
        SELECT f.seguimiento_id FROM consumo_folios f JOIN seguimientos s ON s.id = f.seguimiento_id
        WHERE f.equipo_id = %s AND s.estado = 'CERRADA' ORDER BY f.seguimiento_id
        """, (unidad,),
    ) == [(legado,), (cierre["seguimiento_id"],)]
    assert sql("SELECT folio_num FROM consumo_folios ORDER BY folio_num") == [(1,), (2,)]
    assert sql("""
        SELECT origen, origen_id, material_id, cerrado_en IS NULL
        FROM stock_episodios_criticos ORDER BY origen, origen_id, material_id
        """) == sorted([
        ("UNIDAD", unidad, bajo, True), ("UNIDAD", unidad, alto, True),
        ("GENERAL", general, material_general, False), ("GENERAL", general, material_fo, True),
        ("FO", 0, material_fo, True),
    ])


def test_cancelacion_teams_prebloquea_unidad_y_conserva_orden_de_auditoria():
    unidad = _unidad()
    bajo, alto = _material("A"), _material("B")
    general, fo = _secciones_mixtas()
    primer_origen, segundo_origen = sorted((general, fo))
    por_origen = {primer_origen: alto, segundo_origen: bajo}
    sql("SELECT fn_cargar_stock_inicial(%s, %s, 8)", (general, por_origen[general]))
    sql("SELECT fn_cargar_stock_inicial_fibra(%s, 8)", (por_origen[fo],))
    reverso = _borrador_teams(unidad, por_origen)
    assert _saldo(unidad) == []
    sql(_PROCESAR, (reverso,))
    assert _saldo(unidad) == [(bajo, 3), (alto, 3)]  # Primera transferencia con filas ausentes.
    sql(_PROCESAR, (_borrador_teams(unidad, por_origen),))

    with (
        _conexion() as puerta, _conexion() as cancelacion, _conexion() as directo,
        ThreadPoolExecutor(2) as hilos,
    ):
        with puerta.transaction():
            _bloquear_origen(puerta, primer_origen, general, alto)
            fc = hilos.submit(_confirmar, cancelacion, (_CANCELAR, (reverso,)))
            pid_cancelacion = cancelacion.info.backend_pid
            _esperar_bloqueo(puerta, fc, pid_cancelacion, puerta.info.backend_pid)
            # Aún en el primer almacén, la cancelación ya tiene la segunda fila de Unidad.
            with pytest.raises(LockNotAvailable):
                sql("""
                    SELECT equipo_id FROM inventario_equipos
                    WHERE equipo_id = %s AND material_id = %s FOR UPDATE NOWAIT
                    """, (unidad, bajo),
                )
            fd = hilos.submit(_confirmar, directo, _directo(unidad, "reversion", (alto, 2), (bajo, 2)))
            _esperar_bloqueo(puerta, fd, directo.info.backend_pid, pid_cancelacion)
        fc.result(timeout=20)
        assert fd.result(timeout=20)["folio_num"] == 1

    assert _saldo(unidad) == [(bajo, 1), (alto, 1)]
    assert sql("SELECT estado FROM movimientos_cabecera WHERE id = %s", (reverso,)) == [("CANCELADO",)]
    assert sql("""
        SELECT material_id, almacen_origen_id, cantidad, resultado, detalles->>'motivo_cancelacion'
        FROM auditoria_eventos WHERE tipo_accion = 'MOVIMIENTO_CANCELADO'
          AND (detalles->>'movimiento_id')::int = %s
        ORDER BY id
        """, (reverso,),
    ) == [(por_origen[origen], origen, 3, "EXITO", "Reversión T02") for origen in (primer_origen, segundo_origen)]
