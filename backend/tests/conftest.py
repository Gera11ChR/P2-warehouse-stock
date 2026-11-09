"""QA bootstrap: disposable T6 databases and real S01 authentication.

The parent conftest initializes a private cluster before app imports.
Direct sessions arrange/assert business data as owner; HTTP always uses
separate runtime roles through the genuine principal and tenant resolver.
"""

import os
import pytest
from tests.helpers.suite_database import suite_environment

_SUITE = suite_environment()
ADMIN_DB_URL = _SUITE["admin_url"]
TEST_DB_URL = _SUITE["legacy_url"]

os.environ["P2_ENV"] = "development"
os.environ["ALLOWED_ORIGINS"] = (
    "http://localhost:5173,http://127.0.0.1:5173"
)
os.environ["P2_DATABASE_URL"] = TEST_DB_URL

ACTOR_QA = "qa"
ACTOR_SIN_SCOPE = "intruso"

SECCIONES_SEMILLA = [
    ("Inventario General", "GENERAL"),
]

# Siembra de U.M. maestras (0014): idéntica al seed de la migración. Tras el
# TRUNCATE del fixture, las 10 unidades deben restaurarse para que cualquier
# alta/modificación de material siga validando contra SUPPORTED_UNITS.
UMS_SEMILLA = [
    "PZ",
    "LT",
    "CARRETE (1 KM)",
    "METRO (M)",
    "CARRETE (5 KM)",
    "BOLSA (500 PZ)",
    "PAQUETE (100 PZ)",
    "ROLLO",
    "EQUIPO",
    "UNIDAD",
]

TABLAS_DOMINIO = [
    "actas_reportes",
    "actividades_reportes",
    "operaciones_idempotencia",
    "seguimiento_items",
    "seguimientos",
    "equipo_material_config",
    "referencia_materiales",
    "ums",
    "inventario_equipos",
    "inventario_almacen",
    "inventario_fibra",
    "movimientos_detalle",
    "movimientos_cabecera",
    "equipos_integrantes",
    "equipos",
    "auditoria_eventos",
    "catalogo_materiales",
    "categorias",
    "actor_almacen_scopes",
    "administradores",
]


@pytest.fixture(autouse=True)
async def clean_db():
    """Aislamiento determinista por test: truncado de dominio + resiembra."""
    from sqlalchemy import text

    from app.db import SessionLocal

    async with SessionLocal() as session:
        async with session.begin():
            await session.execute(
                text(
                    "TRUNCATE TABLE "
                    + ", ".join(TABLAS_DOMINIO)
                    + " RESTART IDENTITY CASCADE"
                )
            )
            for nombre, tipo in SECCIONES_SEMILLA:
                await session.execute(
                    text(
                        "INSERT INTO secciones (nombre, tipo) "
                        "VALUES (:n, :t) ON CONFLICT (nombre) DO NOTHING"
                    ),
                    {"n": nombre, "t": tipo},
                )
            for nombre in UMS_SEMILLA:
                await session.execute(
                    text(
                        "INSERT INTO ums (nombre) VALUES (:n) "
                        "ON CONFLICT (nombre) DO NOTHING"
                    ),
                    {"n": nombre},
                )
    yield


@pytest.fixture
async def session():
    """Sesión SQLAlchemy directa para aserciones profundas (vista sparse,
    auditoría y tablas sin endpoint de escritura)."""
    from app.db import SessionLocal

    async with SessionLocal() as s:
        yield s


@pytest.fixture
async def client(client_factory):
    """Regular SZ account: initial permissions only, no automatic grants."""
    c = client_factory(ACTOR_QA)
    await c.authenticate()
    yield c


@pytest.fixture
async def client_sin_scope(client_factory):
    """Real SZ identity, no configurable grants and no assigned Units."""
    c = client_factory(ACTOR_SIN_SCOPE)
    await c.authenticate()
    yield c


@pytest.fixture
async def client_admin(client_factory):
    """Real OA in the control DB; legacy administradores never authorizes."""
    admin = client_factory("admin-qa")
    await admin.authenticate()
    yield admin


@pytest.fixture
async def auth_context(clean_db, tmp_path):
    from tests.helpers.authenticated import AuthContext

    async with AuthContext(_SUITE, tmp_path) as context:
        yield context


@pytest.fixture
async def client_factory(auth_context):
    """Synchronous client constructor; first request performs real login."""
    from tests.helpers.authenticated import AuthenticatedClient

    clients = []

    def make(actor: str = ACTOR_QA, **kwargs):
        client = AuthenticatedClient(auth_context, actor, **kwargs)
        clients.append(client)
        return client

    try:
        yield make
    finally:
        for client in clients:
            await client.aclose()


@pytest.fixture
def tenant_access_spy(monkeypatch):
    """Observe the real operational session boundary, without replacing it."""
    from types import SimpleNamespace
    from app.tenancy.resolver import TenantResolver

    spy = SimpleNamespace(checkouts=0)
    original = TenantResolver.tenant_session

    async def observed(resolver, principal):
        spy.checkouts += 1
        async for session in original(resolver, principal):
            yield session

    monkeypatch.setattr(TenantResolver, "tenant_session", observed)
    return spy


@pytest.fixture(scope="session")
def entorno_aislado():
    """Entorno T6 (REQ-ISO-001): clúster temporal con plantillas migradas
    una vez y clones `dms_ctl_test`/`dms_t_a_test`/`dms_t_b_test`.
    Nunca usa `p2` ni `p2_test`; se destruye al terminar la sesión."""
    from tests.helpers.cluster_temporal import pg_tool
    from tests.helpers.entorno_aislado import crear_entorno_aislado

    if pg_tool("initdb") is None or pg_tool("pg_ctl") is None:
        pytest.skip("binarios de PostgreSQL no disponibles")
    with crear_entorno_aislado() as info:
        yield info


@pytest.fixture(scope="session")
def _control_sm(entorno_aislado):
    from app.control.engine import crear_sessionmaker

    return crear_sessionmaker(entorno_aislado["control_url"])


@pytest.fixture(scope="session")
def _tenant_a_sm(entorno_aislado):
    from app.control.engine import crear_sessionmaker

    return crear_sessionmaker(entorno_aislado["tenant_a_url"])


@pytest.fixture(scope="session")
def _tenant_b_sm(entorno_aislado):
    from app.control.engine import crear_sessionmaker

    return crear_sessionmaker(entorno_aislado["tenant_b_url"])


@pytest.fixture
async def control_session(_control_sm):
    async with _control_sm() as session:
        yield session


@pytest.fixture
async def tenant_a_session(_tenant_a_sm):
    async with _tenant_a_sm() as session:
        yield session


@pytest.fixture
async def tenant_b_session(_tenant_b_sm):
    async with _tenant_b_sm() as session:
        yield session
