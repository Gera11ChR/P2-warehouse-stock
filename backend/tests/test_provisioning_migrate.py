"""T13 — runner de migraciones, manifiesto, dry-run y drills de backup.

Cubre REQ-MIGR-003 (revisiones independientes, manifiesto, dry-run y
contención de fallos), REQ-MIGR-004 (control primero y revisión inesperada
que bloquea solo a su tenant), REQ-MIGR-008 (dumps -Fc y restore drills
aislados de tenant y control, sin secretos en claro) y REQ-MIGR-009 (sin
pasos destructivos).

El clúster es efímero (`initdb`/`pg_ctl` en /tmp/opencode) y se destruye
al terminar el módulo; `p2` y `p2_test` no participan.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

import psycopg
import pyotp
import pytest
from cryptography.fernet import Fernet, MultiFernet
from sqlalchemy.engine import make_url

from app.auth.tokens import hash_opaque_token
from app.config import MFA_ENCRYPTION_KEYS
from app.provisioning.cli import CliIO, create_platform_admin, init_control
from app.provisioning.migrate import (
    OUTCOME_BLOCKED,
    OUTCOME_FAILED,
    OUTCOME_PLANNED,
    OUTCOME_SUCCESS,
    run_migrations,
)
from app.provisioning.service import (
    TenantProvisioningRequest,
    provision_tenant,
)
from app.revision import EXPECTED_TENANT_REVISION
from tests.helpers.cluster_temporal import cluster_temporal, pg_tool

BACKEND_DIR = Path(__file__).resolve().parents[1]

pytestmark = pytest.mark.critical

_CONTROL_DATABASE = "dms_ctl_t13"
_CONTROL_RUNTIME_ROLE = "dms_control_rt"
_SLUG_A = "t13a"
_SLUG_B = "t13b"
_PA_LOGIN = "pa.t13"
_PA_PASSWORD = "BackupPassword-T13!"
_PA_SECRET = "JBSWY3DPEHPK3PXP"


def _native(url: str) -> str:
    return (
        make_url(url)
        .set(drivername="postgresql")
        .render_as_string(hide_password=False)
    )


def _tenant_url(admin_url: str, database: str) -> str:
    return (
        make_url(admin_url)
        .set(database=database)
        .render_as_string(hide_password=False)
    )


def _sql(
    url: str,
    query: str,
    params: tuple[Any, ...] = (),
) -> list[tuple[Any, ...]]:
    with psycopg.connect(_native(url), autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(query, params)
            if cur.description is not None:
                return cur.fetchall()
            return []


def _revision(url: str) -> str:
    rows = _sql(url, "SELECT version_num FROM alembic_version")
    assert len(rows) == 1
    return str(rows[0][0])


def _alembic_tenant(
    admin_url: str,
    database: str,
    owner_role: str,
    *args: str,
) -> None:
    tenant_url = (
        make_url(admin_url)
        .set(
            drivername="postgresql+psycopg",
            database=database,
        )
        .render_as_string(hide_password=False)
    )
    env = {key: value for key, value in os.environ.items()}
    env["P2_DATABASE_URL"] = tenant_url
    previous = env.get("PGOPTIONS", "").strip()
    env["PGOPTIONS"] = f"{previous} -c role={owner_role}".strip()
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "alembic",
            "-x",
            f"tenant_url={tenant_url}",
            *args,
        ],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr[-2000:]


def _set_revision(url: str, revision: str) -> None:
    _sql(url, "UPDATE alembic_version SET version_num = %s", (revision,))


def _manifest(
    control_url: str, rollout: str
) -> list[tuple[Any, ...]]:
    return _sql(
        control_url,
        "SELECT database, from_revision, to_revision, dry_run, outcome, "
        "error FROM migration_manifest WHERE rollout = %s ORDER BY id",
        (rollout,),
    )


def _io(
    *,
    secrets: tuple[str, ...] = (),
    outputs: list[str] | None = None,
) -> CliIO:
    iterator = iter(secrets)

    def _secret(_prompt: str) -> str:
        return next(iterator)

    def _write(line: str) -> None:
        if outputs is not None:
            outputs.append(line)

    return CliIO(
        prompt=lambda _prompt: "",
        prompt_secret=_secret,
        write=_write,
    )


def _decrypt(secret_enc: str) -> str:
    fernet = MultiFernet([Fernet(key) for key in MFA_ENCRYPTION_KEYS])
    return fernet.decrypt(secret_enc.encode()).decode()


@pytest.fixture(scope="module")
def entorno() -> Iterator[dict[str, Any]]:
    if pg_tool("initdb") is None or pg_tool("pg_ctl") is None:
        pytest.skip("binarios de PostgreSQL no disponibles")

    with cluster_temporal() as info:
        admin_url = info["admin_url"]
        control_url = (
            f"postgresql+psycopg://p2admin@/{_CONTROL_DATABASE}"
            f"?host={info['sock']}"
        )
        init_control(
            admin_url=admin_url,
            control_url=control_url,
            control_runtime_role=_CONTROL_RUNTIME_ROLE,
            os_user="operador-t13",
        )

        now = datetime.now(timezone.utc)
        create_platform_admin(
            login=_PA_LOGIN,
            display_name="PA T13",
            control_url=control_url,
            io=_io(
                secrets=(
                    _PA_PASSWORD,
                    _PA_PASSWORD,
                    pyotp.TOTP(_PA_SECRET).at(now),
                )
            ),
            os_user="operador-t13",
            now=now,
            totp_secret_factory=lambda: _PA_SECRET,
        )

        tenants: dict[str, dict[str, Any]] = {}
        for slug, login in (
            (_SLUG_A, "oa.t13a"),
            (_SLUG_B, "oa.t13b"),
        ):
            result = provision_tenant(
                TenantProvisioningRequest(
                    slug=slug,
                    display_name=f"Tenant {slug}",
                    first_oa_login=login,
                    first_oa_name=f"OA {slug}",
                    requested_by="qa-t13",
                ),
                admin_url=admin_url,
                control_url=control_url,
                control_runtime_role=_CONTROL_RUNTIME_ROLE,
                correlation_id=f"corr-t13-{slug}",
            )
            tenants[slug] = {
                "result": result,
                "database": f"dms_{slug}",
                "owner_role": f"dms_{slug}_own",
                "url": _tenant_url(admin_url, f"dms_{slug}"),
            }

        yield {
            "admin_url": admin_url,
            "control_url": control_url,
            "sock": info["sock"],
            "tenants": tenants,
            "backup_dir": None,
        }


def _prepare_0030(entorno: dict[str, Any], slug: str) -> dict[str, Any]:
    tenant = entorno["tenants"][slug]
    if _revision(tenant["url"]) != "0030":
        _alembic_tenant(
            entorno["admin_url"],
            tenant["database"],
            tenant["owner_role"],
            "downgrade",
            "0030",
        )
    return tenant


def test_REQ_MIGR_003_dry_run_y_control_primero(
    entorno: dict[str, Any],
) -> None:
    """AC-MIGR-002.1/003.*: el dry-run no cambia esquema/datos y el
    manifiesto registra el plan; la ejecución real aplica control primero."""
    control_url = entorno["control_url"]
    a = _prepare_0030(entorno, _SLUG_A)
    b = entorno["tenants"][_SLUG_B]
    a["url"] = _tenant_url(entorno["admin_url"], a["database"])
    _sql(
        a["url"],
        "INSERT INTO secciones (nombre, tipo) VALUES "
        "('T13-A-MARKER', 'GENERAL')",
    )

    dry = run_migrations(
        admin_url=entorno["admin_url"],
        control_url=control_url,
        all_tenants=True,
        dry_run=True,
        rollout="t13-dry",
    )
    assert dry.dry_run is True
    assert [item.kind for item in dry.results] == [
        "control",
        "tenant",
        "tenant",
    ]
    por_base = {item.database: item for item in dry.results}
    assert por_base[_CONTROL_DATABASE].outcome == OUTCOME_PLANNED
    assert por_base[a["database"]].outcome == OUTCOME_PLANNED
    assert por_base[b["database"]].outcome == OUTCOME_PLANNED
    assert por_base[a["database"]].from_revision == "0030"
    assert por_base[a["database"]].to_revision == EXPECTED_TENANT_REVISION
    assert _revision(a["url"]) == "0030"
    assert _revision(b["url"]) == EXPECTED_TENANT_REVISION
    assert _sql(
        a["url"],
        "SELECT count(*) FROM secciones WHERE nombre = 'T13-A-MARKER'",
    ) == [(1,)]

    filas = _manifest(control_url, "t13-dry")
    assert len(filas) == 3
    assert all(row[3] is True for row in filas)
    assert all(row[4] == OUTCOME_PLANNED for row in filas)

    real = run_migrations(
        admin_url=entorno["admin_url"],
        control_url=control_url,
        all_tenants=True,
        rollout="t13-real",
    )
    assert real.has_failures is False
    assert [item.database for item in real.results] == [
        _CONTROL_DATABASE,
        a["database"],
        b["database"],
    ]
    assert _revision(a["url"]) == EXPECTED_TENANT_REVISION
    assert _revision(b["url"]) == EXPECTED_TENANT_REVISION
    assert _sql(
        a["url"],
        "SELECT count(*) FROM secciones WHERE nombre = 'T13-A-MARKER'",
    ) == [(1,)]

    filas = _manifest(control_url, "t13-real")
    assert [row[0] for row in filas] == [
        _CONTROL_DATABASE,
        a["database"],
        b["database"],
    ]
    assert all(row[4] == OUTCOME_SUCCESS for row in filas)
    assert filas[1][1:3] == ("0030", EXPECTED_TENANT_REVISION)
    assert filas[2][1:3] == (EXPECTED_TENANT_REVISION, EXPECTED_TENANT_REVISION)


def test_REQ_MIGR_003_1_a_ok_b_falla(
    entorno: dict[str, Any],
) -> None:
    """AC-MIGR-003.1: A se migra y se registra; B falla, conserva su
    revisión/datos y no invalida el registro de A."""
    control_url = entorno["control_url"]
    a = _prepare_0030(entorno, _SLUG_A)
    b = _prepare_0030(entorno, _SLUG_B)
    _sql(
        b["url"],
        "INSERT INTO secciones (nombre, tipo) VALUES "
        "('T13-B-ONLY', 'GENERAL')",
    )

    run = run_migrations(
        admin_url=entorno["admin_url"],
        control_url=control_url,
        all_tenants=True,
        rollout="t13-fail",
        owner_roles={_SLUG_B: "dms_owner_inexistente"},
    )
    por_base = {item.database: item for item in run.results}
    assert por_base[_CONTROL_DATABASE].outcome == OUTCOME_SUCCESS
    assert por_base[a["database"]].outcome == OUTCOME_SUCCESS
    assert por_base[b["database"]].outcome == OUTCOME_FAILED
    assert run.has_failures is True
    assert _revision(a["url"]) == EXPECTED_TENANT_REVISION
    assert _revision(b["url"]) == "0030"
    assert _sql(
        b["url"],
        "SELECT count(*) FROM secciones WHERE nombre = 'T13-B-ONLY'",
    ) == [(1,)]

    filas = _manifest(control_url, "t13-fail")
    assert [row[0] for row in filas] == [
        _CONTROL_DATABASE,
        a["database"],
        b["database"],
    ]
    assert filas[1][4] == OUTCOME_SUCCESS
    assert filas[1][1:3] == ("0030", EXPECTED_TENANT_REVISION)
    assert filas[2][4] == OUTCOME_FAILED
    assert filas[2][1:3] == ("0030", "0030")
    assert filas[2][5] is not None
    assert "postgresql://" not in filas[2][5]


def test_REQ_MIGR_004_2_revision_inesperada_bloquea_solo_su_tenant(
    entorno: dict[str, Any],
) -> None:
    """AC-MIGR-004.2: una revisión desconocida bloquea solo a ese tenant;
    el otro se migra y sus datos no se tocan."""
    control_url = entorno["control_url"]
    a = _prepare_0030(entorno, _SLUG_A)
    b = entorno["tenants"][_SLUG_B]
    _set_revision(b["url"], "9999_desconocida")
    _sql(
        b["url"],
        "INSERT INTO secciones (nombre, tipo) VALUES "
        "('T13-B-BLOCKED', 'GENERAL')",
    )

    run = run_migrations(
        admin_url=entorno["admin_url"],
        control_url=control_url,
        all_tenants=True,
        rollout="t13-blocked",
    )
    por_base = {item.database: item for item in run.results}
    assert por_base[_CONTROL_DATABASE].outcome == OUTCOME_SUCCESS
    assert por_base[a["database"]].outcome == OUTCOME_SUCCESS
    assert por_base[b["database"]].outcome == OUTCOME_BLOCKED
    assert _revision(a["url"]) == EXPECTED_TENANT_REVISION
    assert _revision(b["url"]) == "9999_desconocida"
    assert _sql(
        b["url"],
        "SELECT count(*) FROM secciones WHERE nombre = 'T13-B-BLOCKED'",
    ) == [(1,)]

    filas = _manifest(control_url, "t13-blocked")
    assert filas[1][4] == OUTCOME_SUCCESS
    assert filas[2][4] == OUTCOME_BLOCKED
    assert filas[2][1:3] == ("9999_desconocida", "9999_desconocida")
    assert "revisión inesperada" in str(filas[2][5])


def test_REQ_MIGR_003_scope_tenant_individual(
    entorno: dict[str, Any],
) -> None:
    """El alcance --tenant migra control + un solo tenant y no registra
    ni toca al otro."""
    control_url = entorno["control_url"]
    a = _prepare_0030(entorno, _SLUG_A)
    b = entorno["tenants"][_SLUG_B]
    if _revision(b["url"]) != EXPECTED_TENANT_REVISION:
        _set_revision(b["url"], "0030")
        _alembic_tenant(
            entorno["admin_url"],
            b["database"],
            b["owner_role"],
            "upgrade",
            EXPECTED_TENANT_REVISION,
        )

    run = run_migrations(
        admin_url=entorno["admin_url"],
        control_url=control_url,
        tenant=_SLUG_A,
        rollout="t13-one",
    )
    assert [item.database for item in run.results] == [
        _CONTROL_DATABASE,
        a["database"],
    ]
    assert _revision(a["url"]) == EXPECTED_TENANT_REVISION
    assert _sql(
        control_url,
        "SELECT count(*) FROM migration_manifest "
        "WHERE rollout = 't13-one' AND database = %s",
        (b["database"],),
    ) == [(0,)]


def _script_env(entorno: dict[str, Any]) -> dict[str, str]:
    env = {key: value for key, value in os.environ.items()}
    pg_bin = Path("/usr/lib/postgresql/18/bin")
    if not (pg_bin / "pg_dump").exists():
        found = shutil.which("pg_dump")
        assert found is not None
        pg_bin = Path(found).parent
    env.update(
        {
            "P2_ADMIN_DATABASE_URL": entorno["admin_url"],
            "P2_CONTROL_DATABASE_URL": _native(
                entorno["control_url"]
            ),
            "PATH": f"{pg_bin}:{env.get('PATH', '')}",
        }
    )
    return env


def test_REQ_MIGR_008_backup_y_restore_drills(
    entorno: dict[str, Any], tmp_path: Path
) -> None:
    """AC-MIGR-008.1/.2/.3: dump -Fc por base, restore aislado de tenant y
    control con datos iguales, sin secretos en claro y sin tocar otras
    bases."""
    control_url = entorno["control_url"]
    a = entorno["tenants"][_SLUG_A]
    b = entorno["tenants"][_SLUG_B]
    _sql(
        a["url"],
        "INSERT INTO secciones (nombre, tipo) VALUES "
        "('T13-BACKUP-A', 'GENERAL')",
    )
    _sql(
        b["url"],
        "INSERT INTO secciones (nombre, tipo) VALUES "
        "('T13-BACKUP-B', 'GENERAL')",
    )
    backup_dir = tmp_path / "backup"
    env = _script_env(entorno)

    backup = subprocess.run(
        [
            "bash",
            str(BACKEND_DIR / "scripts" / "backup.sh"),
            "--output",
            str(backup_dir),
        ],
        env=env,
        cwd=BACKEND_DIR,
        capture_output=True,
        text=True,
    )
    assert backup.returncode == 0, backup.stderr[-2000:]
    assert _PA_PASSWORD not in backup.stdout
    assert _PA_SECRET not in backup.stdout
    assert (backup_dir / f"{_CONTROL_DATABASE}.dump").is_file()
    assert (backup_dir / f"{a['database']}.dump").is_file()
    assert (backup_dir / f"{b['database']}.dump").is_file()
    assert (backup_dir / "SHA256SUMS").is_file()

    tenant_drill = subprocess.run(
        [
            "bash",
            str(BACKEND_DIR / "scripts" / "restore_drill.sh"),
            "--mode",
            "tenant",
            "--database",
            a["database"],
            "--dump",
            str(backup_dir / f"{a['database']}.dump"),
        ],
        env=env,
        cwd=BACKEND_DIR,
        capture_output=True,
        text=True,
    )
    assert tenant_drill.returncode == 0, tenant_drill.stderr[-2000:]
    assert "RESTORE DRILL PASS" in tenant_drill.stdout
    match = re.search(r"drill_db=(\S+)", tenant_drill.stdout)
    assert match is not None
    tenant_drill_url = _tenant_url(
        entorno["admin_url"], match.group(1)
    )
    assert _sql(
        tenant_drill_url,
        "SELECT count(*) FROM secciones WHERE nombre = 'T13-BACKUP-A'",
    ) == [(1,)]
    assert _sql(
        tenant_drill_url,
        "SELECT count(*) FROM information_schema.columns "
        "WHERE table_schema = 'public' AND column_name IN "
        "('password', 'password_hash', 'totp_secret', 'token')",
    ) == [(0,)]
    assert _sql(
        b["url"],
        "SELECT count(*) FROM secciones WHERE nombre = 'T13-BACKUP-B'",
    ) == [(1,)]

    control_drill = subprocess.run(
        [
            "bash",
            str(BACKEND_DIR / "scripts" / "restore_drill.sh"),
            "--mode",
            "control",
            "--dump",
            str(backup_dir / f"{_CONTROL_DATABASE}.dump"),
        ],
        env=env,
        cwd=BACKEND_DIR,
        capture_output=True,
        text=True,
    )
    assert control_drill.returncode == 0, control_drill.stderr[-2000:]
    assert "RESTORE DRILL PASS" in control_drill.stdout
    match = re.search(r"drill_db=(\S+)", control_drill.stdout)
    assert match is not None
    control_drill_url = _tenant_url(
        entorno["admin_url"], match.group(1)
    )
    assert _sql(
        control_drill_url, "SELECT count(*) FROM accounts"
    ) == _sql(control_url, "SELECT count(*) FROM accounts")
    assert _sql(
        control_drill_url, "SELECT count(*) FROM organizations"
    ) == _sql(control_url, "SELECT count(*) FROM organizations")

    restored_pa = _sql(
        control_drill_url,
        "SELECT password_hash, totp_secret_enc FROM accounts "
        "WHERE lower(login) = lower(%s)",
        (_PA_LOGIN,),
    )
    assert len(restored_pa) == 1
    password_hash, totp_secret_enc = restored_pa[0]
    assert password_hash != _PA_PASSWORD
    assert str(password_hash).startswith("$argon2")
    assert totp_secret_enc != _PA_SECRET
    assert _decrypt(str(totp_secret_enc)) == _PA_SECRET
    assert _sql(
        control_drill_url,
        "SELECT count(*) FROM security_audit "
        "WHERE details::text LIKE %s OR details::text LIKE %s",
        (f"%{_PA_PASSWORD}%", f"%{_PA_SECRET}%"),
    ) == [(0,)]

    assert _sql(
        b["url"],
        "SELECT count(*) FROM secciones WHERE nombre = 'T13-BACKUP-B'",
    ) == [(1,)]
    assert _sql(
        a["url"],
        "SELECT count(*) FROM secciones WHERE nombre = 'T13-BACKUP-A'",
    ) == [(1,)]
