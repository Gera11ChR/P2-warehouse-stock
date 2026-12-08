"""Rutina única de privilegios del rol runtime de un tenant (T8).

Cumple REQ-PROV-005 (roles de base de datos de mínimo privilegio),
REQ-PROV-009 (planos de privilegio separados) y REQ-RBAC-003 (el ledger
sigue siendo append-only para el rol runtime).

La rutina se ejecuta con una conexión privilegiada de aprovisionamiento
(B-010: procedimiento administrativo controlado) contra la base del tenant.
Crea o actualiza el rol runtime, le concede únicamente CONNECT sobre su
propia base, DML sobre las tablas operativas, USAGE/SELECT sobre secuencias
y EXECUTE sobre funciones. En las tablas del ledger, incluido `consumo_folios`
desde 0033, deja solo SELECT/INSERT. También endurece la ACL de
la base objetivo y, cuando se indica, la de la base de control, de modo que
los roles runtime de otros tenants no puedan conectarse a ellas.

No crea bases de datos ni roles privilegiados, no mueve la propiedad de
objetos existentes y no modifica datos operativos.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

import psycopg
from psycopg import sql

LEDGER_TABLES: tuple[str, ...] = (
    "auditoria_eventos",
    "actas_reportes",
    "actividades_reportes",
)
_LEDGER_DESDE_0033 = "consumo_folios"

_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,62}$")
_RUNTIME_ROLE_RE = re.compile(r"^dms_[A-Za-z0-9_]+_rt$")


class GrantError(RuntimeError):
    """Error de configuración o de privilegios al aplicar la rutina."""


@dataclass(frozen=True)
class RuntimeGrantReport:
    database: str
    runtime_role: str
    owner_role: str
    role_created: bool
    hardened_databases: tuple[str, ...]


def _validate_identifier(value: str, label: str) -> str:
    if not isinstance(value, str) or _IDENTIFIER_RE.fullmatch(value) is None:
        raise GrantError(f"{label} inválido: {value!r}")
    return value


def _fetch_one(
    conn: psycopg.Connection[Any],
    query: str,
    params: tuple[Any, ...] = (),
) -> tuple[Any, ...]:
    row = conn.execute(query, params).fetchone()
    if row is None:
        raise GrantError("la consulta de catálogo no devolvió resultados")
    return row


def _current_database(conn: psycopg.Connection[Any]) -> str:
    return str(_fetch_one(conn, "SELECT current_database()")[0])


def _database_exists(conn: psycopg.Connection[Any], database: str) -> bool:
    return (
        _fetch_one(
            conn,
            "SELECT count(*) FROM pg_database WHERE datname = %s",
            (database,),
        )[0]
        > 0
    )


def _database_owner(conn: psycopg.Connection[Any], database: str) -> str:
    row = conn.execute(
        "SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname = %s",
        (database,),
    ).fetchone()
    if row is None:
        raise GrantError(f"la base de datos {database!r} no existe")
    return str(row[0])


def _role_exists(conn: psycopg.Connection[Any], role: str) -> bool:
    return (
        _fetch_one(
            conn,
            "SELECT count(*) FROM pg_roles WHERE rolname = %s",
            (role,),
        )[0]
        > 0
    )


def _runtime_roles(conn: psycopg.Connection[Any]) -> tuple[str, ...]:
    rows = conn.execute("SELECT rolname FROM pg_roles").fetchall()
    return tuple(
        sorted(
            str(row[0])
            for row in rows
            if _RUNTIME_ROLE_RE.fullmatch(str(row[0])) is not None
        )
    )


def _create_or_update_runtime_role(
    conn: psycopg.Connection[Any], runtime_role: str
) -> bool:
    created = not _role_exists(conn, runtime_role)
    ident = sql.Identifier(runtime_role)
    attributes = sql.SQL(
        "LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE "
        "NOREPLICATION NOBYPASSRLS"
    )
    if created:
        conn.execute(
            sql.SQL("CREATE ROLE {} {}").format(ident, attributes)
        )
    else:
        conn.execute(
            sql.SQL("ALTER ROLE {} {}").format(ident, attributes)
        )
    return created


def _assert_runtime_role_has_no_ownership(
    conn: psycopg.Connection[Any], runtime_role: str
) -> None:
    row = _fetch_one(
        conn,
        """
        SELECT
          (
            SELECT count(*)
              FROM pg_database
             WHERE datdba = (
                 SELECT oid FROM pg_roles WHERE rolname = %s
             )
          ),
          (
            SELECT count(*)
              FROM pg_class c
              JOIN pg_namespace n ON n.oid = c.relnamespace
             WHERE n.nspname NOT IN ('pg_catalog', 'information_schema')
               AND n.nspname NOT LIKE 'pg_toast%%'
               AND n.nspname NOT LIKE 'pg_temp%%'
               AND c.relowner = (
                   SELECT oid FROM pg_roles WHERE rolname = %s
               )
          ),
          (
            SELECT count(*)
              FROM pg_proc p
              JOIN pg_namespace n ON n.oid = p.pronamespace
             WHERE n.nspname NOT IN ('pg_catalog', 'information_schema')
               AND p.proowner = (
                   SELECT oid FROM pg_roles WHERE rolname = %s
               )
          ),
          (
            SELECT count(*)
              FROM pg_namespace n
             WHERE n.nspname NOT IN ('pg_catalog', 'information_schema')
               AND n.nspname NOT LIKE 'pg_toast%%'
               AND n.nspname NOT LIKE 'pg_temp%%'
               AND n.nspowner = (
                   SELECT oid FROM pg_roles WHERE rolname = %s
               )
          )
        """,
        (runtime_role, runtime_role, runtime_role, runtime_role),
    )
    if any(int(value) for value in row):
        raise GrantError(
            f"el rol runtime {runtime_role!r} posee bases, objetos o "
            "esquemas; la rutina no transfiere propiedad ni degrada un rol "
            "privilegiado existente"
        )


def _harden_database(
    conn: psycopg.Connection[Any],
    database: str,
    *,
    allowed_roles: tuple[str, ...],
    denied_roles: tuple[str, ...],
) -> None:
    _validate_identifier(database, "base de datos")
    if not _database_exists(conn, database):
        raise GrantError(f"la base de datos {database!r} no existe")

    owner = _database_owner(conn, database)
    allowed = tuple(sorted({owner, *allowed_roles}))
    denied = tuple(sorted(set(denied_roles) - set(allowed)))
    dbase = sql.Identifier(database)

    conn.execute(
        sql.SQL(
            "REVOKE ALL PRIVILEGES ON DATABASE {} FROM PUBLIC"
        ).format(dbase)
    )
    for role in denied:
        _validate_identifier(role, "rol denegado")
        conn.execute(
            sql.SQL(
                "REVOKE ALL PRIVILEGES ON DATABASE {} FROM {}"
            ).format(dbase, sql.Identifier(role))
        )
    for role in allowed:
        _validate_identifier(role, "rol autorizado")
        role_ident = sql.Identifier(role)
        conn.execute(
            sql.SQL(
                "REVOKE ALL PRIVILEGES ON DATABASE {} FROM {}"
            ).format(dbase, role_ident)
        )
        conn.execute(
            sql.SQL(
                "GRANT CONNECT ON DATABASE {} TO {}"
            ).format(dbase, role_ident)
        )


def _apply_schema_grants(
    conn: psycopg.Connection[Any],
    *,
    runtime_role: str,
    owner_role: str,
) -> None:
    role = sql.Identifier(runtime_role)
    schema = sql.Identifier("public")

    conn.execute(
        sql.SQL("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
    )
    conn.execute(
        sql.SQL(
            "REVOKE ALL PRIVILEGES ON SCHEMA {} FROM {}"
        ).format(schema, role)
    )
    conn.execute(
        sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(schema, role)
    )

    conn.execute(
        sql.SQL(
            "REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA {} FROM {}"
        ).format(schema, role)
    )
    conn.execute(
        sql.SQL(
            "GRANT SELECT, INSERT, UPDATE, DELETE "
            "ON ALL TABLES IN SCHEMA {} TO {}"
        ).format(schema, role)
    )

    conn.execute(
        sql.SQL(
            "REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA {} FROM {}"
        ).format(schema, role)
    )
    conn.execute(
        sql.SQL(
            "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA {} TO {}"
        ).format(schema, role)
    )

    conn.execute(
        sql.SQL(
            "REVOKE ALL PRIVILEGES ON ALL FUNCTIONS IN SCHEMA {} FROM {}"
        ).format(schema, role)
    )
    conn.execute(
        sql.SQL(
            "GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA {} TO {}"
        ).format(schema, role)
    )

    for table in (*LEDGER_TABLES, _LEDGER_DESDE_0033):
        exists = _fetch_one(
            conn,
            "SELECT to_regclass(%s)",
            (f"public.{table}",),
        )[0]
        if exists is None:
            if table == _LEDGER_DESDE_0033:
                continue
            raise GrantError(
                f"falta la tabla del ledger {table!r} en la base objetivo"
            )
        table_ident = sql.Identifier("public", table)
        conn.execute(
            sql.SQL(
                "REVOKE ALL PRIVILEGES ON TABLE {} FROM {}"
            ).format(table_ident, role)
        )
        conn.execute(
            sql.SQL(
                "GRANT SELECT, INSERT ON TABLE {} TO {}"
            ).format(table_ident, role)
        )

    owner = sql.Identifier(owner_role)
    default_privileges = (
        sql.SQL("GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES"),
        sql.SQL("GRANT USAGE, SELECT ON SEQUENCES"),
        sql.SQL("GRANT EXECUTE ON FUNCTIONS"),
    )
    for privilege in default_privileges:
        conn.execute(
            sql.SQL(
                "ALTER DEFAULT PRIVILEGES FOR ROLE {} IN SCHEMA public "
                "{} TO {}"
            ).format(owner, privilege, role)
        )


def apply_tenant_runtime_grants(
    conn: psycopg.Connection[Any],
    runtime_role: str,
    owner_role: str,
    *,
    control_database: str | None = None,
    control_runtime_role: str | None = None,
) -> RuntimeGrantReport:
    """Crea o actualiza el rol runtime y aplica los privilegios aprobados.

    ``conn`` debe ser una conexión privilegiada de aprovisionamiento contra
    la base objetivo; el llamador controla la transacción. ``owner_role`` es
    el rol propietario/migrador del tenant. Si se indica ``control_database``
    también se endurece la ACL de la base de control para que los roles
    runtime de tenants no puedan conectarse a ella.
    """
    _validate_identifier(runtime_role, "rol runtime")
    _validate_identifier(owner_role, "rol propietario")
    if runtime_role == owner_role:
        raise GrantError("el rol runtime y el rol propietario deben diferir")
    if (control_database is None) != (control_runtime_role is None):
        raise GrantError(
            "control_database y control_runtime_role deben indicarse juntos"
        )
    if control_database is not None and control_runtime_role is not None:
        _validate_identifier(control_database, "base de control")
        _validate_identifier(control_runtime_role, "rol runtime de control")

    database = _current_database(conn)
    if control_database == database:
        raise GrantError(
            "la rutina de tenant no puede ejecutarse sobre la base de control"
        )
    if not _database_exists(conn, database):
        raise GrantError(f"la base de datos objetivo {database!r} no existe")
    if not _role_exists(conn, owner_role):
        raise GrantError(f"el rol propietario {owner_role!r} no existe")
    if (
        control_runtime_role is not None
        and not _role_exists(conn, control_runtime_role)
    ):
        raise GrantError(
            f"el rol runtime de control {control_runtime_role!r} no existe"
        )

    role_created = _create_or_update_runtime_role(conn, runtime_role)
    _assert_runtime_role_has_no_ownership(conn, runtime_role)

    peers = tuple(
        role for role in _runtime_roles(conn) if role != runtime_role
    )
    _harden_database(
        conn,
        database,
        allowed_roles=(owner_role, runtime_role),
        denied_roles=peers,
    )
    _apply_schema_grants(
        conn,
        runtime_role=runtime_role,
        owner_role=owner_role,
    )

    hardened = [database]
    if control_database is not None and control_runtime_role is not None:
        control_peers = tuple(
            role
            for role in _runtime_roles(conn)
            if role != control_runtime_role
        )
        _harden_database(
            conn,
            control_database,
            allowed_roles=(control_runtime_role,),
            denied_roles=control_peers,
        )
        hardened.append(control_database)

    return RuntimeGrantReport(
        database=database,
        runtime_role=runtime_role,
        owner_role=owner_role,
        role_created=role_created,
        hardened_databases=tuple(hardened),
    )
