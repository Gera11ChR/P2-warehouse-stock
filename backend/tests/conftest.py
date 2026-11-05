"""Bootstrap de la suite de QA — DMS - TELECOM.

Estrategia de aislamiento (FASE 5, decisión D3): TRUNCATE + resiembra.
La suite opera EXCLUSIVAMENTE sobre la base de datos `p2_test`; la BD de
desarrollo `p2` jamás es tocada. El esquema se migra con `alembic upgrade
head` (cadena completa 0001 -> 0027, idéntica a producción).

Regla crítica: P2_DATABASE_URL se fija ANTES de importar `app.*`
(app.config lee la variable en tiempo de importación).
"""

import os
import subprocess
import sys
from pathlib import Path

import psycopg
import pytest
from sqlalchemy.engine import make_url

BACKEND_DIR = Path(__file__).resolve().parents[1]

ADMIN_DB_URL = os.environ.get(
    "P2_ADMIN_DATABASE_URL", "postgresql://p2admin@127.0.0.1:5432/p2"
)
TEST_DB_URL = os.environ.get(
    "P2_TEST_DATABASE_URL",
    "postgresql+psycopg://p2admin@127.0.0.1:5432/p2_test",
)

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


def _ensure_test_database() -> None:
    with psycopg.connect(ADMIN_DB_URL, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_database WHERE datname = 'p2_test'")
            if cur.fetchone() is None:
                cur.execute("CREATE DATABASE p2_test")
    # Construcción correcta de la URL de p2_test (sin .replace, que corrompe
    # URLs cuyo usuario empieza por "p2", p.ej. p2admin -> p2_testadmin).
    test_db_url = make_url(ADMIN_DB_URL).set(
        database="p2_test"
    ).render_as_string(hide_password=False)
    with psycopg.connect(test_db_url, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute("GRANT ALL ON SCHEMA public TO p2admin")
            cur.execute("GRANT ALL ON DATABASE p2_test TO p2admin")


def pytest_configure(config: object) -> None:
    os.environ["P2_DATABASE_URL"] = TEST_DB_URL
    _ensure_test_database()
    env = {**os.environ, "P2_DATABASE_URL": TEST_DB_URL}
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"alembic upgrade head falló sobre p2_test:\n{result.stderr}"
        )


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
            await session.execute(
                text(
                    "INSERT INTO actor_almacen_scopes (actor_id, almacen_id) "
                    "VALUES (:a, 1)"
                ),
                {"a": ACTOR_QA},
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
async def client():
    """Cliente HTTP ASGI autenticado como actor `qa` (scope: almacén 1)."""
    from httpx import ASGITransport, AsyncClient

    from app.main import app

    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport,
        base_url="http://test",
        headers={"X-Actor": ACTOR_QA},
    ) as c:
        yield c


@pytest.fixture
async def client_sin_scope():
    """Cliente con actor SIN filas de scope (casos 403)."""
    from httpx import ASGITransport, AsyncClient

    from app.main import app

    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport,
        base_url="http://test",
        headers={"X-Actor": ACTOR_SIN_SCOPE},
    ) as c:
        yield c


@pytest.fixture
async def client_admin(session, client_factory):
    """Cliente autenticado como administrador (tabla `administradores`):
    pase directo en operaciones administrativas del catálogo (SEC-001)."""
    from sqlalchemy import text

    await session.execute(
        text(
            "INSERT INTO administradores (actor_id) VALUES ('admin-qa') "
            "ON CONFLICT (actor_id) DO NOTHING"
        )
    )
    await session.commit()
    admin = client_factory("admin-qa")
    try:
        yield admin
    finally:
        await admin.aclose()


@pytest.fixture
def client_factory():
    """Fábrica de clientes independientes (tests de concurrencia)."""
    from httpx import ASGITransport, AsyncClient

    from app.main import app

    def make(actor: str = ACTOR_QA) -> AsyncClient:
        return AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
            headers={"X-Actor": actor},
        )

    return make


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
