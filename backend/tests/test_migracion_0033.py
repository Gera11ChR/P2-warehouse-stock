"""Pruebas de la revisión 0033 en el clúster descartable de pytest."""

import psycopg
import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from psycopg.types.json import Jsonb
from sqlalchemy import create_engine
from sqlalchemy.exc import ProgrammingError

from app.provisioning.grants import apply_tenant_runtime_grants
from app.revision import EXPECTED_TENANT_REVISION
from tests.helpers.migraciones import BACKEND_DIR, PSY_TEST_URL, SA_TEST_URL, alembic, esquema_en, sql


_FUNCIONES_REEMPLAZADAS = (
    "fn_cerrar_seguimiento(integer,jsonb,text,text)",
    "fn_crear_actividad(integer,integer,text,text,text,jsonb,text,text)",
    "fn_actividad_pendiente(integer)",
    "fn_procesar_movimiento(integer)",
    "fn_cancelar_movimiento(integer,text)",
)
_FUNCION_DIRECTA = "fn_cerrar_consumo_directo(integer,jsonb,text,text,text,text)"
_FUNCION_FOLIO = "fn_siguiente_folio_consumo()"


def _historia() -> dict:
    return {
        tabla: sql(f"SELECT to_jsonb(t) FROM {tabla} t ORDER BY id")
        for tabla in ("actas_reportes", "actividades_reportes", "auditoria_eventos")
    }


def _definiciones() -> list:
    return sql(
        "SELECT pg_get_functiondef(firma::regprocedure) FROM unnest(%s::text[]) AS firma",
        (list(_FUNCIONES_REEMPLAZADAS),),
    )


def _crear_unidad() -> int:
    return sql("INSERT INTO equipos (nombre) VALUES ('Unidad T01') RETURNING equipo_id")[0][0]


def test_migracion_0033_backfill_y_downgrade_conservan_historia() -> None:
    with esquema_en("0032"):
        equipo = _crear_unidad()
        material = sql(
            "INSERT INTO catalogo_materiales (codigo, descripcion, u_m, valor_unitario) "
            "VALUES ('T01', 'Material T01', 'PZ', 24.50) RETURNING id_lista"
        )[0][0]
        tardio, temprano, empate = [fila[0] for fila in sql(
            "INSERT INTO seguimientos (equipo_id, usuario, estado, closed_at) VALUES "
            "(%s, 'qa', 'CERRADA', '2026-10-02 12:00+00'), "
            "(%s, 'qa', 'CERRADA', '2026-10-01 12:00+00'), "
            "(%s, 'qa', 'CERRADA', '2026-10-02 12:00+00') RETURNING id",
            (equipo, equipo, equipo),
        )]
        sql(
            "INSERT INTO seguimiento_items (seguimiento_id, material_id, cantidad_tomada, cantidad_consumida) "
            "VALUES (%s, %s, 2.5, 2.5), (%s, %s, 2.5, 0)",
            (tardio, material, empate, material),
        )
        acta = sql(
            "INSERT INTO actas_reportes (tipo, seguimiento_id, snapshot) "
            "VALUES ('CONSUMO', %s, '{\"items\":[],\"equipo_id\":1}') RETURNING id",
            (tardio,),
        )[0][0]
        sql(
            "SELECT fn_crear_actividad(%s, %s, 'Camioneta', 'Cliente', 'Dirección', "
            "'[\"Instalación\"]'::jsonb, NULL, 'qa')",
            (equipo, tardio),
        )
        abierto = sql(
            "INSERT INTO seguimientos (equipo_id, usuario, observaciones) "
            "VALUES (%s, 'qa', 'Apertura T01') RETURNING id",
            (equipo,),
        )[0][0]
        sql(
            "INSERT INTO seguimiento_items (seguimiento_id, material_id, cantidad_tomada) VALUES (%s, %s, 2)",
            (abierto, material),
        )
        sql(
            "INSERT INTO inventario_equipos (equipo_id, material_id, stock_actual) VALUES (%s, %s, 2)",
            (equipo, material),
        )
        historia_antes = _historia()
        funciones_antes = _definiciones()

        alembic("upgrade", "0033")
        assert sql("SELECT version_num FROM alembic_version") == [("0033",)]
        assert sql(
            "SELECT f.folio_num, f.seguimiento_id, f.equipo_id, f.acta_id, "
            "f.fecha_cierre = s.closed_at, f.materiales "
            "FROM consumo_folios f JOIN seguimientos s ON s.id = f.seguimiento_id "
            "ORDER BY f.folio_num"
        ) == [
            (1, temprano, equipo, None, True, []),
            (2, tardio, equipo, acta, True, [{
                "material_id": material, "codigo": "T01", "descripcion": "Material T01",
                "u_m": "PZ", "cantidad_consumida": 2.5, "valor_unitario": None,
            }]),
            (3, empate, equipo, None, True, []),
        ]
        assert _historia() == historia_antes
        assert sql(
            "SELECT pg_get_function_result(firma::regprocedure) FROM unnest(%s::text[]) AS firma",
            ([_FUNCION_DIRECTA, _FUNCION_FOLIO, *_FUNCIONES_REEMPLAZADAS],),
        ) == [
            ("jsonb",), ("integer",), ("void",), ("integer",),
            ("TABLE(seguimiento_id integer, fecha_cierre timestamp with time zone, materiales jsonb)",),
            ("void",), ("void",),
        ]
        for (original,), (vigente,) in zip(funciones_antes[-2:], _definiciones()[-2:], strict=True):
            inicio = vigente.index("    -- Bloquear las filas existentes de la Unidad")
            fin = vigente.index("\n\n", inicio) + 2
            prebloqueo = vigente[inicio:fin]
            assert "SELECT DISTINCT md.material_id" in prebloqueo
            assert "ORDER BY ie.material_id ASC, ie.equipo_id ASC\n    FOR UPDATE;" in prebloqueo
            assert fin < vigente.index("    FOR v_rec IN SELECT")
            assert vigente[:inicio] + vigente[fin:] == original
        assert sql(
            "SELECT tgfoid::regprocedure::text, tgtype FROM pg_trigger "
            "WHERE tgrelid = 'consumo_folios'::regclass "
            "AND tgname = 'tg_ledger_consumo_folios_inmutable'"
        ) == [("fn_bloquear_mutacion_ledger()", 27)]  # BEFORE ROW | UPDATE | DELETE

        # AC-CDIR-007.1: el drenaje cierra el registro legado y emite un folio.
        sql(
            "SELECT fn_cerrar_seguimiento(%s, %s, 'qa', 'Cierre legado T01')",
            (abierto, Jsonb([{"material_id": material, "cantidad_consumida": 1}])),
        )
        assert sql(
            "SELECT s.estado, f.folio_num, f.equipo_id, f.fecha_cierre = s.closed_at, "
            "a.snapshot->>'folio', s.observaciones, a.snapshot->>'observaciones_cierre' "
            "FROM seguimientos s JOIN consumo_folios f ON f.seguimiento_id = s.id "
            "JOIN actas_reportes a ON a.id = f.acta_id AND a.seguimiento_id = s.id "
            "WHERE s.id = %s AND a.tipo = 'CONSUMO'",
            (abierto,),
        ) == [("CERRADA", 4, equipo, True, "C-0004", "Apertura T01", "Cierre legado T01")]
        historia_tras_cierre = _historia()

        alembic("downgrade", "0032")
        assert sql("SELECT version_num FROM alembic_version") == [("0032",)]
        assert sql(
            "SELECT to_regclass('consumo_folios'), to_regprocedure(%s), to_regprocedure(%s)",
            (_FUNCION_DIRECTA, _FUNCION_FOLIO),
        ) == [(None, None, None)]
        assert _definiciones() == funciones_antes
        assert _historia() == historia_tras_cierre


def test_migracion_0033_rechaza_cierre_sin_fecha() -> None:
    with esquema_en("0032"):
        equipo = _crear_unidad()
        seguimiento = sql(
            "INSERT INTO seguimientos (equipo_id, usuario, estado) "
            "VALUES (%s, 'qa', 'CERRADA') RETURNING id", (equipo,),
        )[0][0]
        try:
            fallo = alembic("upgrade", "0033", ok=False)
            assert fallo.returncode != 0
            assert "seguimiento CERRADA sin closed_at" in fallo.stderr
            assert sql("SELECT version_num, to_regclass('consumo_folios') FROM alembic_version") == [
                ("0032", None)
            ]
        finally:
            sql("DELETE FROM seguimientos WHERE id = %s", (seguimiento,))


def test_migracion_0033_aborta_si_el_total_de_folios_no_coincide(monkeypatch) -> None:
    with esquema_en("0032"):
        equipo = _crear_unidad()
        sql(
            "INSERT INTO seguimientos (equipo_id, usuario, estado, closed_at) "
            "VALUES (%s, 'qa', 'CERRADA', now())", (equipo,),
        )
        revision = ScriptDirectory(str(BACKEND_DIR / "alembic")).get_revision("0033")
        assert revision is not None
        migracion = revision.module
        # Suprime la inserción durante el backfill para ejercer su comprobación real.
        monkeypatch.setattr(
            migracion, "_BACKFILL",
            "CREATE RULE omitir_folio_t01 AS ON INSERT TO consumo_folios DO INSTEAD NOTHING;\n"
            + migracion._BACKFILL,
        )
        engine = create_engine(SA_TEST_URL)
        try:
            with pytest.raises(ProgrammingError, match="el total de folios no coincide"):
                with engine.begin() as conn, Operations.context(MigrationContext.configure(conn)):
                    migracion.upgrade()
        finally:
            engine.dispose()
        assert sql("SELECT version_num, to_regclass('consumo_folios') FROM alembic_version") == [
            ("0032", None)
        ]


async def test_revision_0032_es_denegada_por_el_resolvedor(client_admin) -> None:
    assert EXPECTED_TENANT_REVISION == "0033"
    with esquema_en("0032"):
        respuesta = await client_admin.get("/api/v1/equipos")
        assert respuesta.status_code == 503
        assert respuesta.json()["error"]["code"] == "TENANT_SCHEMA_MISMATCH"
    assert (await client_admin.get("/api/v1/equipos")).status_code == 200


def _privilegios_folios(rol: str) -> dict[str, bool]:
    return dict(sql(
        "SELECT permiso, has_table_privilege(%s, 'consumo_folios', permiso) "
        "FROM unnest(ARRAY['SELECT','INSERT','UPDATE','DELETE','TRUNCATE','REFERENCES','TRIGGER']) AS permiso",
        (rol,),
    ))


def test_grants_0033_en_actualizacion_y_aprovisionamiento() -> None:
    rol_actualizado = "dms_s03_actualizado_rt"
    rol_nuevo = "dms_s03_nuevo_rt"
    sql(f"CREATE ROLE {rol_nuevo} NOLOGIN")
    with esquema_en("0031"):
        with psycopg.connect(PSY_TEST_URL, autocommit=True) as conn:
            apply_tenant_runtime_grants(conn, rol_actualizado, "p2admin")
        assert sql("SELECT to_regclass('consumo_folios')") == [(None,)]
        alembic("upgrade", "0032")
        alembic("upgrade", "0033")

        permisos = _privilegios_folios(rol_actualizado)
        assert {nombre for nombre, concedido in permisos.items() if concedido} == {"SELECT", "INSERT"}
        assert not any(_privilegios_folios(rol_nuevo).values())
        equipo = _crear_unidad()
        material = sql(
            "INSERT INTO catalogo_materiales (descripcion, u_m, valor_unitario) "
            "VALUES ('Material ACL T01', 'PZ', 15) RETURNING id_lista"
        )[0][0]
        sql(
            "INSERT INTO inventario_equipos (equipo_id, material_id, stock_actual) VALUES (%s, %s, 2)",
            (equipo, material),
        )
        # AC-CDIR-001.1: el CHECK de prueba rechaza incluso un estado ABIERTA transitorio.
        sql("ALTER TABLE seguimientos ADD CONSTRAINT ck_t01_sin_abiertas CHECK (estado = 'CERRADA')")
        try:
            with psycopg.connect(PSY_TEST_URL, user=rol_actualizado) as conn:
                cierre = conn.execute(
                    "SELECT fn_cerrar_consumo_directo(%s, %s, 'qa', 'Consumo T01', 't01-acl', 'America/Mexico_City')",
                    (equipo, Jsonb([{"material_id": material, "cantidad_consumida": 1}])),
                ).fetchone()
                assert cierre is not None
                seguimiento = cierre[0]["seguimiento_id"]
                assert conn.execute(
                    "SELECT id, estado, closed_at IS NOT NULL, observaciones FROM seguimientos WHERE equipo_id = %s",
                    (equipo,),
                ).fetchall() == [(seguimiento, "CERRADA", True, "Consumo T01")]
                assert conn.execute(
                    "SELECT material_id, cantidad_tomada, cantidad_consumida "
                    "FROM seguimiento_items WHERE seguimiento_id = %s",
                    (seguimiento,),
                ).fetchall() == [(material, 1, 1)]
                assert conn.execute(
                    "SELECT snapshot->>'observaciones', snapshot->>'observaciones_cierre' "
                    "FROM actas_reportes WHERE id = %s",
                    (cierre[0]["acta_id"],),
                ).fetchone() == ("Consumo T01", "Consumo T01")
                assert conn.execute(
                    "SELECT seguimiento_id FROM fn_actividad_pendiente(%s)", (equipo,),
                ).fetchone() == (seguimiento,)
                conn.execute(
                    "SELECT fn_crear_actividad(%s, %s, 'Camioneta', 'Cliente', 'Dirección', "
                    "'[\"Instalación\"]'::jsonb, NULL, 'qa')",
                    (equipo, seguimiento),
                )
        finally:
            sql("ALTER TABLE seguimientos DROP CONSTRAINT ck_t01_sin_abiertas")

        with psycopg.connect(PSY_TEST_URL, autocommit=True) as conn:
            apply_tenant_runtime_grants(conn, rol_nuevo, "p2admin")
        assert _privilegios_folios(rol_nuevo) == permisos
