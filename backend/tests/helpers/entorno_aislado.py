"""Entorno PostgreSQL aislado de T6 (REQ-ISO-001).

Procedimiento administrativo controlado (B-010): se levanta un clúster
PostgreSQL temporal con `initdb` (superusuario efímero del propio clúster,
auth trust sobre un socket privado en /tmp/opencode), se migran UNA sola vez
las plantillas (`dms_ctl_tpl` con la cadena de control y `dms_t_tpl` con la
cadena operativa de tenants) y se clonan en `dms_ctl_test`,
`dms_t_a_test` y `dms_t_b_test` con `CREATE DATABASE ... TEMPLATE`.
El clúster se apaga y elimina al salir; NO se usa el clúster real (`p2`,
`p2_test`) ni se concede CREATEDB/CREATEROLE permanente a ningún rol de
runtime de la aplicación.
"""

import os
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

import psycopg

from app.revision import EXPECTED_TENANT_REVISION
from tests.helpers.cluster_temporal import cluster_temporal

BACKEND_DIR = Path(__file__).resolve().parents[2]

CONTROL_REVISION = "0002"
TENANT_REVISION = EXPECTED_TENANT_REVISION
TEMPLATES = ("dms_ctl_tpl", "dms_t_tpl")
DATABASES = ("dms_ctl_test", "dms_t_a_test", "dms_t_b_test")

_CLAVES_ENTORNO_A_LIMPIAR = (
    "P2_ADMIN_DATABASE_URL",
    "P2_TEST_DATABASE_URL",
    "P2_MFA_ENCRYPTION_KEY",
    "P2_MFA_ENCRYPTION_KEYS",
)


def _url_sa(sock: str, database: str) -> str:
    return (
        f"postgresql+psycopg://p2admin@/{database}?host={sock}"
    )


def _url_nativa(sock: str, database: str) -> str:
    return f"postgresql://p2admin@/{database}?host={sock}"


def _entorno(database_url: str, control_url: str) -> dict[str, str]:
    env = {clave: valor for clave, valor in os.environ.items()}
    for clave in _CLAVES_ENTORNO_A_LIMPIAR:
        env.pop(clave, None)
    env.update(
        {
            "P2_ENV": "development",
            "ALLOWED_ORIGINS": "http://localhost:5173,http://127.0.0.1:5173",
            "P2_DATABASE_URL": database_url,
            "P2_CONTROL_DATABASE_URL": control_url,
        }
    )
    return env


def _alembic(args: list[str], env: dict[str, str]) -> None:
    resultado = subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
    )
    if resultado.returncode != 0:
        raise RuntimeError(
            f"alembic {' '.join(args)} falló:\n{resultado.stderr[-2000:]}"
        )


def _ejecutar(admin_url: str, query: str) -> None:
    with psycopg.connect(admin_url, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(query)


def _revision(sock: str, database: str) -> str:
    with psycopg.connect(
        _url_nativa(sock, database), autocommit=True
    ) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT version_num FROM alembic_version")
            fila = cur.fetchone()
            assert fila is not None
            return str(fila[0])


def _sembrar_identificadores_solapados(
    sock: str,
) -> dict[str, dict[str, int]]:
    """Siembra los MISMOS identificadores operativos en A y B para probar
    que cada base los resuelve de forma independiente."""
    semillas: dict[str, dict[str, int]] = {}
    for database in ("dms_t_a_test", "dms_t_b_test"):
        with psycopg.connect(
            _url_nativa(sock, database), autocommit=True
        ) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO secciones (nombre, tipo) "
                    "VALUES ('Inventario Compartido T6', 'GENERAL') "
                    "RETURNING almacen_id"
                )
                fila_almacen = cur.fetchone()
                assert fila_almacen is not None
                almacen = int(fila_almacen[0])
                cur.execute(
                    "INSERT INTO equipos (nombre) "
                    "VALUES ('Unidad Compartida T6') RETURNING equipo_id"
                )
                fila_equipo = cur.fetchone()
                assert fila_equipo is not None
                equipo = int(fila_equipo[0])
                cur.execute(
                    "INSERT INTO catalogo_materiales "
                    "(codigo, descripcion, u_m) VALUES "
                    "('T6-COMPARTIDO', 'Material Compartido T6', 'PZ') "
                    "RETURNING id_lista"
                )
                fila_material = cur.fetchone()
                assert fila_material is not None
                material = int(fila_material[0])
        semillas[database] = {
            "almacen_id": almacen,
            "equipo_id": equipo,
            "id_lista": material,
        }
    return semillas


@contextmanager
def crear_entorno_aislado() -> Iterator[dict[str, Any]]:
    with cluster_temporal() as info:
        sock = info["sock"]
        admin_url = info["admin_url"]

        _ejecutar(admin_url, "CREATE DATABASE dms_ctl_tpl TEMPLATE template0")
        _ejecutar(admin_url, "CREATE DATABASE dms_t_tpl TEMPLATE template0")

        ctl_tpl = _url_sa(sock, "dms_ctl_tpl")
        ten_tpl = _url_sa(sock, "dms_t_tpl")
        _alembic(
            ["-c", "alembic_control.ini", "upgrade", "head"],
            _entorno(ctl_tpl, ctl_tpl),
        )
        _alembic(["upgrade", "head"], _entorno(ten_tpl, ctl_tpl))

        if _revision(sock, "dms_ctl_tpl") != CONTROL_REVISION:
            raise RuntimeError(f"la plantilla de control no está en {CONTROL_REVISION}")
        if _revision(sock, "dms_t_tpl") != TENANT_REVISION:
            raise RuntimeError(
                f"la plantilla de tenants no está en {EXPECTED_TENANT_REVISION}"
            )

        _ejecutar(
            admin_url, "ALTER DATABASE dms_ctl_tpl IS_TEMPLATE true"
        )
        _ejecutar(admin_url, "ALTER DATABASE dms_t_tpl IS_TEMPLATE true")

        for database, plantilla in (
            ("dms_ctl_test", "dms_ctl_tpl"),
            ("dms_t_a_test", "dms_t_tpl"),
            ("dms_t_b_test", "dms_t_tpl"),
        ):
            _ejecutar(
                admin_url,
                f'CREATE DATABASE "{database}" TEMPLATE "{plantilla}"',
            )

        semillas = _sembrar_identificadores_solapados(sock)

        yield {
            "admin_url": admin_url,
            "sock": sock,
            "templates": TEMPLATES,
            "databases": DATABASES,
            "control_url": _url_sa(sock, "dms_ctl_test"),
            "tenant_a_url": _url_sa(sock, "dms_t_a_test"),
            "tenant_b_url": _url_sa(sock, "dms_t_b_test"),
            "control_native_url": _url_nativa(sock, "dms_ctl_test"),
            "tenant_a_native_url": _url_nativa(sock, "dms_t_a_test"),
            "tenant_b_native_url": _url_nativa(sock, "dms_t_b_test"),
            "seed": semillas,
        }
