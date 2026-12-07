"""T14 — resolver de tenants, caché de engines y sesión operativa.

Cubre REQ-ROUTE-001 (resolución solo desde el principal), REQ-ROUTE-002
(fail-closed sin base por defecto), REQ-ROUTE-003 (pools por tenant,
límites, concurrencia y disposición por cambio), REQ-ROUTE-009 (misma
resolución para reportes) y REQ-TENANT-004 (sin operaciones cross-tenant).

El clúster es efímero (`initdb`/`pg_ctl` en /tmp/opencode) y se destruye al
terminar el módulo; `p2` y `p2_test` no participan.
"""

from __future__ import annotations

import ast
import asyncio
import json
import stat
from contextlib import aclosing
from dataclasses import dataclass
from pathlib import Path
from typing import Any, AsyncIterator, Iterator
from uuid import uuid4

import psycopg
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.provisioning.grants import apply_tenant_runtime_grants
from app.revision import EXPECTED_TENANT_REVISION
from app.tenancy import (
    TenantAccessDenied,
    TenantEngineCache,
    TenantResolver,
    TenantUnavailable,
)
from tests.helpers.cluster_temporal import pg_tool
from tests.helpers.entorno_aislado import crear_entorno_aislado

pytestmark = pytest.mark.critical

BACKEND_DIR = Path(__file__).resolve().parents[1]
_CONTROL_DB = "dms_ctl_test"
_DB_A = "dms_t_a_test"
_DB_B = "dms_t_b_test"
_ROLE_A = "dms_t14_a_rt"
_ROLE_B = "dms_t14_b_rt"
_SLUG_A = "tenant-a"
_SLUG_B = "tenant-b"
_MARK_A = "T14-A-ONLY"
_MARK_B = "T14-B-ONLY"


@dataclass(frozen=True)
class Principal:
    organization_id: str | None


@dataclass(frozen=True)
class ForgedPrincipal:
    organization_id: str
    tenant: str
    database: str
    connection: str


def _sql(
    url: str,
    query: str,
    params: tuple[Any, ...] = (),
) -> list[tuple[Any, ...]]:
    with psycopg.connect(url, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(query, params)
            if cur.description is not None:
                return cur.fetchall()
            return []


def _write_secrets(path: Path, data: dict[str, str]) -> None:
    path.write_text(json.dumps(data), encoding="utf-8")
    path.chmod(0o600)


def _set_org(
    control_native: str,
    organization_id: str,
    **fields: Any,
) -> None:
    assignments = ", ".join(f"{key} = %s" for key in fields)
    params = tuple(fields.values()) + (organization_id,)
    _sql(
        control_native,
        f"UPDATE organizations SET {assignments}, updated_at = now() "
        "WHERE id = %s",
        params,
    )


def _set_revision(tenant_native: str, revision: str) -> None:
    _sql(
        tenant_native,
        "UPDATE alembic_version SET version_num = %s",
        (revision,),
    )


def _set_state(control_native: str, organization_id: str, state: str) -> None:
    _set_org(control_native, organization_id, state=state)


@pytest.fixture(scope="module")
def entorno_t14(
    tmp_path_factory: pytest.TempPathFactory,
) -> Iterator[dict[str, Any]]:
    if pg_tool("initdb") is None or pg_tool("pg_ctl") is None:
        pytest.skip("binarios de PostgreSQL no disponibles")

    with crear_entorno_aislado() as info:
        for native_key, role in (
            ("tenant_a_native_url", _ROLE_A),
            ("tenant_b_native_url", _ROLE_B),
        ):
            with psycopg.connect(info[native_key], autocommit=True) as conn:
                apply_tenant_runtime_grants(conn, role, "p2admin")

        organization_a = str(uuid4())
        organization_b = str(uuid4())
        with psycopg.connect(
            info["control_native_url"], autocommit=True
        ) as conn:
            for organization_id, slug, database, role in (
                (organization_a, _SLUG_A, _DB_A, _ROLE_A),
                (organization_b, _SLUG_B, _DB_B, _ROLE_B),
            ):
                conn.execute(
                    "INSERT INTO organizations "
                    "(id, slug, display_name, db_name, db_host, db_port, "
                    "runtime_role, state) "
                    "VALUES (%s, %s, %s, %s, %s, 5432, %s, 'ACTIVE')",
                    (
                        organization_id,
                        slug,
                        f"Tenant {slug}",
                        database,
                        info["sock"],
                        role,
                    ),
                )

        secrets_dir = tmp_path_factory.mktemp("t14-secrets")
        secrets_path = secrets_dir / "tenant-secrets.json"
        _write_secrets(
            secrets_path, {_SLUG_A: "secret-a", _SLUG_B: "secret-b"}
        )

        _sql(
            info["tenant_a_native_url"],
            "INSERT INTO secciones (nombre, tipo) VALUES (%s, 'GENERAL')",
            (_MARK_A,),
        )
        _sql(
            info["tenant_b_native_url"],
            "INSERT INTO secciones (nombre, tipo) VALUES (%s, 'GENERAL')",
            (_MARK_B,),
        )

        yield {
            **info,
            "org_a": organization_a,
            "org_b": organization_b,
            "principal_a": Principal(organization_a),
            "principal_b": Principal(organization_b),
            "secrets_path": secrets_path,
        }


@pytest.fixture
async def resolver_factory(
    entorno_t14: dict[str, Any],
) -> AsyncIterator[Any]:
    resources: list[tuple[TenantEngineCache, AsyncEngine]] = []

    def _make(
        *,
        pool_size: int = 5,
        max_overflow: int = 5,
        pool_recycle_seconds: int = 1800,
        pool_timeout_seconds: int = 30,
        max_entries: int = 20,
        global_connection_limit: int = 200,
        secrets_file: Path | None = None,
    ) -> TenantResolver:
        control_engine = create_async_engine(
            entorno_t14["control_url"]
        )
        control_factory = async_sessionmaker(
            control_engine,
            class_=AsyncSession,
            expire_on_commit=False,
        )
        cache = TenantEngineCache(
            max_entries=max_entries,
            pool_size=pool_size,
            max_overflow=max_overflow,
            pool_recycle_seconds=pool_recycle_seconds,
            pool_timeout_seconds=pool_timeout_seconds,
            global_connection_limit=global_connection_limit,
        )
        resolver = TenantResolver(
            control_session_factory=control_factory,
            secrets_file=secrets_file or entorno_t14["secrets_path"],
            cache=cache,
            expected_revision=EXPECTED_TENANT_REVISION,
        )
        resources.append((cache, control_engine))
        return resolver

    yield _make

    for cache, control_engine in resources:
        await cache.dispose_all()
        await control_engine.dispose()


async def _read(
    resolver: TenantResolver,
    principal: Any,
    marker: str,
) -> tuple[str, int]:
    async with aclosing(resolver.tenant_session(principal)) as generator:
        session = await generator.__anext__()
        database = (
            await session.execute(text("SELECT current_database()"))
        ).scalar_one()
        count = (
            await session.execute(
                text("SELECT count(*) FROM secciones WHERE nombre = :name"),
                {"name": marker},
            )
        ).scalar_one()
        return str(database), int(count)


async def test_REQ_ROUTE_002_matriz_fail_closed(
    entorno_t14: dict[str, Any], resolver_factory: Any
) -> None:
    """AC-ROUTE-002.1/004.1/004.2: estados no ACTIVE, mapeo ausente y PA
    se deniegan con 403; no se crea ningún engine ni se cae a otra base."""
    resolver = resolver_factory()
    principal_a = entorno_t14["principal_a"]
    control = entorno_t14["control_native_url"]
    organization_a = entorno_t14["org_a"]

    try:
        for state in (
            "PROVISIONING",
            "PENDING_ADMIN_ACTIVATION",
            "FAILED",
            "SUSPENDED",
        ):
            _set_state(control, organization_a, state)
            with pytest.raises(TenantAccessDenied) as excinfo:
                await resolver.resolve(principal_a)
            assert excinfo.value.status_code == 403
            assert excinfo.value.code == "TENANT_NOT_ACTIVE"
            assert resolver.cache.snapshot() == {}

        _set_state(control, organization_a, "ACTIVE")
        with pytest.raises(TenantAccessDenied) as missing:
            await resolver.resolve(Principal(str(uuid4())))
        assert missing.value.status_code == 403
        assert missing.value.code == "TENANT_NOT_REGISTERED"
        assert resolver.cache.snapshot() == {}

        with pytest.raises(TenantAccessDenied) as pa_denied:
            await resolver.resolve(Principal(None))
        assert pa_denied.value.status_code == 403
        assert pa_denied.value.code == "TENANT_CONTEXT_REQUIRED"
        assert resolver.cache.snapshot() == {}

        database_a, count_a = await _read(
            resolver, principal_a, _MARK_A
        )
        database_b, count_b = await _read(
            resolver, entorno_t14["principal_b"], _MARK_B
        )
        assert (database_a, count_a) == (_DB_A, 1)
        assert (database_b, count_b) == (_DB_B, 1)
    finally:
        _set_state(control, organization_a, "ACTIVE")


async def test_REQ_ROUTE_002_control_caido(
    entorno_t14: dict[str, Any],
) -> None:
    """AC-ROUTE-004.1: control inalcanzable ⇒ 503 y ningún engine de tenant."""
    cache = TenantEngineCache(
        max_entries=1,
        pool_size=1,
        max_overflow=0,
        pool_recycle_seconds=1800,
        pool_timeout_seconds=1,
        global_connection_limit=1,
    )

    def _broken() -> AsyncSession:
        raise RuntimeError("control down")

    resolver = TenantResolver(
        control_session_factory=_broken,
        secrets_file=entorno_t14["secrets_path"],
        cache=cache,
        expected_revision=EXPECTED_TENANT_REVISION,
    )
    try:
        with pytest.raises(TenantUnavailable) as excinfo:
            await resolver.resolve(entorno_t14["principal_a"])
        assert excinfo.value.status_code == 503
        assert excinfo.value.code == "TENANT_CONTROL_UNAVAILABLE"
        assert cache.snapshot() == {}
    finally:
        await cache.dispose_all()


async def test_REQ_ROUTE_002_tenant_inalcanzable_revision_y_secreto(
    entorno_t14: dict[str, Any], resolver_factory: Any, tmp_path: Path
) -> None:
    """AC-ROUTE-002.1: base inalcanzable, revisión inesperada o secreto
    ausente ⇒ 503 seguro, sin caer a otra base."""
    resolver = resolver_factory()
    principal_a = entorno_t14["principal_a"]
    control = entorno_t14["control_native_url"]
    tenant_a_native = entorno_t14["tenant_a_native_url"]
    organization_a = entorno_t14["org_a"]
    sock = entorno_t14["sock"]

    try:
        _set_org(control, organization_a, db_host="/noexiste")
        with pytest.raises(TenantUnavailable) as unreachable:
            await _read(resolver, principal_a, _MARK_A)
        assert unreachable.value.status_code == 503
        assert unreachable.value.code == "TENANT_UNAVAILABLE"
        assert resolver.cache.snapshot() == {}
        _set_org(control, organization_a, db_host=sock)

        _set_revision(tenant_a_native, "9999_desconocida")
        with pytest.raises(TenantUnavailable) as mismatch:
            await _read(resolver, principal_a, _MARK_A)
        assert mismatch.value.status_code == 503
        assert mismatch.value.code == "TENANT_SCHEMA_MISMATCH"
        assert resolver.cache.snapshot() == {}
        _set_revision(tenant_a_native, EXPECTED_TENANT_REVISION)

        missing_secret = tmp_path / "missing.json"
        _write_secrets(missing_secret, {_SLUG_B: "secret-b"})
        resolver_sin_secreto = resolver_factory(
            secrets_file=missing_secret
        )
        with pytest.raises(TenantUnavailable) as no_secret:
            await _read(resolver_sin_secreto, principal_a, _MARK_A)
        assert no_secret.value.status_code == 503
        assert no_secret.value.code == "TENANT_CREDENTIALS_UNAVAILABLE"
        assert resolver_sin_secreto.cache.snapshot() == {}

        insecure = tmp_path / "insecure.json"
        insecure.write_text(
            json.dumps({_SLUG_A: "secret-a"}), encoding="utf-8"
        )
        insecure.chmod(stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP)
        resolver_inseguro = resolver_factory(secrets_file=insecure)
        with pytest.raises(TenantUnavailable) as bad_mode:
            await _read(resolver_inseguro, principal_a, _MARK_A)
        assert bad_mode.value.code == "TENANT_CREDENTIALS_UNAVAILABLE"

        database_a, count_a = await _read(
            resolver, principal_a, _MARK_A
        )
        assert (database_a, count_a) == (_DB_A, 1)
    finally:
        _set_org(control, organization_a, db_host=sock)
        _set_revision(tenant_a_native, EXPECTED_TENANT_REVISION)


async def test_REQ_ROUTE_001_selectores_forjados_ignorados(
    entorno_t14: dict[str, Any], resolver_factory: Any
) -> None:
    """AC-ROUTE-001.1: atributos forjados de tenant/base no seleccionan B;
    solo organization_id del principal decide."""
    resolver = resolver_factory()
    forged_a = ForgedPrincipal(
        organization_id=entorno_t14["org_a"],
        tenant=_SLUG_B,
        database=_DB_B,
        connection="postgresql://forged",
    )
    forged_b = ForgedPrincipal(
        organization_id=entorno_t14["org_b"],
        tenant=_SLUG_A,
        database=_DB_A,
        connection="postgresql://forged",
    )

    database_a, count_a = await _read(resolver, forged_a, _MARK_A)
    database_b, count_b = await _read(resolver, forged_b, _MARK_B)
    assert (database_a, count_a) == (_DB_A, 1)
    assert (database_b, count_b) == (_DB_B, 1)
    assert await _read(resolver, forged_a, _MARK_B) == (_DB_A, 0)
    assert await _read(resolver, forged_b, _MARK_A) == (_DB_B, 0)


async def test_REQ_ROUTE_003_concurrente_y_reuso_secuencial(
    entorno_t14: dict[str, Any], resolver_factory: Any
) -> None:
    """AC-ROUTE-003.1/.2: A y B concurrentes no comparten contexto; el
    reuso secuencial del pool conserva la base correcta."""
    resolver = resolver_factory()
    principal_a = entorno_t14["principal_a"]
    principal_b = entorno_t14["principal_b"]

    async def _task(index: int) -> tuple[str, int]:
        if index % 2 == 0:
            return await _read(resolver, principal_a, _MARK_A)
        return await _read(resolver, principal_b, _MARK_B)

    results = await asyncio.gather(*(_task(i) for i in range(20)))
    for index, result in enumerate(results):
        if index % 2 == 0:
            assert result == (_DB_A, 1)
        else:
            assert result == (_DB_B, 1)

    assert await _read(resolver, principal_a, _MARK_A) == (_DB_A, 1)
    assert await _read(resolver, principal_b, _MARK_B) == (_DB_B, 1)
    snapshot = resolver.cache.snapshot()
    assert set(snapshot) == {
        entorno_t14["org_a"],
        entorno_t14["org_b"],
    }
    assert len(set(snapshot.values())) == 2


async def test_REQ_ROUTE_007_estado_credencial_y_ubicacion_invalidan_cache(
    entorno_t14: dict[str, Any], resolver_factory: Any, tmp_path: Path
) -> None:
    """AC-ROUTE-007.1: cambiar estado, secreto o ubicación desecha el engine
    anterior y un tenant SUSPENDED deja de enrutar."""
    resolver = resolver_factory()
    principal_a = entorno_t14["principal_a"]
    control = entorno_t14["control_native_url"]
    organization_a = entorno_t14["org_a"]
    sock = entorno_t14["sock"]

    try:
        context_1 = await resolver.resolve(principal_a)
        engine_1 = id(context_1.engine)
        assert resolver.cache.snapshot()[organization_a] == engine_1

        _set_state(control, organization_a, "SUSPENDED")
        with pytest.raises(TenantAccessDenied):
            await resolver.resolve(principal_a)
        assert organization_a not in resolver.cache.snapshot()
        assert resolver.cache.disposed_count >= 1

        _set_state(control, organization_a, "ACTIVE")
        context_2 = await resolver.resolve(principal_a)
        engine_2 = id(context_2.engine)
        assert engine_2 != engine_1

        rotating = tmp_path / "rotating.json"
        _write_secrets(
            rotating, {_SLUG_A: "secret-a", _SLUG_B: "secret-b"}
        )
        resolver_rotated = resolver_factory(secrets_file=rotating)
        context_3 = await resolver_rotated.resolve(principal_a)
        engine_3 = id(context_3.engine)
        assert engine_3 != engine_2
        _write_secrets(
            rotating,
            {_SLUG_A: "secret-a-rotated", _SLUG_B: "secret-b"},
        )
        context_3b = await resolver_rotated.resolve(principal_a)
        assert id(context_3b.engine) != engine_3
        assert resolver_rotated.cache.disposed_count >= 1
        context_3c = await resolver_rotated.resolve(principal_a)
        assert id(context_3c.engine) == id(context_3b.engine)

        resolver_location = resolver_factory()
        context_4 = await resolver_location.resolve(principal_a)
        engine_4 = id(context_4.engine)
        _set_org(control, organization_a, db_host="/noexiste")
        context_5 = await resolver_location.resolve(principal_a)
        assert id(context_5.engine) != engine_4
        assert resolver_location.cache.disposed_count >= 1
    finally:
        _set_org(control, organization_a, db_host=sock)
        _set_state(control, organization_a, "ACTIVE")


async def test_REQ_ROUTE_010_limites_por_tenant_y_globales(
    entorno_t14: dict[str, Any], resolver_factory: Any
) -> None:
    """AC-ROUTE-010.1: el pool por tenant respeta su límite, A agotado no
    usa el pool de B y el límite global se deriva de la configuración."""
    resolver = resolver_factory(
        pool_size=1,
        max_overflow=0,
        pool_timeout_seconds=1,
        max_entries=2,
        global_connection_limit=2,
    )
    principal_a = entorno_t14["principal_a"]
    principal_b = entorno_t14["principal_b"]
    assert resolver.cache.per_tenant_limit == 1
    assert resolver.cache.global_connection_limit == 2
    assert resolver.cache.max_entries == 2

    async with aclosing(
        resolver.tenant_session(principal_a)
    ) as generator_a:
        session_a = await generator_a.__anext__()
        await session_a.execute(text("SELECT 1"))

        with pytest.raises(TenantUnavailable) as exhausted:
            async with aclosing(
                resolver.tenant_session(principal_a)
            ) as generator_a2:
                await generator_a2.__anext__()
        assert exhausted.value.code == "TENANT_UNAVAILABLE"

        assert await _read(resolver, principal_b, _MARK_B) == (
            _DB_B,
            1,
        )

    assert await _read(resolver, principal_a, _MARK_A) == (_DB_A, 1)


async def test_REQ_TENANT_004_y_ROUTE_009_aislamiento_operativo(
    entorno_t14: dict[str, Any], resolver_factory: Any
) -> None:
    """AC-TENANT-004.1 / AC-ROUTE-009.1: un movimiento y un enlace de
    reporte de B no son visibles ni accesibles desde la sesión de A."""
    seed_b = entorno_t14["seed"][_DB_B]
    with psycopg.connect(
        entorno_t14["tenant_b_native_url"], autocommit=True
    ) as conn:
        movement = conn.execute(
            "INSERT INTO movimientos_cabecera "
            "(tipo_movimiento, estado, usuario, origen_almacen_id, "
            "destino_equipo_id) "
            "VALUES ('TEAMS', 'BORRADOR', 't14-b', %s, %s) "
            "RETURNING id",
            (seed_b["almacen_id"], seed_b["equipo_id"]),
        ).fetchone()
        assert movement is not None
        conn.execute(
            "INSERT INTO actas_reportes (tipo, movimiento_id, snapshot) "
            "VALUES ('ENTREGA', %s, %s::jsonb)",
            (movement[0], json.dumps({"marker": "T14-B-REPORT"})),
        )

    resolver = resolver_factory()
    principal_a = entorno_t14["principal_a"]
    principal_b = entorno_t14["principal_b"]

    async with aclosing(
        resolver.tenant_session(principal_a)
    ) as generator_a:
        session_a = await generator_a.__anext__()
        move_a = (
            await session_a.execute(
                text(
                    "SELECT count(*) FROM movimientos_cabecera "
                    "WHERE usuario = 't14-b'"
                )
            )
        ).scalar_one()
        report_a = (
            await session_a.execute(
                text(
                    "SELECT count(*) FROM actas_reportes "
                    "WHERE snapshot->>'marker' = 'T14-B-REPORT'"
                )
            )
        ).scalar_one()
        assert int(move_a) == 0
        assert int(report_a) == 0

    async with aclosing(
        resolver.tenant_session(principal_b)
    ) as generator_b:
        session_b = await generator_b.__anext__()
        move_b = (
            await session_b.execute(
                text(
                    "SELECT count(*) FROM movimientos_cabecera "
                    "WHERE usuario = 't14-b'"
                )
            )
        ).scalar_one()
        report_b = (
            await session_b.execute(
                text(
                    "SELECT count(*) FROM actas_reportes "
                    "WHERE snapshot->>'marker' = 'T14-B-REPORT'"
                )
            )
        ).scalar_one()
        assert int(move_b) == 1
        assert int(report_b) == 1


def test_REQ_ROUTE_002_static_sin_engine_por_defecto() -> None:
    """El engine/SessionLocal operativo de `app.db` solo vive en `db.py`.

    Se inspeccionan importaciones y accesos `app.db.SessionLocal/engine`;
    el engine propio de `app.control` no es el engine operativo por defecto.
    """
    excluded = (BACKEND_DIR / "app" / "db.py").resolve()
    offenders: list[str] = []
    for path in (BACKEND_DIR / "app").rglob("*.py"):
        resolved = path.resolve()
        if resolved == excluded:
            continue
        tree = ast.parse(resolved.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                if node.module == "app.db":
                    names = {alias.name for alias in node.names}
                    if names & {"SessionLocal", "engine"}:
                        offenders.append(str(resolved))
            elif isinstance(node, ast.Attribute):
                if (
                    isinstance(node.value, ast.Attribute)
                    and isinstance(node.value.value, ast.Name)
                    and node.value.value.id == "app"
                    and node.value.attr == "db"
                    and node.attr in {"SessionLocal", "engine"}
                ):
                    offenders.append(str(resolved))
    assert offenders == []
