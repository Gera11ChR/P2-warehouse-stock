"""S02 T05 — aislamiento de tenants y privilegios del rol runtime (plan §2.8).

Cubre AC-NSEC-003.1 (parte de base de datos) sobre un clúster efímero
(`initdb`/`pg_ctl` en /tmp/opencode); `p2` y `p2_test` no participan.

Escenario de despliegue: dos tenants aprovisionados con la rutina real;
el tenant A se lleva a 0031 como su rol propietario, se le aplica la
rutina de privilegios existente ANTES de que existan los objetos de S02 y
el runner real (`run_migrations`, el de `python -m app.provisioning
migrate`) lo migra a 0032. La rutina de privilegios NO se vuelve a
ejecutar: los privilegios sobre los objetos de S02 deben venir solo de
los privilegios por defecto del rol propietario. La prueba no emite
GRANT, ALTER DEFAULT PRIVILEGES ni cambios de propiedad.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Iterator
from uuid import uuid4

import psycopg
import psycopg.errors
import pytest
from psycopg import sql as psql
from sqlalchemy.engine import make_url

from app.provisioning.cli import init_control
from app.provisioning.grants import LEDGER_TABLES, apply_tenant_runtime_grants
from app.provisioning.migrate import OUTCOME_SUCCESS, run_migrations
from app.provisioning.service import TenantProvisioningRequest, provision_tenant
from app.revision import EXPECTED_TENANT_REVISION
from tests.helpers.cluster_temporal import cluster_temporal, pg_tool

BACKEND_DIR = Path(__file__).resolve().parents[1]

pytestmark = pytest.mark.critical

_CONTROL_DATABASE = "dms_ctl_t05"
_CONTROL_RUNTIME_ROLE = "dms_control_rt"
_SLUG_A = "t05a"
_SLUG_B = "t05b"

_TABLAS_S02 = ("stock_episodios_criticos", "notificaciones_estado_usuario")
_SECUENCIA_S02 = "stock_episodios_criticos_id_seq"
_FUNCIONES_S02 = (
    "fn_estado_stock(numeric,integer)",
    "fn_s02_reconciliar_episodio(text,integer,integer)",
    "fn_s02_inventario_almacen()",
    "fn_s02_inventario_fibra()",
    "fn_s02_inventario_equipos()",
    "fn_s02_equipo_material_config()",
    "fn_s02_catalogo_materiales()",
)


def _native(url: str) -> str:
    return (
        make_url(url)
        .set(drivername="postgresql")
        .render_as_string(hide_password=False)
    )


def _url_base(admin_url: str, database: str, usuario: str | None = None) -> str:
    url = make_url(admin_url).set(drivername="postgresql", database=database)
    if usuario is not None:
        url = url.set(username=usuario, password=None)
    return url.render_as_string(hide_password=False)


def _sql(
    url: str, query: Any, params: tuple[Any, ...] = ()
) -> list[tuple[Any, ...]]:
    with psycopg.connect(url, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(query, params)
            if cur.description is not None:
                return cur.fetchall()
            return []


def _alembic_como_propietario(
    admin_url: str, database: str, owner_role: str, *args: str
) -> None:
    """Misma invocación que `apply_tenant_chain`, para bajar a 0031."""
    tenant_url = (
        make_url(admin_url)
        .set(drivername="postgresql+psycopg", database=database)
        .render_as_string(hide_password=False)
    )
    env = {key: value for key, value in os.environ.items()}
    env["P2_DATABASE_URL"] = tenant_url
    previo = env.get("PGOPTIONS", "").strip()
    env["PGOPTIONS"] = f"{previo} -c role={owner_role}".strip()
    resultado = subprocess.run(
        [sys.executable, "-m", "alembic", "-x", f"tenant_url={tenant_url}", *args],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
    )
    assert resultado.returncode == 0, resultado.stderr[-2000:]


@pytest.fixture(scope="module")
def entorno() -> Iterator[dict[str, Any]]:
    if pg_tool("initdb") is None or pg_tool("pg_ctl") is None:
        pytest.skip("binarios de PostgreSQL no disponibles")

    with cluster_temporal() as info:
        admin_url = info["admin_url"]
        control_url = (
            f"postgresql+psycopg://p2admin@/{_CONTROL_DATABASE}?host={info['sock']}"
        )
        init_control(
            admin_url=admin_url,
            control_url=control_url,
            control_runtime_role=_CONTROL_RUNTIME_ROLE,
            os_user="operador-t05",
        )
        tenants: dict[str, dict[str, str]] = {}
        for slug in (_SLUG_A, _SLUG_B):
            provision_tenant(
                TenantProvisioningRequest(
                    slug=slug,
                    display_name=f"Tenant {slug}",
                    first_oa_login=f"oa.{slug}",
                    first_oa_name=f"OA {slug}",
                    requested_by="qa-t05",
                ),
                admin_url=admin_url,
                control_url=control_url,
                control_runtime_role=_CONTROL_RUNTIME_ROLE,
                correlation_id=f"corr-t05-{slug}",
            )
            database = f"dms_{slug}"
            runtime = f"dms_{slug}_rt"
            tenants[slug] = {
                "database": database,
                "owner_role": f"dms_{slug}_own",
                "runtime_role": runtime,
                "admin": _url_base(admin_url, database),
                "runtime": _url_base(admin_url, database, runtime),
            }

        a = tenants[_SLUG_A]
        # Tenant A en 0031: sin objetos de S02.
        _alembic_como_propietario(
            admin_url, a["database"], a["owner_role"], "downgrade", "0031"
        )
        assert _sql(a["admin"], "SELECT version_num FROM alembic_version") == [("0031",)]
        assert _sql(
            a["admin"],
            "SELECT to_regclass('public.stock_episodios_criticos'), "
            "to_regclass('public.notificaciones_estado_usuario')",
        ) == [(None, None)]

        # Rutina de privilegios existente aplicada ANTES de que exista 0032.
        with psycopg.connect(a["admin"], autocommit=True) as conn:
            apply_tenant_runtime_grants(
                conn,
                a["runtime_role"],
                a["owner_role"],
                control_database=_CONTROL_DATABASE,
                control_runtime_role=_CONTROL_RUNTIME_ROLE,
            )

        # Runner real de `python -m app.provisioning migrate`; sin re-aplicar privilegios.
        resultado = run_migrations(
            admin_url=admin_url,
            control_url=control_url,
            tenant=_SLUG_A,
            control_runtime_role=_CONTROL_RUNTIME_ROLE,
        )
        [migracion_a] = [r for r in resultado.results if r.slug == _SLUG_A]
        assert (
            migracion_a.from_revision,
            migracion_a.to_revision,
            migracion_a.outcome,
        ) == ("0031", EXPECTED_TENANT_REVISION, OUTCOME_SUCCESS)

        yield {"admin_url": admin_url, "tenants": tenants}


def _acl_explicita(url: str, role: str) -> dict[str, set[str]]:
    """Privilegios concedidos de forma explícita al rol (no vía PUBLIC)."""
    filas = _sql(
        url,
        """
        SELECT c.relname, a.privilege_type
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace AND n.nspname = 'public'
        CROSS JOIN LATERAL aclexplode(c.relacl) a
        WHERE c.relname = ANY(%s) AND a.grantee = %s::regrole
        UNION ALL
        SELECT p.oid::regprocedure::text, a.privilege_type
        FROM pg_proc p
        CROSS JOIN LATERAL aclexplode(p.proacl) a
        WHERE p.oid = ANY(%s::regprocedure[]) AND a.grantee = %s::regrole
        """,
        (
            [*_TABLAS_S02, _SECUENCIA_S02],
            role,
            list(_FUNCIONES_S02),
            role,
        ),
    )
    acl: dict[str, set[str]] = {}
    for objeto, privilegio in filas:
        acl.setdefault(objeto, set()).add(privilegio)
    return acl


def test_s02_privilegios_por_defecto_cubren_objetos_nuevos(
    entorno: dict[str, Any],
) -> None:
    """Rollout check de plan §2.8 tras migrar con el runner real."""
    a = entorno["tenants"][_SLUG_A]
    rol = a["runtime_role"]

    esperado = {
        "stock_episodios_criticos": {"SELECT", "INSERT", "UPDATE", "DELETE"},
        "notificaciones_estado_usuario": {"SELECT", "INSERT", "UPDATE", "DELETE"},
        _SECUENCIA_S02: {"USAGE", "SELECT"},
        **{funcion: {"EXECUTE"} for funcion in _FUNCIONES_S02},
    }
    assert _acl_explicita(a["admin"], rol) == esperado

    # Vista efectiva con las funciones has_*_privilege.
    for tabla in _TABLAS_S02:
        for privilegio in ("SELECT", "INSERT", "UPDATE", "DELETE"):
            assert _sql(
                a["admin"], "SELECT has_table_privilege(%s, %s, %s)",
                (rol, tabla, privilegio),
            ) == [(True,)], (tabla, privilegio)
        for privilegio in ("TRUNCATE", "TRIGGER", "REFERENCES"):
            assert _sql(
                a["admin"], "SELECT has_table_privilege(%s, %s, %s)",
                (rol, tabla, privilegio),
            ) == [(False,)], (tabla, privilegio)
    for privilegio in ("USAGE", "SELECT"):
        assert _sql(
            a["admin"], "SELECT has_sequence_privilege(%s, %s, %s)",
            (rol, _SECUENCIA_S02, privilegio),
        ) == [(True,)], privilegio
    for funcion in _FUNCIONES_S02:
        assert _sql(
            a["admin"], "SELECT has_function_privilege(%s, %s, 'EXECUTE')",
            (rol, funcion),
        ) == [(True,)], funcion

    # Los objetos de S02 pertenecen al propietario, nunca al rol runtime.
    assert _sql(
        a["admin"],
        "SELECT DISTINCT pg_get_userbyid(relowner) FROM pg_class "
        "WHERE relname = ANY(%s)",
        ([*_TABLAS_S02, _SECUENCIA_S02],),
    ) == [(a["owner_role"],)]


def test_s02_rol_runtime_dispara_triggers_y_escribe_notificaciones(
    entorno: dict[str, Any],
) -> None:
    a = entorno["tenants"][_SLUG_A]
    b = entorno["tenants"][_SLUG_B]

    with psycopg.connect(a["runtime"], autocommit=True) as rt:
        assert rt.execute("SELECT current_user").fetchone() == (a["runtime_role"],)
        fila = rt.execute(
            "INSERT INTO catalogo_materiales (codigo, descripcion, u_m, stock_minimo) "
            "VALUES ('T05-RT', 'Material T05 runtime', 'PZ', 8) RETURNING id_lista"
        ).fetchone()
        assert fila is not None, "el material no se creó"
        material = fila[0]
        rt.execute("SELECT fn_cargar_stock_inicial_fibra(%s, 10)", (material,))
        assert rt.execute(
            "SELECT count(*) FROM stock_episodios_criticos WHERE material_id = %s",
            (material,),
        ).fetchone() == (0,)

        # Escritura de stock confirmada por el rol runtime: el trigger diferido
        # abre el episodio con los privilegios del propio rol.
        rt.execute("SELECT fn_ajustar_stock_fibra(%s, 6, 'Ajuste T05')", (material,))
        episodios = rt.execute(
            "SELECT id, origen, origen_id, cerrado_en, inicializado_en_activacion "
            "FROM stock_episodios_criticos WHERE material_id = %s",
            (material,),
        ).fetchall()
        assert [fila[1:] for fila in episodios] == [("FO", 0, None, False)]
        episodio = episodios[0][0]

        cuenta = uuid4()
        rt.execute(
            "INSERT INTO notificaciones_estado_usuario (account_id, tipo, ref_id) "
            "VALUES (%s, 'STOCK', %s)",
            (cuenta, episodio),
        )
        rt.execute(
            "UPDATE notificaciones_estado_usuario SET leida_en = now() "
            "WHERE account_id = %s AND tipo = 'STOCK' AND ref_id = %s",
            (cuenta, episodio),
        )
        rt.execute(
            "UPDATE notificaciones_estado_usuario SET eliminada_en = now() "
            "WHERE account_id = %s AND tipo = 'STOCK' AND ref_id = %s",
            (cuenta, episodio),
        )
        estado = rt.execute(
            "SELECT leida_en IS NOT NULL, eliminada_en IS NOT NULL "
            "FROM notificaciones_estado_usuario WHERE account_id = %s",
            (cuenta,),
        ).fetchall()
        assert estado == [(True, True)]

    # Tenant B: mismos identificadores solapables, ningún episodio de A.
    material_b = _sql(
        b["admin"],
        "INSERT INTO catalogo_materiales (codigo, descripcion, u_m, stock_minimo) "
        "VALUES ('T05-RT', 'Material T05 runtime', 'PZ', 8) RETURNING id_lista",
    )[0][0]
    assert _sql(
        b["admin"],
        "SELECT count(*) FROM stock_episodios_criticos WHERE material_id = %s OR id = %s",
        (material, episodio),
    ) == [(0,)]
    assert _sql(b["admin"], "SELECT count(*) FROM stock_episodios_criticos") == [(0,)]
    assert _sql(
        b["admin"],
        "SELECT count(*) FROM notificaciones_estado_usuario WHERE account_id = %s",
        (cuenta,),
    ) == [(0,)]
    with psycopg.connect(b["runtime"], autocommit=True) as rt_b:
        assert rt_b.execute(
            "SELECT count(*) FROM stock_episodios_criticos WHERE material_id = %s",
            (material_b,),
        ).fetchone() == (0,)

    # El rol runtime de A no puede abrir la base de B.
    with pytest.raises(psycopg.OperationalError) as error:
        with psycopg.connect(
            _url_base(entorno["admin_url"], b["database"], a["runtime_role"]),
            connect_timeout=3,
        ):
            pass
    assert "permission denied for database" in str(error.value)


@pytest.mark.parametrize("tabla", LEDGER_TABLES)
@pytest.mark.parametrize("operacion", ["UPDATE", "DELETE"])
def test_s02_rol_runtime_no_modifica_el_ledger(
    entorno: dict[str, Any], tabla: str, operacion: str
) -> None:
    a = entorno["tenants"][_SLUG_A]
    rol = a["runtime_role"]
    assert _sql(
        a["admin"], "SELECT has_table_privilege(%s, %s, %s)", (rol, tabla, operacion)
    ) == [(False,)]

    [(columna,)] = _sql(
        a["admin"],
        "SELECT attname FROM pg_attribute WHERE attrelid = %s::regclass AND attnum = 1",
        (f"public.{tabla}",),
    )
    if operacion == "UPDATE":
        sentencia = psql.SQL("UPDATE {} SET {} = {}").format(
            psql.Identifier("public", tabla),
            psql.Identifier(columna),
            psql.Identifier(columna),
        )
    else:
        sentencia = psql.SQL("DELETE FROM {}").format(psql.Identifier("public", tabla))
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        _sql(a["runtime"], sentencia)
