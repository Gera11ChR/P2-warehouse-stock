"""T11 — servicio compartido de aprovisionamiento de tenants.

Cubre REQ-PROV-004 (ciclo de vida y verificaciones), REQ-PROV-006
(idempotencia, fallo parcial y reintento), REQ-PROV-012 (verificación
limitada a metadatos) y REQ-TENANT-002 (una base operativa independiente
por tenant) sobre el entorno PostgreSQL aislado de T6.

El clúster es efímero (initdb/pg_ctl en /tmp/opencode) y se destruye al
terminar el módulo; `p2` y `p2_test` no participan.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Iterator

import psycopg
import psycopg.errors
import pytest
from sqlalchemy.engine import make_url

from app.provisioning import service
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
    apply_tenant_chain,
    provision_tenant,
    verify_tenant_metadata,
)
from app.revision import EXPECTED_TENANT_REVISION
from tests.helpers.cluster_temporal import pg_tool
from tests.helpers.entorno_aislado import crear_entorno_aislado

pytestmark = pytest.mark.critical

_TENANT_OK = "t11ok"
_TENANT_RETRY = "t11f"
_CONTROL_RUNTIME_ROLE = "dms_control_rt"


def _sql(
    url: str,
    query: str,
    params: tuple[Any, ...] = (),
) -> list[tuple[Any, ...]]:
    native = (
        make_url(url)
        .set(drivername="postgresql")
        .render_as_string(hide_password=False)
    )
    with psycopg.connect(native, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(query, params)
            if cur.description is not None:
                return cur.fetchall()
            return []


def _request(slug: str) -> TenantProvisioningRequest:
    return TenantProvisioningRequest(
        slug=slug,
        display_name=f"Tenant {slug}",
        first_oa_login=f"oa.{slug}",
        first_oa_name=f"OA {slug}",
        requested_by="qa-t11",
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


def _tenant_url(admin_url: str, database: str) -> str:
    return (
        make_url(admin_url)
        .set(database=database)
        .render_as_string(hide_password=False)
    )


@pytest.fixture(scope="module")
def entorno_t11() -> Iterator[dict[str, Any]]:
    if pg_tool("initdb") is None or pg_tool("pg_ctl") is None:
        pytest.skip("binarios de PostgreSQL no disponibles")

    with crear_entorno_aislado() as info:
        _sql(
            info["admin_url"],
            "CREATE ROLE dms_control_rt LOGIN NOSUPERUSER NOCREATEDB "
            "NOCREATEROLE NOREPLICATION NOBYPASSRLS",
        )
        yield info


def _provision(
    entorno: dict[str, Any],
    slug: str,
) -> service.TenantProvisioningResult:
    return provision_tenant(
        _request(slug),
        admin_url=entorno["admin_url"],
        control_url=entorno["control_url"],
        control_runtime_role=_CONTROL_RUNTIME_ROLE,
        correlation_id=f"corr-{slug}",
    )


@pytest.fixture(scope="module")
def tenant_exitoso(entorno_t11: dict[str, Any]) -> service.TenantProvisioningResult:
    return _provision(entorno_t11, _TENANT_OK)


@pytest.fixture(scope="module")
def tenant_reintentado(
    entorno_t11: dict[str, Any],
) -> tuple[service.TenantProvisioningResult, list[dict[str, Any]]]:
    request = _request(_TENANT_RETRY)
    admin_url = entorno_t11["admin_url"]
    control_url = entorno_t11["control_url"]
    database = f"dms_{_TENANT_RETRY}"
    owner_role = f"dms_{_TENANT_RETRY}_own"
    runtime_role = f"dms_{_TENANT_RETRY}_rt"

    fallos = (
        (STEP_ROLES, "_ensure_roles"),
        (STEP_DATABASE, "_ensure_database"),
        (STEP_MIGRATIONS, "apply_tenant_chain"),
        (STEP_GRANTS, "_apply_grants"),
        (STEP_VERIFICATION, "verify_tenant_metadata"),
        (STEP_FIRST_OA, "_register_first_oa"),
        (STEP_ACTIVATION, "_mark_pending_activation"),
    )
    observaciones: list[dict[str, Any]] = []

    for step, target in fallos:
        monkey = pytest.MonkeyPatch()

        def _boom(*args: Any, **kwargs: Any) -> Any:
            raise RuntimeError(f"fallo inyectado en {step}")

        monkey.setattr(service, target, _boom)
        try:
            with pytest.raises(ProvisioningError) as excinfo:
                provision_tenant(
                    request,
                    admin_url=admin_url,
                    control_url=control_url,
                    control_runtime_role=_CONTROL_RUNTIME_ROLE,
                    correlation_id=f"corr-{_TENANT_RETRY}-{step}",
                )
        finally:
            monkey.undo()

        assert excinfo.value.step == step
        org = _org(control_url, _TENANT_RETRY)
        assert org["state"] == "FAILED"
        assert org["failed_step"] == step
        observaciones.append(
            {
                "step": step,
                "database_exists": _database_exists(admin_url, database),
                "owner_role_exists": _role_exists(admin_url, owner_role),
                "runtime_role_exists": _role_exists(
                    admin_url, runtime_role
                ),
                "oa_count": len(_oa_rows(control_url, org["id"])),
            }
        )

    result = provision_tenant(
        request,
        admin_url=admin_url,
        control_url=control_url,
        control_runtime_role=_CONTROL_RUNTIME_ROLE,
        correlation_id=f"corr-{_TENANT_RETRY}-final",
    )
    return result, observaciones


def _audit_rows(
    control_url: str, organization_id: str
) -> list[tuple[Any, ...]]:
    return _sql(
        control_url,
        "SELECT actor, event, result, target, details::text "
        "FROM security_audit WHERE organization_id = %s "
        "ORDER BY id",
        (organization_id,),
    )


def test_REQ_PROV_004_2_provisionado_no_habilitado(
    entorno_t11: dict[str, Any],
    tenant_exitoso: service.TenantProvisioningResult,
) -> None:
    """AC-PROV-004.2: verificaciones OK ⇒ PENDING_ADMIN_ACTIVATION, no
    ACTIVE, con un OA inactivo sin credenciales."""
    admin_url = entorno_t11["admin_url"]
    control_url = entorno_t11["control_url"]
    slug = _TENANT_OK
    database = f"dms_{slug}"
    owner_role = f"dms_{slug}_own"
    runtime_role = f"dms_{slug}_rt"

    assert tenant_exitoso.state == "PENDING_ADMIN_ACTIVATION"
    assert [item.step for item in tenant_exitoso.steps] == [
        STEP_ROLES,
        STEP_DATABASE,
        STEP_MIGRATIONS,
        STEP_GRANTS,
        STEP_VERIFICATION,
        STEP_FIRST_OA,
        STEP_ACTIVATION,
    ]

    org = _org(control_url, slug)
    assert org["state"] == "PENDING_ADMIN_ACTIVATION"
    assert org["failed_step"] is None
    assert org["db_name"] == database
    assert org["runtime_role"] == runtime_role

    assert _database_exists(admin_url, database)
    assert _role_exists(admin_url, owner_role)
    assert _role_exists(admin_url, runtime_role)
    assert _role_exists(admin_url, "dms_verify")

    assert _sql(
        admin_url,
        "SELECT count(*) FROM pg_database WHERE datname = %s",
        (database,),
    ) == [(1,)]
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
        display_name,
        role,
        active,
        password_hash,
        totp_secret,
        totp_last_step,
    ) = oa[0]
    assert account_id == tenant_exitoso.first_oa_account_id
    assert login == f"oa.{slug}"
    assert display_name == f"OA {slug}"
    assert role == "OA"
    assert active is False
    assert password_hash is None
    assert totp_secret is None
    assert totp_last_step is None

    eventos = _audit_rows(control_url, org["id"])
    exitosos = {
        (actor, result, target)
        for actor, _event, result, target, _details in eventos
    }
    assert ("qa-t11", "success", slug) in exitosos
    pasos = {
        _json_step(details)
        for _a, _e, _r, _t, details in eventos
        if '"step": "verification"' in details
    }
    assert pasos == {"verification"}
    verificacion = [
        details
        for _a, _e, _r, _t, details in eventos
        if '"step": "verification"' in details
    ][-1]
    assert f'"revision": "{EXPECTED_TENANT_REVISION}"' in verificacion
    assert '"schema": "public"' in verificacion
    assert '"metadata_only": true' in verificacion
    _assert_sin_secretos(eventos)


def _json_step(details: str) -> str:
    return "verification" if '"step": "verification"' in details else ""


def _assert_sin_secretos(eventos: list[tuple[Any, ...]]) -> None:
    for actor, event, result, target, details in eventos:
        blob = f"{actor} {event} {result} {target} {details}".lower()
        assert "postgresql://" not in blob
        assert "password_hash" not in blob
        assert "totp_secret" not in blob
        assert "argon2" not in blob


def test_REQ_PROV_003_1_rerun_safe(
    entorno_t11: dict[str, Any],
    tenant_exitoso: service.TenantProvisioningResult,
) -> None:
    """AC-PROV-003.1: repetir el aprovisionamiento de un tenant ya
    aprovisionado no duplica bases, roles, registros ni cuentas."""
    admin_url = entorno_t11["admin_url"]
    control_url = entorno_t11["control_url"]
    slug = _TENANT_OK
    database = f"dms_{slug}"
    org = _org(control_url, slug)

    antes = (
        _sql(
            control_url,
            "SELECT count(*) FROM organizations WHERE slug = %s",
            (slug,),
        ),
        _sql(
            admin_url,
            "SELECT count(*) FROM pg_database WHERE datname = %s",
            (database,),
        ),
        _sql(
            admin_url,
            "SELECT count(*) FROM pg_roles WHERE rolname IN (%s, %s)",
            (f"dms_{slug}_own", f"dms_{slug}_rt"),
        ),
        _sql(
            control_url,
            "SELECT count(*) FROM accounts WHERE organization_id = %s",
            (org["id"],),
        ),
    )

    repetido = _provision(entorno_t11, slug)

    assert repetido.state == "PENDING_ADMIN_ACTIVATION"
    assert repetido.steps == ()
    assert repetido.organization_id == tenant_exitoso.organization_id
    despues = (
        _sql(
            control_url,
            "SELECT count(*) FROM organizations WHERE slug = %s",
            (slug,),
        ),
        _sql(
            admin_url,
            "SELECT count(*) FROM pg_database WHERE datname = %s",
            (database,),
        ),
        _sql(
            admin_url,
            "SELECT count(*) FROM pg_roles WHERE rolname IN (%s, %s)",
            (f"dms_{slug}_own", f"dms_{slug}_rt"),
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
        '"step": "idempotent"' in row[4] for row in eventos
    )


def test_REQ_PROV_012_1_y_2_verificacion_solo_metadatos(
    entorno_t11: dict[str, Any],
    tenant_exitoso: service.TenantProvisioningResult,
) -> None:
    """AC-PROV-012.1/.2: con filas operativas el rol de verificación sigue
    denegado, la verificación solo lee metadatos y los resultados técnicos
    quedan auditados sin datos operativos."""
    admin_url = entorno_t11["admin_url"]
    control_url = entorno_t11["control_url"]
    slug = _TENANT_OK
    database = f"dms_{slug}"

    _sql(
        _tenant_url(admin_url, database),
        "INSERT INTO secciones (nombre, tipo) "
        "VALUES ('SECRETO_OPERATIVO_T11', 'GENERAL')",
    )

    reporte = verify_tenant_metadata(
        admin_url=admin_url,
        database=database,
        state="PENDING_ADMIN_ACTIVATION",
        owner_role=f"dms_{slug}_own",
    )
    assert reporte.passed is True
    assert reporte.database == database
    assert reporte.schema == "public"
    assert reporte.revision == EXPECTED_TENANT_REVISION
    assert reporte.operational_tables_with_select == ()

    with psycopg.connect(
        _tenant_url(admin_url, database), autocommit=True
    ) as conn:
        conn.execute("SET ROLE dms_verify")
        assert conn.execute(
            "SELECT has_table_privilege(current_user, 'secciones', "
            "'SELECT')"
        ).fetchone() == (False,)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(
                "SELECT nombre FROM secciones "
                "WHERE nombre = 'SECRETO_OPERATIVO_T11'"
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

    org = _org(control_url, slug)
    eventos = _audit_rows(control_url, org["id"])
    verificacion = [
        details
        for _a, _e, _r, _t, details in eventos
        if '"step": "verification"' in details
    ][-1]
    assert "SECRETO_OPERATIVO_T11" not in verificacion
    assert '"checks": {' in verificacion
    assert '"operational_tables_with_select": []' in verificacion
    _assert_sin_secretos(eventos)


def test_REQ_PROV_004_1_y_006_fallo_controlado_y_reintento(
    entorno_t11: dict[str, Any],
    tenant_reintentado: tuple[
        service.TenantProvisioningResult, list[dict[str, Any]]
    ],
) -> None:
    """AC-PROV-004.1/.6.1/.6.2: un fallo por paso deja FAILED con el paso
    registrado y conserva la base creada; el reintento converge a un único
    conjunto de recursos y PENDING_ADMIN_ACTIVATION."""
    admin_url = entorno_t11["admin_url"]
    control_url = entorno_t11["control_url"]
    result, observaciones = tenant_reintentado
    slug = _TENANT_RETRY
    database = f"dms_{slug}"
    owner_role = f"dms_{slug}_own"
    runtime_role = f"dms_{slug}_rt"

    retencion = {
        STEP_ROLES: False,
        STEP_DATABASE: False,
        STEP_MIGRATIONS: True,
        STEP_GRANTS: True,
        STEP_VERIFICATION: True,
        STEP_FIRST_OA: True,
        STEP_ACTIVATION: True,
    }
    for observacion in observaciones:
        step = observacion["step"]
        assert observacion["database_exists"] is retencion[step], step
        if step == STEP_ROLES:
            assert observacion["owner_role_exists"] is False
            assert observacion["runtime_role_exists"] is False
        else:
            assert observacion["owner_role_exists"] is True
            assert observacion["runtime_role_exists"] is True
        assert observacion["oa_count"] == (
            1 if step == STEP_ACTIVATION else 0
        )

    assert result.state == "PENDING_ADMIN_ACTIVATION"
    org = _org(control_url, slug)
    assert org["state"] == "PENDING_ADMIN_ACTIVATION"
    assert org["failed_step"] is None

    assert _sql(
        control_url,
        "SELECT count(*) FROM organizations WHERE slug = %s",
        (slug,),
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
    assert _sql(
        control_url,
        "SELECT count(*) FROM accounts WHERE organization_id = %s "
        "AND role = 'OA'",
        (org["id"],),
    ) == [(1,)]
    assert _sql(
        _tenant_url(admin_url, database),
        "SELECT count(*) FROM alembic_version",
    ) == [(1,)]

    eventos = _audit_rows(control_url, org["id"])
    fallidos = {
        details.split('"step": "', 1)[1].split('"', 1)[0]
        for _a, _e, result_audit, _t, details in eventos
        if result_audit == "failed" and '"step": "' in details
    }
    assert fallidos == {
        STEP_ROLES,
        STEP_DATABASE,
        STEP_MIGRATIONS,
        STEP_GRANTS,
        STEP_VERIFICATION,
        STEP_FIRST_OA,
        STEP_ACTIVATION,
    }
    _assert_sin_secretos(eventos)


def test_REQ_TENANT_002_1_dos_bases_operativas_independientes(
    entorno_t11: dict[str, Any],
    tenant_exitoso: service.TenantProvisioningResult,
    tenant_reintentado: tuple[
        service.TenantProvisioningResult, list[dict[str, Any]]
    ],
) -> None:
    """AC-TENANT-002.1/.3: dos tenants aprovisionados viven en bases
    distintas, cada una con sus propias tablas y catálogos."""
    admin_url = entorno_t11["admin_url"]
    primer = f"dms_{_TENANT_OK}"
    segundo = f"dms_{_TENANT_RETRY}"

    catalogo = {
        str(nombre)
        for (nombre,) in _sql(
            admin_url, "SELECT datname FROM pg_database"
        )
    }
    assert primer in catalogo
    assert segundo in catalogo
    assert primer != segundo

    for database in (primer, segundo):
        tablas = {
            str(nombre)
            for (nombre,) in _sql(
                _tenant_url(admin_url, database),
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = 'public' "
                "AND table_type = 'BASE TABLE'",
            )
        }
        assert {"secciones", "equipos", "catalogo_materiales"} <= tablas
        assert _sql(
            _tenant_url(admin_url, database),
            "SELECT version_num FROM alembic_version",
        ) == [(EXPECTED_TENANT_REVISION,)]

    _sql(
        _tenant_url(admin_url, primer),
        "INSERT INTO secciones (nombre, tipo) "
        "VALUES ('Solo Tenant Primero T11', 'GENERAL')",
    )
    assert _sql(
        _tenant_url(admin_url, primer),
        "SELECT count(*) FROM secciones "
        "WHERE nombre = 'Solo Tenant Primero T11'",
    ) == [(1,)]
    assert _sql(
        _tenant_url(admin_url, segundo),
        "SELECT count(*) FROM secciones "
        "WHERE nombre = 'Solo Tenant Primero T11'",
    ) == [(0,)]

    assert tenant_exitoso.organization_id != (
        tenant_reintentado[0].organization_id
    )


def test_REQ_PROV_006_1_ninguna_operacion_destructiva() -> None:
    """AC-PROV-006.1: el servicio no contiene comandos que destruyan la
    base o los roles creados."""
    assert service.__file__ is not None
    fuente = Path(service.__file__).read_text(encoding="utf-8").upper()
    assert "DROP DATABASE" not in fuente
    assert "DROP ROLE" not in fuente
    assert "TRUNCATE" not in fuente
