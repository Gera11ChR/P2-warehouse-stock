"""T8 — rol runtime de tenant y rutina única de privilegios.

Cubre REQ-PROV-005 (mínimo privilegio), REQ-PROV-009 (planos separados) y
REQ-RBAC-003 (ledger append-only) sobre el entorno PostgreSQL aislado de
T6: base de control más dos bases operativas con identificadores
solapados. La rutina se aplica igual a un rol con nombre de `p2`
(`dms_p2_rt`) y a un tenant nuevo (`dms_t_b_rt`).

El clúster es efímero (initdb/pg_ctl en /tmp/opencode) y se destruye al
terminar el módulo; no se toca `p2` ni `p2_test`.
"""

from __future__ import annotations

from typing import Any, Iterator

import psycopg
import psycopg.errors
import pytest

from app.provisioning.grants import (
    LEDGER_TABLES,
    GrantError,
    apply_tenant_runtime_grants,
)
from tests.helpers.cluster_temporal import pg_tool
from tests.helpers.entorno_aislado import crear_entorno_aislado

pytestmark = pytest.mark.critical

_CONTROL_DATABASE = "dms_ctl_test"
_CONTROL_RUNTIME_ROLE = "dms_control_rt"
_TENANT_A_DATABASE = "dms_t_a_test"
_TENANT_B_DATABASE = "dms_t_b_test"
_P2_RUNTIME_ROLE = "dms_p2_rt"
_TENANT_B_RUNTIME_ROLE = "dms_t_b_rt"
_OWNER_ROLE = "p2admin"


def _sql(
    url: str,
    query: str,
    params: tuple[Any, ...] = (),
    *,
    autocommit: bool = True,
) -> list[tuple[Any, ...]]:
    with psycopg.connect(url, autocommit=autocommit) as conn:
        with conn.cursor() as cur:
            cur.execute(query, params)
            if cur.description is not None:
                return cur.fetchall()
            return []


def _role_url(sock: str, database: str, role: str) -> str:
    return f"postgresql://{role}@/{database}?host={sock}"


def _apply(
    url: str,
    runtime_role: str,
    *,
    control: bool = True,
) -> Any:
    with psycopg.connect(url, autocommit=True) as conn:
        return apply_tenant_runtime_grants(
            conn,
            runtime_role,
            _OWNER_ROLE,
            control_database=_CONTROL_DATABASE if control else None,
            control_runtime_role=(
                _CONTROL_RUNTIME_ROLE if control else None
            ),
        )


@pytest.fixture(scope="module")
def entorno_t8() -> Iterator[dict[str, Any]]:
    if pg_tool("initdb") is None or pg_tool("pg_ctl") is None:
        pytest.skip("binarios de PostgreSQL no disponibles")

    with crear_entorno_aislado() as info:
        admin_url = info["admin_url"]
        _sql(
            admin_url,
            "CREATE ROLE dms_control_rt LOGIN NOSUPERUSER NOCREATEDB "
            "NOCREATEROLE NOREPLICATION NOBYPASSRLS",
        )
        _apply(info["tenant_a_native_url"], _P2_RUNTIME_ROLE)
        _apply(info["tenant_b_native_url"], _TENANT_B_RUNTIME_ROLE)
        yield info


def _assert_denied_connection(url: str) -> None:
    with pytest.raises(psycopg.OperationalError) as exc:
        with psycopg.connect(url, connect_timeout=3):
            pass
    message = str(exc.value)
    assert "permission denied for database" in message
    assert "CONNECT privilege" in message
    if exc.value.sqlstate is not None:
        assert exc.value.sqlstate == "42501"


def _has_database_privilege(
    url: str,
    role: str,
    database: str,
    privilege: str,
) -> bool:
    return bool(
        _sql(
            url,
            "SELECT has_database_privilege(%s, %s, %s)",
            (role, database, privilege),
        )[0][0]
    )


def _has_table_privilege(
    url: str,
    role: str,
    table: str,
    privilege: str,
) -> bool:
    return bool(
        _sql(
            url,
            "SELECT has_table_privilege(%s, %s, %s)",
            (role, table, privilege),
        )[0][0]
    )


def _runtime_attributes(url: str, role: str) -> tuple[Any, ...]:
    return _sql(
        url,
        "SELECT rolcanlogin, rolsuper, rolcreatedb, rolcreaterole, "
        "rolreplication, rolbypassrls FROM pg_roles WHERE rolname = %s",
        (role,),
    )[0]


def _assert_runtime_grants(
    native_url: str,
    role: str,
    database: str,
) -> None:
    assert _runtime_attributes(native_url, role) == (
        True,
        False,
        False,
        False,
        False,
        False,
    )

    assert _has_database_privilege(
        native_url, role, database, "CONNECT"
    )
    assert not _has_database_privilege(
        native_url, role, database, "TEMP"
    )
    assert not _has_database_privilege(
        native_url, role, database, "CREATE"
    )

    assert _sql(
        native_url,
        "SELECT has_schema_privilege(%s, 'public', 'USAGE'), "
        "has_schema_privilege(%s, 'public', 'CREATE')",
        (role, role),
    )[0] == (True, False)

    for privilege in ("SELECT", "INSERT", "UPDATE", "DELETE"):
        assert _has_table_privilege(
            native_url, role, "secciones", privilege
        ), privilege
    assert not _has_table_privilege(
        native_url, role, "secciones", "TRUNCATE"
    )

    for table in LEDGER_TABLES:
        assert _has_table_privilege(
            native_url, role, table, "SELECT"
        ), table
        assert _has_table_privilege(
            native_url, role, table, "INSERT"
        ), table
        for privilege in (
            "UPDATE",
            "DELETE",
            "TRUNCATE",
            "TRIGGER",
            "REFERENCES",
        ):
            assert not _has_table_privilege(
                native_url, role, table, privilege
            ), (table, privilege)

    assert _sql(
        native_url,
        "SELECT has_function_privilege(%s, "
        "'fn_bloquear_mutacion_ledger()', 'EXECUTE')",
        (role,),
    )[0][0] is True


def test_REQ_PROV_005_rol_runtime_p2_y_tenant_nuevo(
    entorno_t8: dict[str, Any],
) -> None:
    _assert_runtime_grants(
        entorno_t8["tenant_a_native_url"],
        _P2_RUNTIME_ROLE,
        _TENANT_A_DATABASE,
    )
    _assert_runtime_grants(
        entorno_t8["tenant_b_native_url"],
        _TENANT_B_RUNTIME_ROLE,
        _TENANT_B_DATABASE,
    )


def test_REQ_PROV_005_conexion_solo_a_su_base(
    entorno_t8: dict[str, Any],
) -> None:
    sock = entorno_t8["sock"]
    tenant_a_runtime = _role_url(
        sock, _TENANT_A_DATABASE, _P2_RUNTIME_ROLE
    )
    tenant_b_runtime = _role_url(
        sock, _TENANT_B_DATABASE, _TENANT_B_RUNTIME_ROLE
    )
    control_runtime = _role_url(
        sock, _CONTROL_DATABASE, _CONTROL_RUNTIME_ROLE
    )

    with psycopg.connect(tenant_a_runtime) as conn:
        assert conn.execute(
            "SELECT current_database()"
        ).fetchone() == (_TENANT_A_DATABASE,)
    with psycopg.connect(tenant_b_runtime) as conn:
        assert conn.execute(
            "SELECT current_database()"
        ).fetchone() == (_TENANT_B_DATABASE,)
    with psycopg.connect(control_runtime) as conn:
        assert conn.execute(
            "SELECT current_database()"
        ).fetchone() == (_CONTROL_DATABASE,)

    for url in (
        _role_url(sock, _TENANT_B_DATABASE, _P2_RUNTIME_ROLE),
        _role_url(sock, _CONTROL_DATABASE, _P2_RUNTIME_ROLE),
        _role_url(sock, _TENANT_A_DATABASE, _TENANT_B_RUNTIME_ROLE),
        _role_url(sock, _CONTROL_DATABASE, _TENANT_B_RUNTIME_ROLE),
        _role_url(sock, _TENANT_A_DATABASE, _CONTROL_RUNTIME_ROLE),
        _role_url(sock, _TENANT_B_DATABASE, _CONTROL_RUNTIME_ROLE),
    ):
        _assert_denied_connection(url)


def test_REQ_PROV_005_privilegios_por_defecto_para_objetos_futuros(
    entorno_t8: dict[str, Any],
) -> None:
    native_url = entorno_t8["tenant_a_native_url"]
    runtime_url = _role_url(
        entorno_t8["sock"], _TENANT_A_DATABASE, _P2_RUNTIME_ROLE
    )

    _sql(
        native_url,
        "CREATE TABLE t8_futura ("
        "id SERIAL PRIMARY KEY, valor INTEGER NOT NULL)",
    )
    _sql(
        native_url,
        "CREATE FUNCTION t8_echo() RETURNS integer "
        "LANGUAGE sql AS $$ SELECT 42 $$",
    )

    _sql(
        runtime_url,
        "INSERT INTO t8_futura (valor) VALUES (7)",
    )
    assert _sql(
        runtime_url, "SELECT valor FROM t8_futura"
    ) == [(7,)]
    _sql(runtime_url, "UPDATE t8_futura SET valor = 8")
    _sql(runtime_url, "DELETE FROM t8_futura")
    assert _sql(runtime_url, "SELECT t8_echo()") == [(42,)]
    assert _sql(
        runtime_url, "SELECT nextval('t8_futura_id_seq')"
    )[0][0] == 2


def test_REQ_RBAC_003_ledger_append_only_para_runtime(
    entorno_t8: dict[str, Any],
) -> None:
    native_url = entorno_t8["tenant_a_native_url"]
    runtime_url = _role_url(
        entorno_t8["sock"], _TENANT_A_DATABASE, _P2_RUNTIME_ROLE
    )

    _sql(
        native_url,
        "INSERT INTO auditoria_eventos (tipo_accion, resultado) "
        "VALUES ('T8_OWNER', 'OK')",
    )
    _sql(
        runtime_url,
        "INSERT INTO auditoria_eventos (tipo_accion, resultado) "
        "VALUES ('T8_RUNTIME', 'OK')",
    )
    assert _sql(
        runtime_url,
        "SELECT count(*) FROM auditoria_eventos "
        "WHERE tipo_accion = 'T8_RUNTIME'",
    ) == [(1,)]

    for statement in (
        "UPDATE auditoria_eventos SET resultado = 'X' "
        "WHERE tipo_accion = 'T8_RUNTIME'",
        "DELETE FROM auditoria_eventos "
        "WHERE tipo_accion = 'T8_RUNTIME'",
        "TRUNCATE auditoria_eventos",
        "ALTER TABLE auditoria_eventos "
        "DISABLE TRIGGER tg_ledger_auditoria_inmutable",
        "DROP TRIGGER tg_ledger_auditoria_inmutable "
        "ON auditoria_eventos",
        "SET session_replication_role = 'replica'",
    ):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            _sql(runtime_url, statement)

    with pytest.raises(psycopg.errors.RaiseException):
        _sql(
            native_url,
            "UPDATE auditoria_eventos SET resultado = 'X' "
            "WHERE tipo_accion = 'T8_OWNER'",
        )


def test_REQ_PROV_009_runtime_no_puede_aprovisionar(
    entorno_t8: dict[str, Any],
) -> None:
    runtime_url = _role_url(
        entorno_t8["sock"], _TENANT_A_DATABASE, _P2_RUNTIME_ROLE
    )

    for statement in (
        "CREATE DATABASE t8_intento",
        "CREATE ROLE t8_intento",
        "CREATE SCHEMA t8_intento",
        "CREATE TABLE t8_intento (id INTEGER)",
        "ALTER TABLE secciones ADD COLUMN t8_intento INTEGER",
    ):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            _sql(runtime_url, statement)


def test_REQ_PROV_005_rutina_idempotente(
    entorno_t8: dict[str, Any],
) -> None:
    native_url = entorno_t8["tenant_a_native_url"]
    report = _apply(native_url, _P2_RUNTIME_ROLE)

    assert report.database == _TENANT_A_DATABASE
    assert report.runtime_role == _P2_RUNTIME_ROLE
    assert report.owner_role == _OWNER_ROLE
    assert report.role_created is False
    assert report.hardened_databases == (
        _TENANT_A_DATABASE,
        _CONTROL_DATABASE,
    )
    assert _sql(
        native_url,
        "SELECT count(*) FROM pg_roles WHERE rolname = %s",
        (_P2_RUNTIME_ROLE,),
    ) == [(1,)]
    _assert_runtime_grants(
        native_url, _P2_RUNTIME_ROLE, _TENANT_A_DATABASE
    )


def test_REQ_PROV_005_rechaza_rol_runtime_propietario(
    entorno_t8: dict[str, Any],
) -> None:
    with psycopg.connect(
        entorno_t8["tenant_a_native_url"], autocommit=True
    ) as conn:
        with pytest.raises(GrantError):
            apply_tenant_runtime_grants(
                conn, _OWNER_ROLE, _OWNER_ROLE
            )
