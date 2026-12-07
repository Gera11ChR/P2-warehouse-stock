"""Migración 0032 sobre el tenant descartable de tests.helpers.migraciones."""

import subprocess
from concurrent.futures import ThreadPoolExecutor
from time import monotonic, sleep
from uuid import uuid4

import psycopg
import pytest
from psycopg.errors import CheckViolation, UniqueViolation

from tests.helpers.cluster_temporal import pg_tool
from tests.helpers.migraciones import PSY_TEST_URL, alembic, esquema_en, sql


def _crear_material() -> int:
    return sql(
        "INSERT INTO catalogo_materiales (codigo, descripcion, u_m, stock_minimo) "
        "VALUES ('T01-0032', 'Material de prueba 0032', 'PZ', 8) RETURNING id_lista"
    )[0][0]


def _volcado(*opciones: str) -> str:
    pg_dump = pg_tool("pg_dump")
    assert pg_dump is not None
    resultado = subprocess.run(
        [pg_dump, "--dbname", PSY_TEST_URL, "--restrict-key=T01Revision0032", *opciones],
        capture_output=True,
        text=True,
        check=True,
    )
    return resultado.stdout


def test_upgrade_y_downgrade_0032_preservan_esquema_y_datos() -> None:
    """AC-NOPS-004.1: el ciclo revierte solo los objetos de S02."""
    datos_anteriores = (
        "--data-only",
        "--exclude-table=public.alembic_version",
        "--exclude-table=public.stock_episodios_criticos",
        "--exclude-table=public.stock_episodios_criticos_id_seq",
        "--exclude-table=public.notificaciones_estado_usuario",
    )
    with esquema_en("0031"):
        material = _crear_material()
        sql(
            "INSERT INTO inventario_fibra (material_id, stock_actual) VALUES (%s, 8)",
            (material,),
        )
        antes = _volcado()
        datos = _volcado(*datos_anteriores)

        alembic("upgrade", "0032")
        assert sql("SELECT version_num FROM alembic_version") == [("0032",)]
        assert sql(
            "SELECT provolatile::text, proparallel::text FROM pg_proc "
            "WHERE oid = 'fn_estado_stock(numeric, integer)'::regprocedure"
        ) == [("i", "s")]
        assert _volcado(*datos_anteriores) == datos
        assert sql(
            "SELECT origen, origen_id, material_id, cerrado_en, inicializado_en_activacion "
            "FROM stock_episodios_criticos"
        ) == [("FO", 0, material, None, True)]

        alembic("downgrade", "0031")
        assert _volcado() == antes


def _esperar_bloqueo(consulta: str, parametros: tuple) -> list[tuple]:
    limite = monotonic() + 15
    while monotonic() < limite:
        filas = sql(consulta, parametros)
        if filas:
            return filas
        sleep(0.025)
    pytest.fail(f"No se observó el bloqueo esperado: {consulta}")


def test_activacion_sin_hueco_para_escrituras() -> None:
    """AC-NOPS-004.2: el backfill y el escritor usan sus propios tiempos."""
    with esquema_en("0031"):
        material = _crear_material()
        sin_minimo = sql(
            "INSERT INTO catalogo_materiales (descripcion, u_m) "
            "VALUES ('Material T03 sin mínimo', 'PZ') RETURNING id_lista"
        )[0][0]
        almacen = sql(
            "SELECT almacen_id FROM secciones WHERE nombre = 'Inventario General'"
        )[0][0]
        sql(
            "INSERT INTO inventario_almacen (almacen_id, material_id, stock_actual) "
            "VALUES (%s, %s, 8), (%s, %s, 0)",
            (almacen, material, almacen, sin_minimo),
        )
        sql(
            "INSERT INTO inventario_fibra (material_id, stock_actual) VALUES (%s, 9)",
            (material,),
        )
        unidades = []
        for nombre, stock, minimo in (
            ("alto", 11, 12), ("global", 8, None), ("bajo", 8, 2)
        ):
            equipo = sql(
                "INSERT INTO equipos (nombre) VALUES (%s) RETURNING equipo_id",
                (f"T03 {nombre}-{uuid4().hex}",),
            )[0][0]
            sql(
                "INSERT INTO inventario_equipos (equipo_id, material_id, stock_actual) "
                "VALUES (%s, %s, %s)",
                (equipo, material, stock),
            )
            if minimo is not None:
                sql(
                    "INSERT INTO equipo_material_config (equipo_id, material_id, stock_minimo_local) "
                    "VALUES (%s, %s, %s)",
                    (equipo, material, minimo),
                )
            unidades.append(equipo)
        unidad_local, unidad_global, _ = unidades

        tablas_auditadas = (
            "--data-only",
            "--table=public.auditoria_eventos",
            "--table=public.actas_reportes",
        )
        auditoria_antes = _volcado(*tablas_auditadas)
        with (
            psycopg.connect(PSY_TEST_URL, autocommit=True) as bloqueador,
            psycopg.connect(
                PSY_TEST_URL, autocommit=True, options="-c statement_timeout=45000"
            ) as escritor,
            ThreadPoolExecutor(max_workers=2) as hilos,
        ):
            with bloqueador.transaction():
                # Detiene al migrador en la última tabla de su LOCK TABLE.
                bloqueador.execute("LOCK TABLE equipo_material_config IN ROW EXCLUSIVE MODE")
                migracion = hilos.submit(alembic, "upgrade", "0032")
                [(pid_migracion, activacion)] = _esperar_bloqueo(
                    "SELECT a.pid, a.xact_start FROM pg_locks l "
                    "JOIN pg_stat_activity a ON a.pid = l.pid "
                    "WHERE l.relation = 'equipo_material_config'::regclass "
                    "AND l.mode = 'ShareRowExclusiveLock' AND NOT l.granted "
                    "AND %s = ANY(pg_blocking_pids(a.pid))",
                    (bloqueador.info.backend_pid,),
                )
                pid_escritor = escritor.info.backend_pid
                escritura = hilos.submit(
                    escritor.execute,
                    "UPDATE inventario_fibra SET stock_actual = 8 "
                    "WHERE material_id = %s RETURNING now()",
                    (material,),
                )
                _esperar_bloqueo(
                    "SELECT true WHERE %s = ANY(pg_blocking_pids(%s))",
                    (pid_migracion, pid_escritor),
                )
            migracion.result(timeout=45)
            [(escrito_en,)] = escritura.result(timeout=45).fetchall()

        assert activacion < escrito_en
        assert sql(
            "SELECT origen, origen_id, material_id, iniciado_en, cerrado_en, "
            "inicializado_en_activacion FROM stock_episodios_criticos ORDER BY origen, origen_id"
        ) == [
            ("FO", 0, material, escrito_en, None, False),
            ("GENERAL", almacen, material, activacion, None, True),
            ("UNIDAD", unidad_local, material, activacion, None, True),
            ("UNIDAD", unidad_global, material, activacion, None, True),
        ]
        assert _volcado(*tablas_auditadas) == auditoria_antes


def test_rechaza_segundo_episodio_abierto_y_permite_reapertura() -> None:
    """La unicidad de la clave natural se aplica a los episodios abiertos."""
    material_id = _crear_material()
    insertar = (
        "INSERT INTO stock_episodios_criticos "
        "(origen, origen_id, material_id, iniciado_en) "
        "VALUES ('FO', 0, %s, now()) RETURNING id, inicializado_en_activacion"
    )
    episodio_id, inicializado = sql(insertar, (material_id,))[0]
    assert inicializado is False

    with pytest.raises(UniqueViolation) as error:
        sql(insertar, (material_id,))
    assert error.value.diag.constraint_name == "ux_episodio_abierto"

    sql(
        "UPDATE stock_episodios_criticos SET cerrado_en = now() WHERE id = %s",
        (episodio_id,),
    )
    assert sql(insertar, (material_id,))[0][0] != episodio_id


def test_rechaza_notificacion_eliminada_sin_lectura() -> None:
    with pytest.raises(CheckViolation) as error:
        sql(
            "INSERT INTO notificaciones_estado_usuario "
            "(account_id, tipo, ref_id, eliminada_en) VALUES (%s, 'STOCK', 1, now())",
            (uuid4(),),
        )
    assert (
        error.value.diag.constraint_name
        == "ck_notificaciones_estado_usuario_leida_antes_de_eliminar"
    )
