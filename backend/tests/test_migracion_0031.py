"""Migración 0031 (account_id en equipos_integrantes + targeting de
migraciones por tenant) — pruebas IN-PLACE sobre `p2_test` (véase
tests/helpers/migraciones.py) más un clúster temporal aislado para los
casos de `-x tenant_url=`. Cada prueba degrada p2_test a 0030, verifica
creación/eliminación de objetos y restaura SIEMPRE la cabeza.

Cubre T7: columna `equipos_integrantes.account_id uuid NULL` con índice
(REQ-RBAC-007), downgrade que restaura exactamente 0030, ciclo
up→down→up sin pérdida de filas, escaneo estático sin DROP TABLE/TRUNCATE/
DISABLE TRIGGER (AC-MIGR-009.1), equivalencia de esquema cabeza 0031 vs
0030 más solo los objetos de 0031 (AC-MIGR-010.1), `env.py` con
`-x tenant_url=` y caída a `DATABASE_URL`, y `EXPECTED_TENANT_REVISION`.
"""

import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from typing import Iterator

import psycopg
import pytest

from tests.helpers.cluster_temporal import cluster_temporal, pg_tool
from tests.helpers.migraciones import BACKEND_DIR, alembic, esquema_en, sql

_INDICE_0031 = "ix_equipos_integrantes_account_id"
_TRIGGERS_LEDGER = (
    "tg_ledger_auditoria_inmutable",
    "tg_ledger_actas_inmutable",
    "tg_ledger_actividades_inmutable",
)


def _rev() -> str:
    return sql("SELECT version_num FROM alembic_version")[0][0]


def _columnas_integrantes() -> list[tuple]:
    return sql(
        "SELECT column_name, data_type, is_nullable, column_default "
        "FROM information_schema.columns "
        "WHERE table_name = 'equipos_integrantes' ORDER BY ordinal_position"
    )


def _indices_integrantes() -> list[str]:
    return [
        str(fila[0])
        for fila in sql(
            "SELECT indexname FROM pg_indexes "
            "WHERE tablename = 'equipos_integrantes' ORDER BY indexname"
        )
    ]


def _ledger_habilitados() -> list[tuple]:
    return sql(
        "SELECT tgname, tgenabled FROM pg_trigger WHERE tgname IN "
        "('tg_ledger_auditoria_inmutable','tg_ledger_actas_inmutable',"
        "'tg_ledger_actividades_inmutable') ORDER BY tgname"
    )


def _snapshot() -> dict[str, list[str]]:
    return {
        "tablas": sorted(
            str(f[0])
            for f in sql(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = 'public' AND table_type = 'BASE TABLE' "
                "AND table_name <> 'alembic_version' ORDER BY table_name"
            )
        ),
        "columnas": sorted(
            str(f[0])
            for f in sql(
                "SELECT table_name || '.' || column_name || '|' || data_type "
                "|| '|' || is_nullable || '|' || "
                "coalesce(column_default, '') "
                "FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name <> "
                "'alembic_version' ORDER BY table_name, ordinal_position"
            )
        ),
        "constraints": sorted(
            str(f[0])
            for f in sql(
                "SELECT conrelid::regclass::text || ':' || conname || ':' || "
                "pg_get_constraintdef(oid) FROM pg_constraint "
                "WHERE connamespace = 'public'::regnamespace AND "
                "conrelid <> 'alembic_version'::regclass "
                "ORDER BY conname"
            )
        ),
        "indices": sorted(
            str(f[0])
            for f in sql(
                "SELECT indexname || '|' || indexdef FROM pg_indexes "
                "WHERE schemaname = 'public' AND tablename <> "
                "'alembic_version' ORDER BY indexname"
            )
        ),
        "triggers": sorted(
            str(f[0])
            for f in sql(
                "SELECT tgname || '|' || tgenabled::text FROM pg_trigger "
                "WHERE NOT tgisinternal ORDER BY tgname"
            )
        ),
        "funciones": sorted(
            str(f[0])
            for f in sql(
                "SELECT proname || '(' || "
                "pg_get_function_identity_arguments(oid) || ')' "
                "FROM pg_proc WHERE pronamespace = 'public'::regnamespace "
                "ORDER BY 1"
            )
        ),
        "vistas": sorted(
            str(f[0])
            for f in sql(
                "SELECT table_name FROM information_schema.views "
                "WHERE table_schema = 'public' ORDER BY table_name"
            )
        ),
    }


def test_req_mig_009_010_upgrade_0031_columna_e_indice() -> None:
    """T7 (plan §2.2): 0030→0031 añade SOLO `account_id uuid NULL` con
    índice no único; nada preexistente cambia y los triggers del ledger
    siguen habilitados."""
    with esquema_en("0030"):
        assert _columnas_integrantes() == [
            ("id", "integer", "NO", "nextval('equipos_integrantes_id_seq'::regclass)"),
            ("equipo_id", "integer", "NO", None),
            ("usuario", "character varying", "NO", None),
        ]
        assert _INDICE_0031 not in _indices_integrantes()

        alembic("upgrade", "0031")
        assert _rev() == "0031"
        assert _columnas_integrantes() == [
            ("id", "integer", "NO", "nextval('equipos_integrantes_id_seq'::regclass)"),
            ("equipo_id", "integer", "NO", None),
            ("usuario", "character varying", "NO", None),
            ("account_id", "uuid", "YES", None),
        ]
        assert _INDICE_0031 in _indices_integrantes()
        assert sql(
            "SELECT indexdef FROM pg_indexes WHERE indexname = %s",
            (_INDICE_0031,),
        )[0][0].startswith(
            f"CREATE INDEX {_INDICE_0031} ON public.equipos_integrantes "
            "USING btree (account_id)"
        )
        assert _ledger_habilitados() == [
            ("tg_ledger_actas_inmutable", "O"),
            ("tg_ledger_actividades_inmutable", "O"),
            ("tg_ledger_auditoria_inmutable", "O"),
        ]


def test_req_mig_010_downgrade_restaura_0030_y_preserva_filas() -> None:
    """T7: el downgrade elimina SOLO la columna y su índice; las filas
    existentes de `equipos_integrantes` (id/equipo_id/usuario) permanecen
    intactas y el resto del esquema 0030 no cambia."""
    with esquema_en("0030"):
        eq = sql("INSERT INTO equipos (nombre) VALUES ('U31') RETURNING equipo_id")[0][0]
        sql(
            "INSERT INTO equipos_integrantes (equipo_id, usuario) "
            "VALUES (%s, 'legado-31')",
            (eq,),
        )

        alembic("upgrade", "0031")
        assert sql(
            "SELECT account_id FROM equipos_integrantes WHERE usuario = 'legado-31'"
        ) == [(None,)]

        alembic("downgrade", "0030")
        assert _rev() == "0030"
        assert _columnas_integrantes() == [
            ("id", "integer", "NO", "nextval('equipos_integrantes_id_seq'::regclass)"),
            ("equipo_id", "integer", "NO", None),
            ("usuario", "character varying", "NO", None),
        ]
        assert _INDICE_0031 not in _indices_integrantes()
        assert sql(
            "SELECT equipo_id, usuario FROM equipos_integrantes "
            "WHERE usuario = 'legado-31'"
        ) == [(eq, "legado-31")]
        assert sql(
            "SELECT count(*) FROM pg_constraint "
            "WHERE conname = 'uq_equipos_integrantes_usuario'"
        ) == [(1,)]
        assert _ledger_habilitados() == [
            ("tg_ledger_actas_inmutable", "O"),
            ("tg_ledger_actividades_inmutable", "O"),
            ("tg_ledger_auditoria_inmutable", "O"),
        ]


def test_req_mig_010_ciclo_upgrade_downgrade_upgrade() -> None:
    """T7: round trip 0030→0031→0030→0031 queda completo y operativo, sin
    pérdida de datos."""
    with esquema_en("0030"):
        eq = sql(
            "INSERT INTO equipos (nombre) VALUES ('U31-ciclo') "
            "RETURNING equipo_id"
        )[0][0]
        sql(
            "INSERT INTO equipos_integrantes (equipo_id, usuario) "
            "VALUES (%s, 'ciclo-31')",
            (eq,),
        )
        alembic("upgrade", "0031")
        alembic("downgrade", "0030")
        assert _rev() == "0030"
        alembic("upgrade", "0031")

        assert _rev() == "0031"
        assert _INDICE_0031 in _indices_integrantes()
        assert sql(
            "SELECT count(*) FROM equipos_integrantes WHERE usuario = 'ciclo-31'"
        ) == [(1,)]
        assert sql(
            "SELECT account_id FROM equipos_integrantes WHERE usuario = 'ciclo-31'"
        ) == [(None,)]


def test_req_mig_009_escaneo_estatico_sin_destructivos() -> None:
    """AC-MIGR-009.1: la revisión 0031 no contiene DROP TABLE, TRUNCATE ni
    DISABLE TRIGGER (el downgrade solo elimina sus propios objetos)."""
    ruta = BACKEND_DIR / "alembic" / "versions" / "0031_equipos_account_id.py"
    contenido = ruta.read_text(encoding="utf-8").upper()
    for prohibido in ("DROP TABLE", "TRUNCATE", "DISABLE TRIGGER"):
        assert prohibido not in contenido, prohibido


def test_req_mig_010_schema_head_equivale_a_0030_mas_0031() -> None:
    """AC-MIGR-010.1: el esquema a cabeza (0031) difiere del esquema 0030
    exactamente en `equipos_integrantes.account_id` y su índice; tablas,
    constraints, triggers, funciones y vistas son idénticos."""
    from app.revision import EXPECTED_TENANT_REVISION

    assert EXPECTED_TENANT_REVISION == "0031"

    with esquema_en("0030"):
        antes = _snapshot()
        alembic("upgrade", "0031")
        despues = _snapshot()

    for clave in ("tablas", "constraints", "triggers", "funciones", "vistas"):
        assert despues[clave] == antes[clave], clave

    faltantes_columnas = sorted(set(despues["columnas"]) - set(antes["columnas"]))
    sobrantes_columnas = sorted(set(antes["columnas"]) - set(despues["columnas"]))
    assert sobrantes_columnas == []
    assert faltantes_columnas == ["equipos_integrantes.account_id|uuid|YES|"]

    faltantes_indices = sorted(set(despues["indices"]) - set(antes["indices"]))
    sobrantes_indices = sorted(set(antes["indices"]) - set(despues["indices"]))
    assert sobrantes_indices == []
    assert len(faltantes_indices) == 1
    assert faltantes_indices[0].startswith(f"{_INDICE_0031}|CREATE INDEX ")


def _nativa(url: str) -> str:
    from sqlalchemy.engine import make_url

    return make_url(url).set(drivername="postgresql").render_as_string(
        hide_password=False
    )


def _sync_rev(url: str) -> str:
    with psycopg.connect(_nativa(url), autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT version_num FROM alembic_version")
            fila = cur.fetchone()
            assert fila is not None
            return str(fila[0])


def _tiene_version(url: str) -> bool:
    with psycopg.connect(_nativa(url), autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT to_regclass('alembic_version') IS NOT NULL"
            )
            fila = cur.fetchone()
            assert fila is not None
            return bool(fila[0])


def _alembic_tenant(
    cluster: dict[str, str], *args: str, ok: bool = True
) -> subprocess.CompletedProcess[str]:
    env = {key: value for key, value in os.environ.items()}
    for clave in (
        "P2_ADMIN_DATABASE_URL",
        "P2_TEST_DATABASE_URL",
        "P2_MFA_ENCRYPTION_KEY",
        "P2_MFA_ENCRYPTION_KEYS",
        "P2_CONTROL_DATABASE_URL",
    ):
        env.pop(clave, None)
    env.update(
        {
            "P2_ENV": "development",
            "ALLOWED_ORIGINS": "http://localhost:5173,http://127.0.0.1:5173",
            "P2_DATABASE_URL": cluster["x_url"],
        }
    )
    r = subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
    )
    if ok:
        assert r.returncode == 0, r.stderr[-2000:]
    return r


@pytest.fixture(scope="module")
def cluster() -> Iterator[dict[str, str]]:
    if pg_tool("initdb") is None or pg_tool("pg_ctl") is None:
        pytest.skip("binarios de PostgreSQL no disponibles")

    with cluster_temporal() as info:
        admin_url = info["admin_url"]
        sock = info["sock"]
        with psycopg.connect(admin_url, autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute("CREATE DATABASE dms_t_x_test")
                cur.execute("CREATE DATABASE dms_t_y_test")

        yield {
            "admin_url": admin_url,
            "x_url": f"postgresql+psycopg://p2admin@/dms_t_x_test?host={sock}",
            "y_url": f"postgresql+psycopg://p2admin@/dms_t_y_test?host={sock}",
        }


def test_req_mig_010_env_acepta_tenant_url_y_cae_a_database_url(
    cluster: dict[str, str],
) -> None:
    """T7: `-x tenant_url=` dirige la migración a la URL inyectada aunque
    `P2_DATABASE_URL` apunte a otra base; sin el argumento se usa
    `DATABASE_URL`."""
    _alembic_tenant(cluster, "-x", f"tenant_url={cluster['y_url']}", "upgrade", "head")
    assert not _tiene_version(cluster["x_url"])
    assert _sync_rev(cluster["y_url"]) == "0031"

    _alembic_tenant(cluster, "upgrade", "head")
    assert _sync_rev(cluster["x_url"]) == "0031"
    assert _sync_rev(cluster["y_url"]) == "0031"


def test_req_mig_010_constante_de_revision_esperada() -> None:
    """T7 (plan §2.2): `EXPECTED_TENANT_REVISION` vive junto a la aplicación
    y coincide con la revisión 0031."""
    import app.revision

    modulo = importlib.util.spec_from_file_location(
        "m0031", BACKEND_DIR / "alembic" / "versions" / "0031_equipos_account_id.py"
    )
    assert modulo and modulo.loader
    migracion = importlib.util.module_from_spec(modulo)
    modulo.loader.exec_module(migracion)

    assert migracion.revision == "0031"
    assert migracion.down_revision == "0030"
    assert app.revision.EXPECTED_TENANT_REVISION == "0031"
