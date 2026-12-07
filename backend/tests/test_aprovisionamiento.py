"""T23 — suite de aceptación del aprovisionamiento de tenants.

Cubre REQ-PROV-004 (ciclo de vida y verificaciones), REQ-PROV-005
(roles de mínimo privilegio), REQ-PROV-006 (idempotencia y fallo
parcial), REQ-PROV-009 (planos de privilegio separados), REQ-PROV-010
(servicio único), REQ-PROV-011 (activación del primer OA por CLI) y
REQ-PROV-012 (verificación limitada a metadatos) sobre el entorno
PostgreSQL aislado de T6.

El clúster es efímero (`initdb`/`pg_ctl` en /tmp/opencode) y se destruye
al terminar el módulo; `p2` y `p2_test` operativos no participan.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Iterator

import psycopg
import psycopg.errors
import pyotp
import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url

from app.auth.passwords import verify_password
from app.control.engine import crear_sessionmaker
from app.provisioning import runner as runner_module
from app.provisioning import service
from app.provisioning.cli import CliError, CliIO, activate_org_admin
from app.provisioning.runner import run_pending_requests
from app.provisioning.service import (
    STEP_ACTIVATION,
    STEP_DATABASE,
    STEP_FIRST_OA,
    STEP_GRANTS,
    STEP_MIGRATIONS,
    STEP_ROLES,
    STEP_VERIFICATION,
    ProvisioningError,
    TenantProvisioningRequest,
    provision_tenant,
    validate_provisioning_request,
    verify_tenant_metadata,
)
from app.revision import EXPECTED_TENANT_REVISION
from app.tenancy.errors import TenantAccessDenied
from app.tenancy.resolver import TenantResolver
from tests.helpers.cluster_temporal import pg_tool
from tests.helpers.entorno_aislado import crear_entorno_aislado

pytestmark = pytest.mark.critical

_SLUG_B = "t23b"
_SLUG_FLOW = "t23flow"
_SLUG_RETRY = "t23retry"
_SLUG_CLI = "t23cli"
_SLUG_PANEL = "t23panel"

_ACTOR = "qa-t23"
_OPERATOR = "operador-t23"
_CONTROL_RUNTIME_ROLE = "dms_control_rt"
_FLOW_PASSWORD = "OaPassword-T23!"
_FLOW_TOTP_SECRET = "KRSXG5CTMVRXEZLU"
_SECRET_MARKER = "SECRETO_OPERATIVO_T23"


def _native(url: str) -> str:
    return (
        make_url(url)
        .set(drivername="postgresql")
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


def _tenant_url(admin_url: str, database: str) -> str:
    return (
        make_url(admin_url)
        .set(database=database)
        .render_as_string(hide_password=False)
    )


def _role_url(sock: str, database: str, role: str) -> str:
    return f"postgresql://{role}@/{database}?host={sock}"


def _request(slug: str) -> TenantProvisioningRequest:
    return TenantProvisioningRequest(
        slug=slug,
        display_name=f"Tenant {slug}",
        first_oa_login=f"oa.{slug}",
        first_oa_name=f"OA {slug}",
        requested_by=_ACTOR,
    )


def _org(control_url: str, slug: str) -> dict[str, Any]:
    rows = _sql(
        control_url,
        "SELECT id::text, slug, display_name, db_name, runtime_role, "
        "state, failed_step FROM organizations WHERE slug = %s",
        (slug,),
    )
    assert len(rows) == 1
    keys = (
        "id",
        "slug",
        "display_name",
        "db_name",
        "runtime_role",
        "state",
        "failed_step",
    )
    return dict(zip(keys, rows[0]))


def _database_exists(admin_url: str, database: str) -> bool:
    return bool(
        _sql(
            admin_url,
            "SELECT count(*) FROM pg_database WHERE datname = %s",
            (database,),
        )[0][0]
    )


def _role_exists(admin_url: str, role: str) -> bool:
    return bool(
        _sql(
            admin_url,
            "SELECT count(*) FROM pg_roles WHERE rolname = %s",
            (role,),
        )[0][0]
    )


def _oa_rows(control_url: str, organization_id: str) -> list[tuple[Any, ...]]:
    return _sql(
        control_url,
        "SELECT id::text, login, display_name, role, active, "
        "password_hash, totp_secret_enc, totp_last_step "
        "FROM accounts WHERE organization_id = %s ORDER BY created_at, id",
        (organization_id,),
    )


def _audit_rows(
    control_url: str, organization_id: str
) -> list[tuple[Any, ...]]:
    return _sql(
        control_url,
        "SELECT actor, event, result, target, details::text "
        "FROM security_audit WHERE organization_id = %s ORDER BY id",
        (organization_id,),
    )


def _step_pairs(
    control_url: str, organization_id: str
) -> list[tuple[str, str]]:
    return [
        (str(step), str(result))
        for step, result in _sql(
            control_url,
            "SELECT details->>'step', result FROM security_audit "
            "WHERE organization_id = %s AND event = 'provisioning' "
            "AND details ? 'step' ORDER BY id",
            (organization_id,),
        )
    ]


def _assert_no_secrets(
    rows: list[tuple[Any, ...]], *secrets: str
) -> None:
    for actor, event, result, target, details in rows:
        blob = f"{actor} {event} {result} {target} {details}"
        for secret in secrets:
            assert secret not in blob
        assert "postgresql://" not in blob
        assert "password_hash" not in blob
        assert "totp_secret" not in blob
        assert "$argon2" not in blob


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


def _must_not_prompt(_prompt: str) -> str:
    raise AssertionError("el comando no debía solicitar entrada")


@pytest.fixture(scope="module")
def entorno() -> Iterator[dict[str, Any]]:
    if pg_tool("initdb") is None or pg_tool("pg_ctl") is None:
        pytest.skip("binarios de PostgreSQL no disponibles")

    with crear_entorno_aislado() as info:
        _sql(
            info["admin_url"],
            "CREATE ROLE dms_control_rt LOGIN NOSUPERUSER NOCREATEDB "
            "NOCREATEROLE NOREPLICATION NOBYPASSRLS",
        )
        tenants: dict[str, service.TenantProvisioningResult] = {}
        for slug in (_SLUG_B, _SLUG_FLOW):
            tenants[slug] = provision_tenant(
                _request(slug),
                admin_url=info["admin_url"],
                control_url=info["control_url"],
                control_runtime_role=_CONTROL_RUNTIME_ROLE,
                correlation_id=f"corr-t23-{slug}",
            )
        yield {
            **info,
            "tenants": tenants,
            "control_database": str(
                make_url(info["control_url"]).database
            ),
        }


def test_REQ_PROV_004_2_y_006_2_aprovisionamiento_completo_e_idempotente(
    entorno: dict[str, Any],
) -> None:
    """AC-PROV-004.2/006.2/003.1: tenant B termina en
    PENDING_ADMIN_ACTIVATION con base, roles, revisión, OA inactivo sin
    credenciales y auditoría; repetir no duplica recursos."""
    admin_url = entorno["admin_url"]
    control_url = entorno["control_url"]
    resultado = entorno["tenants"][_SLUG_B]
    database = f"dms_{_SLUG_B}"
    owner_role = f"dms_{_SLUG_B}_own"
    runtime_role = f"dms_{_SLUG_B}_rt"

    assert resultado.state == "PENDING_ADMIN_ACTIVATION"
    assert resultado.database == database
    assert resultado.revision == EXPECTED_TENANT_REVISION
    assert [item.step for item in resultado.steps] == [
        STEP_ROLES,
        STEP_DATABASE,
        STEP_MIGRATIONS,
        STEP_GRANTS,
        STEP_VERIFICATION,
        STEP_FIRST_OA,
        STEP_ACTIVATION,
    ]

    org = _org(control_url, _SLUG_B)
    assert org["id"] == resultado.organization_id
    assert org["state"] == "PENDING_ADMIN_ACTIVATION"
    assert org["failed_step"] is None
    assert org["db_name"] == database
    assert org["runtime_role"] == runtime_role

    assert _database_exists(admin_url, database)
    assert _role_exists(admin_url, owner_role)
    assert _role_exists(admin_url, runtime_role)
    assert _sql(
        _tenant_url(admin_url, database),
        "SELECT version_num FROM alembic_version",
    ) == [(EXPECTED_TENANT_REVISION,)]
    assert _sql(
        _tenant_url(admin_url, database),
        "SELECT tableowner FROM pg_tables "
        "WHERE schemaname = 'public' AND tablename = 'secciones'",
    ) == [(owner_role,)]

    oa = _oa_rows(control_url, org["id"])
    assert len(oa) == 1
    (
        account_id,
        login,
        _display_name,
        role,
        active,
        password_hash,
        totp_secret_enc,
        totp_last_step,
    ) = oa[0]
    assert account_id == resultado.first_oa_account_id
    assert login == f"oa.{_SLUG_B}"
    assert role == "OA"
    assert active is False
    assert password_hash is None
    assert totp_secret_enc is None
    assert totp_last_step is None

    antes = (
        _sql(
            control_url,
            "SELECT count(*) FROM organizations WHERE slug = %s",
            (_SLUG_B,),
        ),
        _sql(
            admin_url,
            "SELECT count(*) FROM pg_database WHERE datname = %s",
            (database,),
        ),
        _sql(
            admin_url,
            "SELECT count(*) FROM pg_roles WHERE rolname IN (%s, %s)",
            (owner_role, runtime_role),
        ),
        _sql(
            control_url,
            "SELECT count(*) FROM accounts WHERE organization_id = %s",
            (org["id"],),
        ),
    )

    repetido = provision_tenant(
        _request(_SLUG_B),
        admin_url=admin_url,
        control_url=control_url,
        control_runtime_role=_CONTROL_RUNTIME_ROLE,
        correlation_id="corr-t23-idempotent",
    )
    assert repetido.state == "PENDING_ADMIN_ACTIVATION"
    assert repetido.steps == ()
    assert repetido.organization_id == resultado.organization_id

    despues = (
        _sql(
            control_url,
            "SELECT count(*) FROM organizations WHERE slug = %s",
            (_SLUG_B,),
        ),
        _sql(
            admin_url,
            "SELECT count(*) FROM pg_database WHERE datname = %s",
            (database,),
        ),
        _sql(
            admin_url,
            "SELECT count(*) FROM pg_roles WHERE rolname IN (%s, %s)",
            (owner_role, runtime_role),
        ),
        _sql(
            control_url,
            "SELECT count(*) FROM accounts WHERE organization_id = %s",
            (org["id"],),
        ),
    )
    assert despues == antes

    eventos = _audit_rows(control_url, org["id"])
    assert any(
        '"step": "idempotent"' in details for *_rest, details in eventos
    )
    _assert_no_secrets(eventos)


async def test_REQ_PROV_004_1_y_006_1_fallo_por_paso_y_reintento(
    entorno: dict[str, Any],
) -> None:
    """AC-PROV-004.1/006.1/006.2: inyectar un fallo en cada paso deja
    FAILED con el paso registrado, conserva los recursos ya creados, no
    es rutable y un reintento converge sin duplicados ni destrucción."""
    admin_url = entorno["admin_url"]
    control_url = entorno["control_url"]
    database = f"dms_{_SLUG_RETRY}"
    owner_role = f"dms_{_SLUG_RETRY}_own"
    runtime_role = f"dms_{_SLUG_RETRY}_rt"
    resolver = TenantResolver(
        control_session_factory=crear_sessionmaker(control_url)
    )

    fallos = (
        (STEP_ROLES, "_ensure_roles"),
        (STEP_DATABASE, "_ensure_database"),
        (STEP_MIGRATIONS, "apply_tenant_chain"),
        (STEP_GRANTS, "_apply_grants"),
        (STEP_VERIFICATION, "verify_tenant_metadata"),
        (STEP_FIRST_OA, "_register_first_oa"),
        (STEP_ACTIVATION, "_mark_pending_activation"),
    )
    retencion = {
        STEP_ROLES: False,
        STEP_DATABASE: False,
        STEP_MIGRATIONS: True,
        STEP_GRANTS: True,
        STEP_VERIFICATION: True,
        STEP_FIRST_OA: True,
        STEP_ACTIVATION: True,
    }

    try:
        for step, target in fallos:
            monkey = pytest.MonkeyPatch()

            def _boom(*_args: Any, **_kwargs: Any) -> Any:
                raise RuntimeError(f"fallo inyectado en {step}")

            monkey.setattr(service, target, _boom)
            try:
                with pytest.raises(ProvisioningError) as excinfo:
                    provision_tenant(
                        _request(_SLUG_RETRY),
                        admin_url=admin_url,
                        control_url=control_url,
                        control_runtime_role=_CONTROL_RUNTIME_ROLE,
                        correlation_id=f"corr-t23-{step}",
                    )
            finally:
                monkey.undo()

            assert excinfo.value.step == step
            org = _org(control_url, _SLUG_RETRY)
            assert org["state"] == "FAILED"
            assert org["failed_step"] == step
            assert _database_exists(admin_url, database) is retencion[step]
            if step == STEP_ROLES:
                assert _role_exists(admin_url, owner_role) is False
                assert _role_exists(admin_url, runtime_role) is False
            else:
                assert _role_exists(admin_url, owner_role) is True
                assert _role_exists(admin_url, runtime_role) is True
            oa = _oa_rows(control_url, org["id"])
            assert len(oa) == (1 if step == STEP_ACTIVATION else 0)

            with pytest.raises(TenantAccessDenied) as denied:
                await resolver.resolve(
                    SimpleNamespace(organization_id=org["id"])
                )
            assert denied.value.code == "TENANT_NOT_ACTIVE"
            assert resolver.cache.snapshot() == {}

        resultado = provision_tenant(
            _request(_SLUG_RETRY),
            admin_url=admin_url,
            control_url=control_url,
            control_runtime_role=_CONTROL_RUNTIME_ROLE,
            correlation_id="corr-t23-retry",
        )
        assert resultado.state == "PENDING_ADMIN_ACTIVATION"
        org = _org(control_url, _SLUG_RETRY)
        assert org["state"] == "PENDING_ADMIN_ACTIVATION"
        assert org["failed_step"] is None

        assert _sql(
            control_url,
            "SELECT count(*) FROM organizations WHERE slug = %s",
            (_SLUG_RETRY,),
        ) == [(1,)]
        assert _sql(
            admin_url,
            "SELECT count(*) FROM pg_database WHERE datname = %s",
            (database,),
        ) == [(1,)]
        assert _sql(
            admin_url,
            "SELECT count(*) FROM pg_roles WHERE rolname IN (%s, %s)",
            (owner_role, runtime_role),
        ) == [(2,)]
        assert len(_oa_rows(control_url, org["id"])) == 1
        assert _sql(
            _tenant_url(admin_url, database),
            "SELECT version_num FROM alembic_version",
        ) == [(EXPECTED_TENANT_REVISION,)]

        eventos = _audit_rows(control_url, org["id"])
        fallidos = {
            details.split('"step": "', 1)[1].split('"', 1)[0]
            for _actor, _event, result, _target, details in eventos
            if result == "failed" and '"step": "' in details
        }
        assert fallidos == {step for step, _target in fallos}
        _assert_no_secrets(eventos)

        assert service.__file__ is not None
        fuente = Path(service.__file__).read_text(encoding="utf-8").upper()
        assert "DROP DATABASE" not in fuente
        assert "DROP ROLE" not in fuente
        assert "TRUNCATE" not in fuente
    finally:
        await resolver.dispose()


def test_REQ_PROV_005_1_2_y_009_1_privilegios_reales_del_runtime(
    entorno: dict[str, Any],
) -> None:
    """AC-PROV-005.1/.2 y AC-PROV-009.1: el rol runtime del tenant B solo
    conecta a su base, no altera ni deshabilita el ledger y no puede
    aprovisionar bases, roles ni esquemas."""
    admin_url = entorno["admin_url"]
    sock = entorno["sock"]
    b = entorno["tenants"][_SLUG_B]
    flow = entorno["tenants"][_SLUG_FLOW]
    b_runtime = _role_url(sock, b.database, b.runtime_role)
    flow_runtime = _role_url(sock, flow.database, flow.runtime_role)

    with psycopg.connect(b_runtime) as conn:
        assert conn.execute("SELECT current_database()").fetchone() == (
            b.database,
        )
    with psycopg.connect(flow_runtime) as conn:
        assert conn.execute("SELECT current_database()").fetchone() == (
            flow.database,
        )

    for url in (
        _role_url(sock, flow.database, b.runtime_role),
        _role_url(sock, b.database, flow.runtime_role),
        _role_url(sock, entorno["control_database"], b.runtime_role),
        _role_url(sock, b.database, _CONTROL_RUNTIME_ROLE),
    ):
        with pytest.raises(psycopg.OperationalError) as excinfo:
            with psycopg.connect(url, connect_timeout=3):
                pass
        assert "permission denied for database" in str(excinfo.value)
        if excinfo.value.sqlstate is not None:
            assert excinfo.value.sqlstate == "42501"

    atributos = _sql(
        admin_url,
        "SELECT rolcanlogin, rolsuper, rolcreatedb, rolcreaterole, "
        "rolreplication, rolbypassrls FROM pg_roles WHERE rolname = %s",
        (b.runtime_role,),
    )[0]
    assert tuple(bool(value) for value in atributos) == (
        True,
        False,
        False,
        False,
        False,
        False,
    )

    _sql(
        b_runtime,
        "INSERT INTO auditoria_eventos (tipo_accion, resultado) "
        "VALUES ('T23_RUNTIME', 'OK')",
    )
    assert _sql(
        b_runtime,
        "SELECT count(*) FROM auditoria_eventos "
        "WHERE tipo_accion = 'T23_RUNTIME'",
    ) == [(1,)]

    for statement in (
        "UPDATE auditoria_eventos SET resultado = 'X' "
        "WHERE tipo_accion = 'T23_RUNTIME'",
        "DELETE FROM auditoria_eventos WHERE tipo_accion = 'T23_RUNTIME'",
        "TRUNCATE auditoria_eventos",
        "ALTER TABLE auditoria_eventos "
        "DISABLE TRIGGER tg_ledger_auditoria_inmutable",
        "DROP TRIGGER tg_ledger_auditoria_inmutable "
        "ON auditoria_eventos",
        "SET session_replication_role = 'replica'",
    ):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            _sql(b_runtime, statement)

    for statement in (
        "CREATE DATABASE t23_intento",
        "CREATE ROLE t23_intento",
        "CREATE SCHEMA t23_intento",
        "CREATE TABLE t23_intento (id INTEGER)",
        "ALTER TABLE secciones ADD COLUMN t23_intento INTEGER",
    ):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            _sql(b_runtime, statement)


def test_REQ_PROV_012_1_2_verificacion_solo_metadatos_auditada(
    entorno: dict[str, Any],
) -> None:
    """AC-PROV-012.1/.2: con filas operativas sembradas, el rol de
    verificación no puede leerlas, la verificación solo usa metadatos y
    el resultado técnico queda auditado sin datos operativos."""
    admin_url = entorno["admin_url"]
    control_url = entorno["control_url"]
    b = entorno["tenants"][_SLUG_B]

    _sql(
        _tenant_url(admin_url, b.database),
        "INSERT INTO secciones (nombre, tipo) VALUES (%s, 'GENERAL')",
        (_SECRET_MARKER,),
    )

    reporte = verify_tenant_metadata(
        admin_url=admin_url,
        database=b.database,
        state="PENDING_ADMIN_ACTIVATION",
        owner_role=b.owner_role,
    )
    assert reporte.passed is True
    assert reporte.database == b.database
    assert reporte.schema == "public"
    assert reporte.revision == EXPECTED_TENANT_REVISION
    assert reporte.operational_tables_with_select == ()

    with psycopg.connect(
        _tenant_url(admin_url, b.database), autocommit=True
    ) as conn:
        conn.execute("SET ROLE dms_verify")
        assert conn.execute(
            "SELECT has_table_privilege(current_user, 'secciones', "
            "'SELECT')"
        ).fetchone() == (False,)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(
                "SELECT nombre FROM secciones WHERE nombre = %s",
                (_SECRET_MARKER,),
            ).fetchall()
        legibles = conn.execute(
            "SELECT c.relname FROM pg_class c "
            "JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'public' "
            "AND c.relkind IN ('r', 'p') "
            "AND c.relname <> 'alembic_version' "
            "AND has_table_privilege(current_user, c.oid, 'SELECT')"
        ).fetchall()
        assert legibles == []
        assert conn.execute(
            "SELECT version_num FROM alembic_version"
        ).fetchone() == (EXPECTED_TENANT_REVISION,)

    org = _org(control_url, _SLUG_B)
    eventos = _audit_rows(control_url, org["id"])
    verificaciones = [
        details
        for _actor, _event, _result, _target, details in eventos
        if '"step": "verification"' in details
    ]
    assert verificaciones
    ultima = verificaciones[-1]
    assert f'"revision": "{EXPECTED_TENANT_REVISION}"' in ultima
    assert '"schema": "public"' in ultima
    assert '"metadata_only": true' in ultima
    assert '"operational_tables_with_select": []' in ultima
    assert _SECRET_MARKER not in ultima
    _assert_no_secrets(eventos)


async def test_REQ_PROV_011_1_2_3_4_cli_activacion_routing_y_no_sobrescritura(
    entorno: dict[str, Any],
    tmp_path: Path,
) -> None:
    """AC-PROV-011.1/.2/.3/.4 y AC-PROV-004.2: el OA pendiente no tiene
    credenciales ni ruta web de activación; el CLI lo activa, el tenant
    pasa a ACTIVE y solo entonces es rutable; una segunda activación se
    rechaza sin sobrescribir credenciales."""
    control_url = entorno["control_url"]
    flow = entorno["tenants"][_SLUG_FLOW]
    org = _org(control_url, _SLUG_FLOW)
    pendiente = _oa_rows(control_url, org["id"])
    assert len(pendiente) == 1
    assert pendiente[0][4] is False
    assert pendiente[0][5] is None
    assert pendiente[0][6] is None
    assert pendiente[0][7] is None
    assert org["state"] == "PENDING_ADMIN_ACTIVATION"

    resolver = TenantResolver(
        control_session_factory=crear_sessionmaker(control_url)
    )
    try:
        with pytest.raises(TenantAccessDenied) as denied:
            await resolver.resolve(
                SimpleNamespace(organization_id=org["id"])
            )
        assert denied.value.code == "TENANT_NOT_ACTIVE"
        assert resolver.cache.snapshot() == {}

        import app.main as main_module

        rutas = {
            str(getattr(route, "path", "")).lower()
            for route in main_module.app.routes
        }
        for prohibido in ("activate", "recover", "bootstrap", "provision"):
            assert not any(prohibido in ruta for ruta in rutas)
        assert main_module.__file__ is not None
        fuente_main = Path(main_module.__file__).read_text(
            encoding="utf-8"
        )
        assert "activate_org_admin" not in fuente_main
        assert "recover_admin" not in fuente_main

        now = datetime.now(timezone.utc)
        codigo = pyotp.TOTP(_FLOW_TOTP_SECRET).at(now)
        salidas: list[str] = []
        activado = activate_org_admin(
            tenant=_SLUG_FLOW,
            control_url=control_url,
            io=_io(
                secrets=(
                    _FLOW_PASSWORD,
                    _FLOW_PASSWORD,
                    codigo,
                ),
                outputs=salidas,
            ),
            os_user=_OPERATOR,
            now=now,
            totp_secret_factory=lambda: _FLOW_TOTP_SECRET,
        )
        assert activado.tenant_state == "ACTIVE"
        assert activado.login == f"oa.{_SLUG_FLOW}"
        assert _org(control_url, _SLUG_FLOW)["state"] == "ACTIVE"
        activa = _oa_rows(control_url, org["id"])[0]
        assert activa[4] is True
        assert verify_password(_FLOW_PASSWORD, activa[5])
        assert activa[6] is not None
        assert activa[7] is not None
        assert sum(line.count(_FLOW_TOTP_SECRET) for line in salidas) == 1

        auditoria = [
            row
            for row in _audit_rows(control_url, org["id"])
            if row[1] == "identity"
            and '"action": "activate-org-admin"' in row[4]
        ]
        assert any(
            row[0] == _OPERATOR
            and row[2] == "success"
            and row[3] == f"oa.{_SLUG_FLOW}"
            and '"tenant_state": "ACTIVE"' in row[4]
            for row in auditoria
        )
        _assert_no_secrets(
            auditoria, _FLOW_PASSWORD, _FLOW_TOTP_SECRET
        )

        secretos = tmp_path / "tenant_secrets.json"
        secretos.write_text(
            json.dumps({_SLUG_FLOW: "trust-auth-secret"}),
            encoding="utf-8",
        )
        secretos.chmod(0o600)
        routed = TenantResolver(
            control_session_factory=crear_sessionmaker(control_url),
            secrets_file=secretos,
        )
        try:
            async for session in routed.tenant_session(
                SimpleNamespace(organization_id=org["id"])
            ):
                assert (
                    await session.execute(text("SELECT current_database()"))
                ).scalar_one() == flow.database
                assert (
                    await session.execute(
                        text("SELECT version_num FROM alembic_version")
                    )
                ).scalar_one() == EXPECTED_TENANT_REVISION
        finally:
            await routed.dispose()

        with pytest.raises(CliError):
            activate_org_admin(
                tenant=_SLUG_FLOW,
                control_url=control_url,
                io=CliIO(
                    prompt=_must_not_prompt,
                    prompt_secret=_must_not_prompt,
                    write=lambda _line: None,
                ),
                os_user=_OPERATOR,
                now=now,
                totp_secret_factory=lambda: _FLOW_TOTP_SECRET,
            )
        repetido = provision_tenant(
            _request(_SLUG_FLOW),
            admin_url=entorno["admin_url"],
            control_url=control_url,
            control_runtime_role=_CONTROL_RUNTIME_ROLE,
            correlation_id="corr-t23-flow-idempotent",
        )
        assert repetido.state == "ACTIVE"
        assert repetido.steps == ()
        assert repetido.organization_id == flow.organization_id
        final = _oa_rows(control_url, org["id"])
        assert len(final) == 1
        assert verify_password(_FLOW_PASSWORD, final[0][5])
        assert _org(control_url, _SLUG_FLOW)["state"] == "ACTIVE"
        assert any(
            '"step": "idempotent"' in row[4]
            for row in _audit_rows(control_url, org["id"])
        )
        denegados = [
            row
            for row in _audit_rows(control_url, org["id"])
            if row[1] == "identity"
            and row[2] == "denied"
            and '"action": "activate-org-admin"' in row[4]
        ]
        assert any(
            row[0] == _OPERATOR
            and row[3] == f"oa.{_SLUG_FLOW}"
            and '"reason": "tenant_not_pending"' in row[4]
            for row in denegados
        )
    finally:
        await resolver.dispose()


def test_REQ_PROV_010_1_cli_y_runner_producen_estado_equivalente(
    entorno: dict[str, Any],
) -> None:
    """AC-PROV-010.1: la ruta CLI y la solicitud ejecutada por el runner
    invocan el mismo servicio y producen la misma revisión, estado,
    auditoría por paso y cuenta OA pendiente."""
    admin_url = entorno["admin_url"]
    control_url = entorno["control_url"]

    directa = provision_tenant(
        _request(_SLUG_CLI),
        admin_url=admin_url,
        control_url=control_url,
        control_runtime_role=_CONTROL_RUNTIME_ROLE,
        correlation_id="corr-t23-cli",
    )

    panel_request = _request(_SLUG_PANEL)
    validate_provisioning_request(panel_request)
    _sql(
        control_url,
        "INSERT INTO provisioning_requests "
        "(slug, display_name, first_oa_login, first_oa_name, "
        "requested_by, status) VALUES (%s, %s, %s, %s, %s, 'PENDING')",
        (
            panel_request.slug,
            panel_request.display_name,
            panel_request.first_oa_login,
            panel_request.first_oa_name,
            panel_request.requested_by,
        ),
    )
    reporte = run_pending_requests(
        admin_url=admin_url,
        control_url=control_url,
        control_runtime_role=_CONTROL_RUNTIME_ROLE,
        operator=_OPERATOR,
        limit=10,
        correlation_id="corr-t23-panel",
    )
    panel = [
        outcome
        for outcome in reporte.outcomes
        if outcome.slug == _SLUG_PANEL
    ]
    assert len(panel) == 1
    assert panel[0].status == "COMPLETED"
    assert panel[0].organization_id is not None

    fila = _sql(
        control_url,
        "SELECT status, result FROM provisioning_requests "
        "WHERE slug = %s",
        (_SLUG_PANEL,),
    )
    assert len(fila) == 1
    assert fila[0][0] == "COMPLETED"
    resultado_panel = json.loads(str(fila[0][1]))
    assert resultado_panel["state"] == "PENDING_ADMIN_ACTIVATION"
    assert resultado_panel["revision"] == EXPECTED_TENANT_REVISION
    assert "password" not in str(fila[0][1]).lower()
    assert "totp" not in str(fila[0][1]).lower()

    panel_org = _org(control_url, _SLUG_PANEL)
    assert panel_org["state"] == "PENDING_ADMIN_ACTIVATION"
    assert directa.state == "PENDING_ADMIN_ACTIVATION"
    assert directa.revision == resultado_panel["revision"]
    assert runner_module.provision_tenant is service.provision_tenant

    assert _step_pairs(control_url, directa.organization_id) == (
        _step_pairs(control_url, panel[0].organization_id or "")
    )
    assert [step for step, _result in _step_pairs(
        control_url, directa.organization_id
    )] == [
        "registry",
        "roles",
        "database",
        "migrations",
        "grants",
        "verification",
        "first_oa",
        "activation",
    ]

    for organization_id in (
        directa.organization_id,
        panel[0].organization_id,
    ):
        assert organization_id is not None
        oa = _oa_rows(control_url, organization_id)
        assert len(oa) == 1
        assert oa[0][3] == "OA"
        assert oa[0][4] is False
        assert oa[0][5] is None
        assert oa[0][6] is None
        assert oa[0][7] is None
