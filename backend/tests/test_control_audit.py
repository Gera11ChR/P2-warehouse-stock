"""Capa de acceso al control y escritor central de auditoría — REQ-RBAC-009.

Pruebas sobre un clúster PostgreSQL temporal aislado (helpers/
cluster_temporal.py): el escritor `write_security_event` registra una fila
por cada tipo de evento (autenticación, MFA, sesión, identidad, permisos,
provisionamiento, denegación, organización) con actor, organización,
objetivo, resultado e id de correlación; los fallos de escritura se
propagan (no se tragan); los detalles sensibles se redactan y nunca llegan
a filas ni logs; la telemetría adjunta la organización resuelta y el id de
correlación.
"""

import os
import subprocess
import sys
from pathlib import Path
from typing import Iterator
from uuid import uuid4

import pytest
import psycopg
from sqlalchemy import text

from app.control.audit import (
    REDACTED,
    SecurityEventKind,
    write_security_event,
)
from app.control.engine import crear_sessionmaker
from app.control.queries import count_events, list_events
from app.telemetry import (
    current_organization_id,
    emit_log,
    set_organization_id,
    set_trace_id,
)
from tests.helpers.cluster_temporal import cluster_temporal, pg_tool

BACKEND_DIR = Path(__file__).resolve().parents[1]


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

        yield {
            "admin_url": admin_url,
            "ctl_url": (
                f"postgresql+psycopg://p2admin@/dms_ctl_test?host={sock}"
            ),
        }


@pytest.fixture(scope="module")
def control_head(cluster: dict[str, str]) -> None:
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
            "ALLOWED_ORIGINS": (
                "http://localhost:5173,http://127.0.0.1:5173"
            ),
            "P2_CONTROL_DATABASE_URL": cluster["ctl_url"],
            "P2_DATABASE_URL": cluster["ctl_url"],
        }
    )
    r = subprocess.run(
        [
            sys.executable,
            "-m",
            "alembic",
            "-c",
            "alembic_control.ini",
            "upgrade",
            "head",
        ],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stderr[-2000:]


async def test_REQ_RBAC_009_cada_tipo_de_evento_escribe_una_fila(
    cluster: dict[str, str], control_head: None
) -> None:
    sessionmaker = crear_sessionmaker(cluster["ctl_url"])
    async with sessionmaker() as session:
        async with session.begin():
            for tipo in SecurityEventKind:
                await write_security_event(
                    session,
                    event=tipo,
                    actor="qa",
                    result="ok",
                    organization_id=str(uuid4()),
                    target=f"objetivo-{tipo.value}",
                    details={"paso": tipo.value},
                    correlation_id=f"corr-{tipo.value}",
                )

    async with sessionmaker() as session:
        assert await count_events(session, actor="qa") == len(
            SecurityEventKind
        )
        for tipo in SecurityEventKind:
            fila = await session.execute(
                text(
                    "SELECT actor, event, result, target, correlation_id "
                    "FROM security_audit WHERE event = :evento"
                ),
                {"evento": tipo.value},
            )
            assert fila.fetchone() == (
                "qa",
                tipo.value,
                "ok",
                f"objetivo-{tipo.value}",
                f"corr-{tipo.value}",
            )
        assert len(await list_events(session, actor="qa")) == len(
            SecurityEventKind
        )


async def test_REQ_RBAC_009_correlacion_por_defecto_desde_trace(
    cluster: dict[str, str], control_head: None
) -> None:
    set_trace_id("trace-default-123")
    sessionmaker = crear_sessionmaker(cluster["ctl_url"])
    try:
        async with sessionmaker() as session:
            async with session.begin():
                await write_security_event(
                    session,
                    event=SecurityEventKind.DENIAL,
                    actor="qa-trace",
                    result="denied",
                )
        async with sessionmaker() as session:
            fila = await session.execute(
                text(
                    "SELECT correlation_id FROM security_audit "
                    "WHERE actor = 'qa-trace'"
                )
            )
            assert fila.fetchone() == ("trace-default-123",)
    finally:
        set_trace_id(None)


async def test_REQ_RBAC_009_tipo_de_evento_desconocido_rechazado(
    cluster: dict[str, str], control_head: None
) -> None:
    sessionmaker = crear_sessionmaker(cluster["ctl_url"])
    async with sessionmaker() as session:
        with pytest.raises(ValueError, match="desconocido"):
            await write_security_event(
                session, event="inventado", actor="qa", result="ok"
            )


async def test_REQ_RBAC_009_fallo_de_escritura_se_propaga(
    cluster: dict[str, str],
    control_head: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sessionmaker = crear_sessionmaker(cluster["ctl_url"])
    async with sessionmaker() as session:
        async def _flush_fallido() -> None:
            raise RuntimeError("escritura de auditoría rota")

        monkeypatch.setattr(session, "flush", _flush_fallido)
        with pytest.raises(RuntimeError, match="auditoría rota"):
            await write_security_event(
                session,
                event=SecurityEventKind.PERMISSION,
                actor="qa-fallo",
                result="denied",
            )

    async with sessionmaker() as session:
        assert await count_events(session, actor="qa-fallo") == 0


async def test_REQ_RBAC_009_sin_secretos_en_filas_ni_logs(
    cluster: dict[str, str],
    control_head: None,
    caplog: pytest.LogCaptureFixture,
) -> None:
    secreto = "s3cr3to-que-no-debe-persistir"
    sessionmaker = crear_sessionmaker(cluster["ctl_url"])
    with caplog.at_level("INFO", logger="p2.inventory"):
        async with sessionmaker() as session:
            async with session.begin():
                await write_security_event(
                    session,
                    event=SecurityEventKind.AUTHENTICATION,
                    actor="qa-secreto",
                    result="denied",
                    details={
                        "password": secreto,
                        "totp_secret": "T0TP-S3CR3T",
                        "api_key": "K3Y-42",
                        "nota": "visible",
                        "anidado": {"token": "tok-9"},
                    },
                )

    async with sessionmaker() as session:
        fila = await session.execute(
            text(
                "SELECT details::text FROM security_audit "
                "WHERE actor = 'qa-secreto'"
            )
        )
        crudo = str(fila.scalar_one())
    assert secreto not in crudo
    assert "T0TP-S3CR3T" not in crudo
    assert "K3Y-42" not in crudo
    assert "tok-9" not in crudo
    assert crudo.count(REDACTED) == 4
    assert "visible" in crudo
    assert secreto not in caplog.text


async def test_REQ_RBAC_009_telemetria_adjunta_organizacion_y_correlacion(
    caplog: pytest.LogCaptureFixture,
) -> None:
    set_organization_id("org-telemetria-1")
    set_trace_id("trace-telemetria-1")
    try:
        with caplog.at_level("INFO", logger="p2.inventory"):
            emit_log("CONTROL_EVENTO_TELEMETRIA", campo="valor")
        registro = next(
            r
            for r in caplog.records
            if r.getMessage() == "CONTROL_EVENTO_TELEMETRIA"
        )
        assert getattr(registro, "trace_id", None) == "trace-telemetria-1"
        assert (
            getattr(registro, "organization_id", None)
            == "org-telemetria-1"
        )
        assert current_organization_id() == "org-telemetria-1"
    finally:
        set_organization_id(None)
        set_trace_id(None)
