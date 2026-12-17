"""T23 — suite de aceptación de migraciones de tenants y control.

Cubre REQ-MIGR-003 (revisiones independientes, manifiesto y contención de
fallos), REQ-MIGR-004 (cadena de control independiente y bloqueo por
revisión inesperada) y REQ-MIGR-010 (base de tenant igual a la cadena
canónica) sobre el entorno PostgreSQL aislado de T6.

El clúster es efímero (`initdb`/`pg_ctl` en /tmp/opencode) y se destruye
al terminar el módulo; `p2` y `p2_test` operativos no participan.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Iterator

import psycopg
import pyotp
import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url

from app.control.engine import crear_sessionmaker
from app.provisioning.cli import CliIO, activate_org_admin
from app.provisioning.migrate import (
    OUTCOME_BLOCKED,
    OUTCOME_FAILED,
    OUTCOME_SUCCESS,
    run_migrations,
)
from app.provisioning.service import (
    TenantProvisioningRequest,
    provision_tenant,
)
from app.revision import EXPECTED_TENANT_REVISION
from app.tenancy.errors import TenantUnavailable
from app.tenancy.resolver import TenantResolver
from tests.helpers.cluster_temporal import pg_tool
from tests.helpers.entorno_aislado import crear_entorno_aislado

pytestmark = pytest.mark.critical

BACKEND_DIR = Path(__file__).resolve().parents[1]

_SLUG_A = "t23ma"
_SLUG_B = "t23mb"
_SLUG_ISO = "t23iso"
_ISO_CONTROL_DATABASE = "dms_ctl_t23iso"
_CONTROL_RUNTIME_ROLE = "dms_control_rt"
_ACTOR = "qa-t23-migr"
_OPERATOR = "operador-t23-migr"

_PASSWORD_A = "MigrationPasswordA-T23!"
_PASSWORD_B = "MigrationPasswordB-T23!"
_SECRET_A = "KRSXG5CTMVRXEZLU"
_SECRET_B = "MFRGGZDFMZTWQ2LK"

_INDICE_0031 = "ix_equipos_integrantes_account_id"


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


def _set_revision(url: str, revision: str) -> None:
    _sql(url, "UPDATE alembic_version SET version_num = %s", (revision,))


def _alembic_tenant(
    admin_url: str,
    database: str,
    owner_role: str,
    *args: str,
) -> None:
    tenant_url = (
        make_url(admin_url)
        .set(drivername="postgresql+psycopg", database=database)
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


def _alembic_control(control_url: str, *args: str) -> None:
    env = {key: value for key, value in os.environ.items()}
    env["P2_CONTROL_DATABASE_URL"] = _native(control_url)
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "alembic",
            "-c",
            "alembic_control.ini",
            *args,
        ],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr[-2000:]


def _manifest(
    control_url: str, rollout: str
) -> list[tuple[Any, ...]]:
    return _sql(
        control_url,
        "SELECT database, from_revision, to_revision, dry_run, outcome, "
        "error FROM migration_manifest WHERE rollout = %s ORDER BY id",
        (rollout,),
    )


def _request(slug: str) -> TenantProvisioningRequest:
    return TenantProvisioningRequest(
        slug=slug,
        display_name=f"Tenant {slug}",
        first_oa_login=f"oa.{slug}",
        first_oa_name=f"OA {slug}",
        requested_by=_ACTOR,
    )


def _activate(control_url: str, slug: str, password: str, secret: str) -> None:
    now = datetime.now(timezone.utc)
    valores = iter(
        (password, password, pyotp.TOTP(secret).at(now))
    )

    def _secret(_prompt: str) -> str:
        return next(valores)

    activate_org_admin(
        tenant=slug,
        control_url=control_url,
        io=CliIO(
            prompt=lambda _prompt: "",
            prompt_secret=_secret,
            write=lambda _line: None,
        ),
        os_user=_OPERATOR,
        now=now,
        totp_secret_factory=lambda: secret,
    )


def _snapshot(url: str) -> dict[str, list[str]]:
    return {
        "tablas": sorted(
            str(row[0])
            for row in _sql(
                url,
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = 'public' AND table_type = 'BASE TABLE' "
                "AND table_name <> 'alembic_version' ORDER BY table_name",
            )
        ),
        "columnas": sorted(
            str(row[0])
            for row in _sql(
                url,
                "SELECT table_name || '.' || column_name || '|' || data_type "
                "|| '|' || is_nullable || '|' || "
                "coalesce(column_default, '') "
                "FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name <> "
                "'alembic_version' ORDER BY table_name, ordinal_position",
            )
        ),
        "constraints": sorted(
            str(row[0])
            for row in _sql(
                url,
                "SELECT conrelid::regclass::text || ':' || conname || ':' || "
                "pg_get_constraintdef(oid) FROM pg_constraint "
                "WHERE connamespace = 'public'::regnamespace AND "
                "conrelid <> 'alembic_version'::regclass "
                "ORDER BY conname",
            )
        ),
        "indices": sorted(
            str(row[0])
            for row in _sql(
                url,
                "SELECT indexname || '|' || indexdef FROM pg_indexes "
                "WHERE schemaname = 'public' AND tablename <> "
                "'alembic_version' ORDER BY indexname",
            )
        ),
        "triggers": sorted(
            str(row[0])
            for row in _sql(
                url,
                "SELECT tgname || '|' || tgenabled::text FROM pg_trigger "
                "WHERE NOT tgisinternal ORDER BY tgname",
            )
        ),
        "funciones": sorted(
            str(row[0])
            for row in _sql(
                url,
                "SELECT proname || '(' || "
                "pg_get_function_identity_arguments(oid) || ')' "
                "FROM pg_proc WHERE pronamespace = 'public'::regnamespace "
                "ORDER BY 1",
            )
        ),
        "vistas": sorted(
            str(row[0])
            for row in _sql(
                url,
                "SELECT table_name FROM information_schema.views "
                "WHERE table_schema = 'public' ORDER BY table_name",
            )
        ),
    }


def _ensure_0030(admin_url: str, tenant: dict[str, Any]) -> dict[str, Any]:
    if _revision(tenant["url"]) != "0030":
        _alembic_tenant(
            admin_url,
            tenant["database"],
            tenant["owner_role"],
            "downgrade",
            "0030",
        )
    return tenant


def _ensure_head(admin_url: str, tenant: dict[str, Any]) -> None:
    revision = _revision(tenant["url"])
    if revision == EXPECTED_TENANT_REVISION:
        return
    if revision == "0030":
        _alembic_tenant(
            admin_url,
            tenant["database"],
            tenant["owner_role"],
            "upgrade",
            EXPECTED_TENANT_REVISION,
        )
        return
    _set_revision(tenant["url"], EXPECTED_TENANT_REVISION)


@pytest.fixture(scope="module")
def entorno() -> Iterator[dict[str, Any]]:
    if pg_tool("initdb") is None or pg_tool("pg_ctl") is None:
        pytest.skip("binarios de PostgreSQL no disponibles")

    with crear_entorno_aislado() as info:
        admin_url = info["admin_url"]
        control_url = info["control_url"]
        _sql(
            admin_url,
            "CREATE ROLE dms_control_rt LOGIN NOSUPERUSER NOCREATEDB "
            "NOCREATEROLE NOREPLICATION NOBYPASSRLS",
        )

        tenants: dict[str, dict[str, Any]] = {}
        for slug in (_SLUG_A, _SLUG_B):
            result = provision_tenant(
                _request(slug),
                admin_url=admin_url,
                control_url=control_url,
                control_runtime_role=_CONTROL_RUNTIME_ROLE,
                correlation_id=f"corr-t23-migr-{slug}",
            )
            tenants[slug] = {
                "result": result,
                "database": result.database,
                "owner_role": result.owner_role,
                "url": _tenant_url(admin_url, result.database),
                "org_id": result.organization_id,
            }

        _activate(control_url, _SLUG_A, _PASSWORD_A, _SECRET_A)
        _activate(control_url, _SLUG_B, _PASSWORD_B, _SECRET_B)

        yield {
            **info,
            "tenants": tenants,
        }


def test_REQ_MIGR_003_1_a_exito_b_falla_y_reintento(
    entorno: dict[str, Any],
) -> None:
    """AC-MIGR-003.1: A se migra y se registra como éxito; B falla y se
    registra por separado en su revisión previa, sin invalidar ni
    corromper el resultado de A; el reintento de B converge."""
    admin_url = entorno["admin_url"]
    control_url = entorno["control_url"]
    a = _ensure_0030(admin_url, entorno["tenants"][_SLUG_A])
    b = _ensure_0030(admin_url, entorno["tenants"][_SLUG_B])
    _sql(
        a["url"],
        "INSERT INTO secciones (nombre, tipo) "
        "VALUES ('T23-A-FAIL', 'GENERAL')",
    )
    _sql(
        b["url"],
        "INSERT INTO secciones (nombre, tipo) "
        "VALUES ('T23-B-FAIL', 'GENERAL')",
    )

    try:
        run = run_migrations(
            admin_url=admin_url,
            control_url=control_url,
            all_tenants=True,
            rollout="t23-fail",
            owner_roles={_SLUG_B: "dms_inexistente_own"},
        )
        por_base = {item.database: item for item in run.results}
        assert por_base["dms_ctl_test"].outcome == OUTCOME_SUCCESS
        assert por_base[a["database"]].outcome == OUTCOME_SUCCESS
        assert por_base[b["database"]].outcome == OUTCOME_FAILED
        assert run.has_failures is True

        assert _revision(a["url"]) == EXPECTED_TENANT_REVISION
        assert _revision(b["url"]) == "0030"
        assert _sql(
            a["url"],
            "SELECT count(*) FROM secciones WHERE nombre = 'T23-A-FAIL'",
        ) == [(1,)]
        assert _sql(
            b["url"],
            "SELECT count(*) FROM secciones WHERE nombre = 'T23-B-FAIL'",
        ) == [(1,)]

        filas = _manifest(control_url, "t23-fail")
        assert [row[0] for row in filas] == [
            "dms_ctl_test",
            a["database"],
            b["database"],
        ]
        assert filas[1][4] == OUTCOME_SUCCESS
        assert filas[1][1:3] == ("0030", EXPECTED_TENANT_REVISION)
        assert filas[2][4] == OUTCOME_FAILED
        assert filas[2][1:3] == ("0030", "0030")
        assert filas[2][5] is not None
        assert "postgresql://" not in str(filas[2][5])
        antes = filas

        retry = run_migrations(
            admin_url=admin_url,
            control_url=control_url,
            tenant=_SLUG_B,
            rollout="t23-retry-b",
        )
        assert retry.has_failures is False
        assert _revision(b["url"]) == EXPECTED_TENANT_REVISION
        assert _sql(
            b["url"],
            "SELECT count(*) FROM secciones WHERE nombre = 'T23-B-FAIL'",
        ) == [(1,)]
        reintento = _manifest(control_url, "t23-retry-b")
        assert [row[0] for row in reintento] == [
            "dms_ctl_test",
            b["database"],
        ]
        assert reintento[1][4] == OUTCOME_SUCCESS
        assert reintento[1][1:3] == ("0030", EXPECTED_TENANT_REVISION)

        assert _manifest(control_url, "t23-fail") == antes
    finally:
        _ensure_head(admin_url, a)
        _ensure_head(admin_url, b)


async def test_REQ_MIGR_004_2_revision_inesperada_bloquea_solo_su_tenant(
    entorno: dict[str, Any],
    tmp_path: Path,
) -> None:
    """AC-MIGR-004.2: una revisión desconocida deja a B bloqueado en el
    manifiesto y fail-closed en runtime, mientras A se migra y sigue
    siendo servido; los datos de B no cambian."""
    admin_url = entorno["admin_url"]
    control_url = entorno["control_url"]
    a = _ensure_0030(admin_url, entorno["tenants"][_SLUG_A])
    b = entorno["tenants"][_SLUG_B]
    _ensure_head(admin_url, b)
    _set_revision(b["url"], "9999_desconocida")
    _sql(
        a["url"],
        "INSERT INTO secciones (nombre, tipo) "
        "VALUES ('T23-A-BLOCK', 'GENERAL')",
    )
    _sql(
        b["url"],
        "INSERT INTO secciones (nombre, tipo) "
        "VALUES ('T23-B-BLOCK', 'GENERAL')",
    )

    try:
        run = run_migrations(
            admin_url=admin_url,
            control_url=control_url,
            all_tenants=True,
            rollout="t23-blocked",
        )
        por_base = {item.database: item for item in run.results}
        assert por_base["dms_ctl_test"].outcome == OUTCOME_SUCCESS
        assert por_base[a["database"]].outcome == OUTCOME_SUCCESS
        assert por_base[b["database"]].outcome == OUTCOME_BLOCKED
        assert _revision(a["url"]) == EXPECTED_TENANT_REVISION
        assert _revision(b["url"]) == "9999_desconocida"
        assert _sql(
            a["url"],
            "SELECT count(*) FROM secciones WHERE nombre = 'T23-A-BLOCK'",
        ) == [(1,)]
        assert _sql(
            b["url"],
            "SELECT count(*) FROM secciones WHERE nombre = 'T23-B-BLOCK'",
        ) == [(1,)]

        filas = _manifest(control_url, "t23-blocked")
        assert filas[1][4] == OUTCOME_SUCCESS
        assert filas[2][4] == OUTCOME_BLOCKED
        assert filas[2][1:3] == (
            "9999_desconocida",
            "9999_desconocida",
        )
        assert "revisión inesperada" in str(filas[2][5])

        secretos = tmp_path / "tenant_secrets.json"
        secretos.write_text(
            json.dumps(
                {
                    _SLUG_A: "trust-auth-secret-a",
                    _SLUG_B: "trust-auth-secret-b",
                }
            ),
            encoding="utf-8",
        )
        secretos.chmod(0o600)
        resolver = TenantResolver(
            control_session_factory=crear_sessionmaker(control_url),
            secrets_file=secretos,
        )
        try:
            with pytest.raises(TenantUnavailable) as denied:
                async for _session in resolver.tenant_session(
                    SimpleNamespace(organization_id=b["org_id"])
                ):
                    pass
            assert denied.value.code == "TENANT_SCHEMA_MISMATCH"

            async for session in resolver.tenant_session(
                SimpleNamespace(organization_id=a["org_id"])
            ):
                assert (
                    await session.execute(text("SELECT current_database()"))
                ).scalar_one() == a["database"]
                assert (
                    await session.execute(
                        text("SELECT version_num FROM alembic_version")
                    )
                ).scalar_one() == EXPECTED_TENANT_REVISION
        finally:
            await resolver.dispose()
    finally:
        _set_revision(b["url"], EXPECTED_TENANT_REVISION)
        _ensure_head(admin_url, a)
        _ensure_head(admin_url, b)


def test_REQ_MIGR_004_1_cadena_de_control_no_altera_tenants(
    entorno: dict[str, Any],
) -> None:
    """AC-MIGR-004.1: aplicar la cadena de control (downgrade/upgrade)
    deja intactas la revisión y los datos del tenant registrado."""
    admin_url = entorno["admin_url"]
    control_url = entorno["control_url"]
    iso_control_url = (
        make_url(admin_url)
        .set(database=_ISO_CONTROL_DATABASE)
        .render_as_string(hide_password=False)
    )
    _sql(
        admin_url,
        f'CREATE DATABASE "{_ISO_CONTROL_DATABASE}" '
        'TEMPLATE "dms_ctl_tpl"',
    )
    iso = provision_tenant(
        _request(_SLUG_ISO),
        admin_url=admin_url,
        control_url=iso_control_url,
        control_runtime_role=_CONTROL_RUNTIME_ROLE,
        correlation_id="corr-t23-iso",
    )
    tenant = {
        "database": iso.database,
        "owner_role": iso.owner_role,
        "url": _tenant_url(admin_url, iso.database),
    }
    _sql(
        tenant["url"],
        "INSERT INTO secciones (nombre, tipo) "
        "VALUES ('T23-CTRL-ISO', 'GENERAL')",
    )
    revision_antes = _revision(tenant["url"])
    revisiones_otros = {
        slug: _revision(item["url"])
        for slug, item in entorno["tenants"].items()
    }

    _alembic_control(iso_control_url, "downgrade", "base")
    assert _sql(
        iso_control_url,
        "SELECT count(*) FROM alembic_version",
    ) == [(0,)]
    for tabla in (
        "accounts",
        "account_permissions",
        "sessions",
        "security_audit",
        "organizations",
        "legacy_actor_map",
        "provisioning_requests",
        "migration_manifest",
    ):
        assert _sql(
            iso_control_url,
            f"SELECT to_regclass('{tabla}') IS NULL",
        ) == [(True,)]

    _alembic_control(iso_control_url, "upgrade", "head")
    assert _revision(iso_control_url) == "0002"
    tablas = {
        str(row[0])
        for row in _sql(
            iso_control_url,
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'public' AND table_type = 'BASE TABLE'",
        )
    }
    assert {
        "accounts",
        "account_permissions",
        "sessions",
        "security_audit",
        "organizations",
        "legacy_actor_map",
        "provisioning_requests",
        "migration_manifest",
    } <= tablas

    assert _revision(tenant["url"]) == revision_antes == EXPECTED_TENANT_REVISION
    assert _sql(
        tenant["url"],
        "SELECT count(*) FROM secciones WHERE nombre = 'T23-CTRL-ISO'",
    ) == [(1,)]
    assert revisiones_otros == {
        slug: EXPECTED_TENANT_REVISION for slug in entorno["tenants"]
    }
    assert control_url != iso_control_url


def test_REQ_MIGR_010_1_tenant_nuevo_equivale_a_cadena_canonica(
    entorno: dict[str, Any],
) -> None:
    """AC-MIGR-010.1: el esquema del tenant recién aprovisionado es igual
    a la cabeza de la cadena canónica. Entre 0030 y 0031 se añaden solo
    los objetos aprobados de la revisión 0031."""
    admin_url = entorno["admin_url"]
    b = entorno["tenants"][_SLUG_B]
    _ensure_head(admin_url, b)

    _sql(
        admin_url,
        'CREATE DATABASE "dms_t23refhead" TEMPLATE "dms_t_tpl"',
    )
    _sql(
        admin_url,
        'CREATE DATABASE "dms_t23ref31" TEMPLATE "dms_t_tpl"',
    )
    _sql(
        admin_url,
        'CREATE DATABASE "dms_t23ref30" TEMPLATE "dms_t_tpl"',
    )
    _alembic_tenant(
        admin_url,
        "dms_t23ref31",
        "p2admin",
        "downgrade",
        "0031",
    )
    _alembic_tenant(
        admin_url,
        "dms_t23ref30",
        "p2admin",
        "downgrade",
        "0030",
    )

    refhead_url = _tenant_url(admin_url, "dms_t23refhead")
    ref31 = _snapshot(_tenant_url(admin_url, "dms_t23ref31"))
    ref30 = _snapshot(_tenant_url(admin_url, "dms_t23ref30"))

    assert _revision(b["url"]) == EXPECTED_TENANT_REVISION
    assert _revision(refhead_url) == EXPECTED_TENANT_REVISION
    assert _revision(_tenant_url(admin_url, "dms_t23ref31")) == "0031"
    assert _revision(_tenant_url(admin_url, "dms_t23ref30")) == "0030"
    assert _snapshot(b["url"]) == _snapshot(refhead_url)

    columnas_agregadas = set(ref31["columnas"]) - set(ref30["columnas"])
    columnas_retiradas = set(ref30["columnas"]) - set(ref31["columnas"])
    assert columnas_agregadas == {
        "equipos_integrantes.account_id|uuid|YES|"
    }
    assert columnas_retiradas == set()

    indices_agregados = set(ref31["indices"]) - set(ref30["indices"])
    indices_retirados = set(ref30["indices"]) - set(ref31["indices"])
    assert indices_retirados == set()
    assert len(indices_agregados) == 1
    indice = next(iter(indices_agregados))
    assert indice.startswith(f"{_INDICE_0031}|")
    assert "equipos_integrantes" in indice
    assert "account_id" in indice

    for clave in (
        "tablas",
        "constraints",
        "triggers",
        "funciones",
        "vistas",
    ):
        assert ref31[clave] == ref30[clave], clave
