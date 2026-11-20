"""Entorno de integración aislado: un control + dos tenants (REQ-ISO-001).

Verifica el catálogo `pg_database` (AC-ISO-001.1), que las plantillas se
migraron una vez y se clonaron en `dms_ctl_test`/`dms_t_a_test`/
`dms_t_b_test`, que las tablas operativas de A y B están separadas y que
`p2`/`p2_test` no participan en este entorno.
"""

from typing import Any

import psycopg
from sqlalchemy import text

from tests.helpers.entorno_aislado import (
    CONTROL_REVISION,
    DATABASES,
    TEMPLATES,
    TENANT_REVISION,
)

_TABLAS_CONTROL = {
    "accounts",
    "account_permissions",
    "legacy_actor_map",
    "migration_manifest",
    "organizations",
    "provisioning_requests",
    "security_audit",
    "sessions",
}

_OPERATIVAS = {
    "equipos",
    "secciones",
    "catalogo_materiales",
    "categorias",
    "auditoria_eventos",
    "movimientos_cabecera",
    "inventario_almacen",
    "equipos_integrantes",
}


def _tablas(url: str) -> set[str]:
    with psycopg.connect(url, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = 'public' AND table_type = 'BASE TABLE' "
                "AND table_name <> 'alembic_version'"
            )
            return {str(fila[0]) for fila in cur.fetchall()}


def _revision(url: str) -> str:
    with psycopg.connect(url, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT version_num FROM alembic_version")
            fila = cur.fetchone()
            assert fila is not None
            return str(fila[0])


def test_REQ_ISO_001_catalogo_pg_database_control_y_dos_tenants(
    entorno_aislado: dict[str, Any],
) -> None:
    """AC-ISO-001.1: `pg_database` muestra control + dos operativas, cada
    una con sus propias tablas operativas; las plantillas existen y están
    migradas; `p2`/`p2_test` no aparecen en el clúster aislado."""
    with psycopg.connect(
        entorno_aislado["admin_url"], autocommit=True
    ) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT datname, datistemplate FROM pg_database")
            catalogo = {
                str(nombre): bool(es_plantilla)
                for nombre, es_plantilla in cur.fetchall()
            }

    for database in DATABASES:
        assert database in catalogo, database
    for plantilla in TEMPLATES:
        assert catalogo.get(plantilla) is True, plantilla
    assert "p2" not in catalogo
    assert "p2_test" not in catalogo
    assert entorno_aislado["sock"].startswith("/tmp/")

    assert _revision(entorno_aislado["control_native_url"]) == CONTROL_REVISION
    tablas_control = _tablas(entorno_aislado["control_native_url"])
    assert _TABLAS_CONTROL <= tablas_control
    assert not (_OPERATIVAS & tablas_control)

    for clave in ("tenant_a_native_url", "tenant_b_native_url"):
        url = entorno_aislado[clave]
        assert _revision(url) == TENANT_REVISION
        tablas = _tablas(url)
        assert _OPERATIVAS <= tablas
        assert not (_TABLAS_CONTROL & tablas)


async def test_REQ_ISO_001_sesiones_y_identificadores_solapados(
    entorno_aislado: dict[str, Any],
    control_session,
    tenant_a_session,
    tenant_b_session,
) -> None:
    """Las fixtures entregan sesión de control y dos sesiones de tenant con
    los mismos identificadores sembrados; cada una ve solo su base."""
    pares = (
        (control_session, "dms_ctl_test"),
        (tenant_a_session, "dms_t_a_test"),
        (tenant_b_session, "dms_t_b_test"),
    )
    for session, database in pares:
        actual = (
            await session.execute(text("SELECT current_database()"))
        ).scalar_one()
        assert actual == database

    assert (
        await control_session.execute(
            text("SELECT count(*) FROM organizations")
        )
    ).scalar_one() == 0

    for session, clave in (
        (tenant_a_session, "dms_t_a_test"),
        (tenant_b_session, "dms_t_b_test"),
    ):
        equipo = (
            await session.execute(
                text(
                    "SELECT equipo_id, nombre FROM equipos "
                    "WHERE nombre = 'Unidad Compartida T6'"
                )
            )
        ).one()
        material = (
            await session.execute(
                text(
                    "SELECT id_lista, codigo FROM catalogo_materiales "
                    "WHERE codigo = 'T6-COMPARTIDO'"
                )
            )
        ).one()
        assert equipo[1] == "Unidad Compartida T6"
        assert material[1] == "T6-COMPARTIDO"
        assert int(equipo[0]) == entorno_aislado["seed"][clave]["equipo_id"]
        assert (
            int(material[0]) == entorno_aislado["seed"][clave]["id_lista"]
        )

    await tenant_a_session.execute(
        text("INSERT INTO equipos (nombre) VALUES ('Solo A T6')")
    )
    await tenant_a_session.commit()
    assert (
        await tenant_b_session.execute(
            text(
                "SELECT count(*) FROM equipos "
                "WHERE nombre = 'Solo A T6'"
            )
        )
    ).scalar_one() == 0

