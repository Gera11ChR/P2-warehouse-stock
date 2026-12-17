"""Cadena de control `alembic_control` — pruebas sobre un clúster PostgreSQL
temporal aislado (socket local, auth trust, datos en /tmp/opencode).

Cubre T4: upgrade/downgrade limpio de la cadena de control (ocho tablas del
plan §2.1), CHECKs (rol, estado, PA ⇔ sin organización), unicidad global de
`lower(login)` (AC-TENANT-005.2), membresía única por construcción
(AC-TENANT-008.1), rol de runtime limitado a INSERT/SELECT en
`security_audit` con triggers append-only (UPDATE/DELETE/TRUNCATE
rechazados), independencia de cadenas (AC-MIGR-004.1: la migración de
control no altera la revisión del tenant) y ausencia de tablas operativas
en control (AC-TENANT-002.* / AC-TENANT-001.1). T03 cubre la revocación y
los privilegios de la revisión 0002, y los checks de revisión.

El clúster temporal NO toca el clúster real (`p2`, `p2_test`): se inicia
con `initdb` en un directorio temporal, se apaga y se elimina al terminar
el módulo.
"""

import os
import subprocess
import sys
from pathlib import Path
from typing import Iterator

import psycopg
import psycopg.errors
import pytest

from app.provisioning.cli import _run_control_migrations
from app.provisioning.production_target import PRODUCTION_PROFILE
from app.revision import EXPECTED_TENANT_REVISION
from scripts.preflight_p2_cutover import check_revision
from tests.helpers.cluster_temporal import cluster_temporal, pg_tool

BACKEND_DIR = Path(__file__).resolve().parents[1]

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

_CTL_REVISION = "0002"
_TENANT_HEAD = EXPECTED_TENANT_REVISION


def _sql(url: str, query: str, params: tuple | None = None) -> list[tuple]:
    with psycopg.connect(url, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(query, params)
            if cur.description is not None:
                return cur.fetchall()
            return []


def _entorno(cluster: dict[str, str]) -> dict[str, str]:
    env = {key: value for key, value in os.environ.items()}
    for clave in (
        "P2_ADMIN_DATABASE_URL",
        "P2_TEST_DATABASE_URL",
        "P2_MFA_ENCRYPTION_KEY",
        "P2_MFA_ENCRYPTION_KEYS",
    ):
        env.pop(clave, None)
    env.update(
        {
            "P2_ENV": "development",
            "ALLOWED_ORIGINS": "http://localhost:5173,http://127.0.0.1:5173",
            "P2_CONTROL_DATABASE_URL": cluster["ctl_url"],
            "P2_DATABASE_URL": cluster["tenant_url"],
        }
    )
    return env


def _alembic_control(
    cluster: dict[str, str], *args: str, ok: bool = True
) -> subprocess.CompletedProcess[str]:
    r = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "alembic_control.ini", *args],
        cwd=BACKEND_DIR,
        env=_entorno(cluster),
        capture_output=True,
        text=True,
    )
    if ok:
        assert r.returncode == 0, r.stderr[-2000:]
    return r


def _alembic_tenant(
    cluster: dict[str, str], *args: str, ok: bool = True
) -> subprocess.CompletedProcess[str]:
    r = subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND_DIR,
        env=_entorno(cluster),
        capture_output=True,
        text=True,
    )
    if ok:
        assert r.returncode == 0, r.stderr[-2000:]
    return r


def _ctl_up(cluster: dict[str, str]) -> None:
    _alembic_control(cluster, "upgrade", "head")


def _tenant_up(cluster: dict[str, str]) -> None:
    _alembic_tenant(cluster, "upgrade", "head")


def _revision(url: str) -> str:
    filas = _sql(
        url, "SELECT version_num FROM alembic_version ORDER BY version_num"
    )
    assert len(filas) == 1
    return str(filas[0][0])


def _tablas_publicas(url: str) -> set[str]:
    return {
        str(fila[0])
        for fila in _sql(
            url,
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'public' AND table_type = 'BASE TABLE'",
        )
    }


def _org(cluster: dict[str, str], slug: str) -> str:
    filas = _sql(
        cluster["ctl_url"],
        "INSERT INTO organizations (slug, display_name, db_name, db_host, "
        "db_port, runtime_role, state) VALUES (%s, %s, %s, %s, %s, %s, "
        "'PROVISIONING') RETURNING id::text",
        (
            slug,
            f"Organización {slug}",
            f"dms_{slug}",
            "127.0.0.1",
            5432,
            f"dms_{slug}_rt",
        ),
    )
    return str(filas[0][0])


def _insertar_accounta(
    cluster: dict[str, str],
    login: str,
    role: str,
    org: str | None,
) -> None:
    _sql(
        cluster["ctl_url"],
        "INSERT INTO accounts (login, display_name, role, organization_id) "
        "VALUES (%s, %s, %s, %s)",
        (login, login, role, org),
    )


@pytest.fixture(scope="module")
def cluster() -> Iterator[dict[str, str]]:
    if pg_tool("initdb") is None or pg_tool("pg_ctl") is None:
        pytest.skip("binarios de PostgreSQL no disponibles")

    with cluster_temporal() as info:
        admin_url = info["admin_url"]
        sock = info["sock"]
        with psycopg.connect(admin_url, autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute("CREATE ROLE dms_control_rt LOGIN")
                cur.execute("CREATE DATABASE dms_ctl_test")
                cur.execute("CREATE DATABASE dms_t_tenant_test")

        yield {
            "admin_url": admin_url,
            "sock": sock,
            "ctl_url": f"postgresql://p2admin@/dms_ctl_test?host={sock}",
            "tenant_url": (
                f"postgresql://p2admin@/dms_t_tenant_test?host={sock}"
            ),
            "rt_url": f"postgresql://dms_control_rt@/dms_ctl_test?host={sock}",
        }


def test_REQ_MIGR_004_upgrade_downgrade_limpio(
    cluster: dict[str, str],
) -> None:
    _ctl_up(cluster)
    assert _revision(cluster["ctl_url"]) == _CTL_REVISION
    assert _tablas_publicas(cluster["ctl_url"]) == _TABLAS_CONTROL | {
        "alembic_version"
    }

    assert _sql(
        cluster["ctl_url"],
        "SELECT to_regclass('uq_accounts_login_lower') IS NOT NULL",
    ) == [(True,)]
    assert _sql(
        cluster["ctl_url"],
        "SELECT count(*) FROM pg_trigger "
        "WHERE tgname = 'tg_security_audit_inmutable'",
    ) == [(1,)]
    defs = _sql(
        cluster["ctl_url"],
        "SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint "
        "WHERE conname IN "
        "('ck_accounts_pa_org', 'ck_accounts_role', 'ck_organizations_state') "
        "ORDER BY conname",
    )
    assert [fila[0] for fila in defs] == [
        "ck_accounts_pa_org",
        "ck_accounts_role",
        "ck_organizations_state",
    ]
    pa, rol, estado = (fila[1] for fila in defs)
    assert "organization_id" in pa and "'PA'::text" in pa
    assert "'OA'::text" in rol and "'SZ'::text" in rol and "'TC'::text" in rol
    assert "'ACTIVE'::text" in estado and "'SUSPENDED'::text" in estado

    _alembic_control(cluster, "downgrade", "base")
    for tabla in _TABLAS_CONTROL:
        assert _sql(
            cluster["ctl_url"],
            f"SELECT to_regclass('{tabla}') IS NULL",
        ) == [(True,)]

    _ctl_up(cluster)
    assert _revision(cluster["ctl_url"]) == _CTL_REVISION
    assert _tablas_publicas(cluster["ctl_url"]) == _TABLAS_CONTROL | {
        "alembic_version"
    }


def test_MFA_008_1_OPS_002_upgrade_and_downgrade_sessions(
    cluster: dict[str, str], monkeypatch: pytest.MonkeyPatch,
) -> None:
    _sql(cluster["admin_url"], "CREATE DATABASE dms_ctl_mfa_test")
    _sql(cluster["admin_url"], "CREATE ROLE saas_ctl_upgrade_rt")
    url = f"postgresql://p2admin@/dms_ctl_mfa_test?host={cluster['sock']}"
    control = {**cluster, "ctl_url": url}
    role = "saas_ctl_upgrade_rt"
    _alembic_control(control, "upgrade", "0001")
    assert _revision(url) == "0001"
    column_query = (
        "SELECT data_type, is_nullable, column_default FROM information_schema.columns "
        "WHERE table_schema = 'public' AND table_name = 'sessions' "
        "AND column_name = 'mfa_pending'"
    )
    assert _sql(url, column_query) == []

    organization = _org(control, "mfa-revision")
    _sql(url, """
        INSERT INTO accounts (login, display_name, role, organization_id, active)
        VALUES ('pa', 'PA', 'PA', NULL, true), ('oa', 'OA', 'OA', %s, true),
               ('sz', 'SZ', 'SZ', %s, true), ('tc', 'TC', 'TC', %s, true)
    """, (organization, organization, organization))
    _sql(url, """
        INSERT INTO sessions (token_hash, account_id, csrf_hash, expires_at)
        SELECT login, id, 'test-csrf', now() + interval '1 hour' FROM accounts
    """)
    _sql(url, """
        INSERT INTO sessions (token_hash, account_id, csrf_hash, expires_at, revoked_at)
        SELECT 'pa-already-revoked', id, 'test-csrf', now() + interval '1 hour',
               now() - interval '1 day' FROM accounts WHERE role = 'PA'
    """)
    session_status = "SELECT token_hash, revoked_at FROM sessions"
    before = dict(_sql(url, session_status))
    assert before["pa-already-revoked"] is not None
    assert all(before[login] is None for login in ("pa", "oa", "sz", "tc"))

    with psycopg.connect(url) as conn:
        assert check_revision(conn, PRODUCTION_PROFILE.control_revision) == {
            "passed": False, "expected": "0002", "observed": "0001", "rows": 1,
        }
    # Simulate a migration subprocess that reports success but leaves 0001 in place.
    with monkeypatch.context() as patch:
        patch.setattr(subprocess, "run", lambda *a, **kw: subprocess.CompletedProcess(a, 0))
        with pytest.raises(RuntimeError, match="revisión de control '0001' distinta de '0002'"):
            _run_control_migrations(url, role, timeout_seconds=10)

    _alembic_control(control, "-x", f"control_runtime_role={role}", "upgrade", "head")
    assert _revision(url) == _CTL_REVISION
    with psycopg.connect(url) as conn:
        assert check_revision(conn, PRODUCTION_PROFILE.control_revision) == {
            "passed": True, "expected": "0002", "observed": "0002", "rows": 1,
        }
    assert _sql(url, column_query) == [("boolean", "NO", "false")]
    assert _sql(url, "SELECT DISTINCT mfa_pending FROM sessions") == [(False,)]
    assert _sql(url, """
        SELECT has_column_privilege(%s, 'sessions', 'mfa_pending', 'SELECT'),
               has_column_privilege(%s, 'sessions', 'mfa_pending', 'INSERT'),
               has_column_privilege(%s, 'sessions', 'mfa_pending', 'UPDATE')
    """, (role, role, role)) == [(True, True, False)]

    after = dict(_sql(url, session_status))
    assert after.keys() == before.keys()
    assert after["pa"] is not None and after["oa"] is not None
    for token in ("pa-already-revoked", "sz", "tc"):
        assert after[token] == before[token]

    _alembic_control(control, "downgrade", "0001")
    assert _revision(url) == "0001"
    assert _sql(url, column_query) == []
    assert dict(_sql(url, session_status)) == after


def test_REQ_TENANT_005_login_duplicado_rechazado_globalmente(
    cluster: dict[str, str],
) -> None:
    _ctl_up(cluster)
    org_a = _org(cluster, "dupa")
    org_b = _org(cluster, "dupb")
    _insertar_accounta(cluster, "duke@example.com", "OA", org_a)

    with pytest.raises(psycopg.errors.UniqueViolation):
        _insertar_accounta(cluster, "DUKE@example.com", "SZ", org_b)

    assert _sql(
        cluster["ctl_url"],
        "SELECT count(*) FROM accounts",
    ) == [(1,)]


def test_REQ_TENANT_008_una_organizacion_por_cuenta(
    cluster: dict[str, str],
) -> None:
    _ctl_up(cluster)

    assert _sql(
        cluster["ctl_url"],
        "SELECT count(*) FROM information_schema.tables "
        "WHERE table_schema = 'public' AND table_name ILIKE '%member%'",
    ) == [(0,)]
    assert _sql(
        cluster["ctl_url"],
        "SELECT count(*) FROM information_schema.columns "
        "WHERE table_name = 'accounts' AND column_name = 'organization_id'",
    ) == [(1,)]

    org = _org(cluster, "membresia")
    with pytest.raises(psycopg.errors.CheckViolation):
        _insertar_accounta(cluster, "pa-con-org", "PA", org)
    with pytest.raises(psycopg.errors.CheckViolation):
        _insertar_accounta(cluster, "oa-sin-org", "OA", None)

    _insertar_accounta(cluster, "pa-plataforma", "PA", None)
    _insertar_accounta(cluster, "oa-operativo", "OA", org)
    assert _sql(
        cluster["ctl_url"],
        "SELECT count(*) FROM accounts "
        "WHERE login IN ('pa-plataforma', 'oa-operativo')",
    ) == [(2,)]


def test_REQ_RBAC_009_runtime_role_solo_insert_select_en_security_audit(
    cluster: dict[str, str],
) -> None:
    _ctl_up(cluster)

    assert _sql(
        cluster["ctl_url"],
        "SELECT has_table_privilege('dms_control_rt', 'security_audit', "
        "'INSERT'), has_table_privilege('dms_control_rt', 'security_audit', "
        "'SELECT'), has_table_privilege('dms_control_rt', 'security_audit', "
        "'UPDATE'), has_table_privilege('dms_control_rt', 'security_audit', "
        "'DELETE'), has_table_privilege('dms_control_rt', 'security_audit', "
        "'TRUNCATE')",
    ) == [(True, True, False, False, False)]

    _sql(
        cluster["rt_url"],
        "INSERT INTO security_audit (actor, event, result) "
        "VALUES ('rt', 'login', 'ok')",
    )
    assert _sql(
        cluster["rt_url"],
        "SELECT count(*) FROM security_audit WHERE actor = 'rt'",
    ) == [(1,)]

    for mutacion in (
        "UPDATE security_audit SET result = 'x' WHERE actor = 'rt'",
        "DELETE FROM security_audit WHERE actor = 'rt'",
        "TRUNCATE security_audit",
    ):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            _sql(cluster["rt_url"], mutacion)

    for mutacion in (
        "UPDATE security_audit SET result = 'x' WHERE actor = 'rt'",
        "DELETE FROM security_audit WHERE actor = 'rt'",
        "TRUNCATE security_audit",
    ):
        with pytest.raises(psycopg.errors.RaiseException):
            _sql(cluster["ctl_url"], mutacion)


def test_REQ_RBAC_009_nombre_de_rol_runtime_validado(
    cluster: dict[str, str],
) -> None:
    _ctl_up(cluster)
    r = _alembic_control(
        cluster, "-x", "control_runtime_role=mal;rol", "upgrade", "head",
        ok=False,
    )
    assert r.returncode != 0
    assert "control_runtime_role inválido" in r.stderr


def test_REQ_MIGR_004_migracion_de_control_no_toca_al_tenant(
    cluster: dict[str, str],
) -> None:
    _tenant_up(cluster)
    assert _revision(cluster["tenant_url"]) == _TENANT_HEAD

    _alembic_control(cluster, "downgrade", "base")
    _ctl_up(cluster)

    assert _revision(cluster["tenant_url"]) == _TENANT_HEAD
    assert _sql(
        cluster["tenant_url"],
        "SELECT count(*) FROM alembic_version",
    ) == [(1,)]
    for tabla in _TABLAS_CONTROL:
        assert _sql(
            cluster["tenant_url"],
            f"SELECT to_regclass('{tabla}') IS NULL",
        ) == [(True,)]


def test_REQ_TENANT_002_sin_tablas_operativas_en_control(
    cluster: dict[str, str],
) -> None:
    _tenant_up(cluster)
    _ctl_up(cluster)

    tablas_tenant = _tablas_publicas(cluster["tenant_url"])
    tablas_control = _tablas_publicas(cluster["ctl_url"])

    operativas_tenant = tablas_tenant - {"alembic_version"}
    operativas_control = tablas_control - {"alembic_version"}
    assert not (operativas_control & operativas_tenant)
    assert tablas_control == _TABLAS_CONTROL | {"alembic_version"}
    assert "auditoria_eventos" in operativas_tenant
    assert "auditoria_eventos" not in operativas_control
