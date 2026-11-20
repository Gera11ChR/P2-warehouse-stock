"""Runner de solicitudes de aprovisionamiento del panel (T19).

Ejecuta con una conexión privilegiada las solicitudes que el panel de
plataforma insertó en `provisioning_requests`, invocando el mismo servicio
compartido que el CLI (`provision_tenant`). El proceso web nunca ejecuta
este runner ni posee credenciales de aprovisionamiento.

Cada solicitud se reclama de forma atómica con `FOR UPDATE SKIP LOCKED`,
se marca `RUNNING`, se ejecuta el servicio y se registra `COMPLETED` o
`FAILED` con un resultado saneado. El runner es reintentable: solo toma
solicitudes `PENDING`; el servicio de aprovisionamiento es idempotente por
slug y conserva las bases parciales sin emitir comandos destructivos.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Mapping
from uuid import uuid4

import psycopg
from sqlalchemy.engine import make_url

from app.config import CONTROL_DATABASE_URL
from app.control.audit import SecurityEventKind, write_security_event_sync
from app.provisioning.service import (
    DEFAULT_CONTROL_RUNTIME_ROLE,
    ProvisioningError,
    TenantProvisioningRequest,
    TenantProvisioningResult,
    provision_tenant,
)

STATUS_PENDING = "PENDING"
STATUS_RUNNING = "RUNNING"
STATUS_COMPLETED = "COMPLETED"
STATUS_FAILED = "FAILED"

_CONNECTION_RE = re.compile(
    r"postgres(?:ql)?(?:\+psycopg)?://[^\s'\"]+"
)


class RunnerError(RuntimeError):
    """Error de configuración o de lectura del runner."""


@dataclass(frozen=True)
class RunnerOutcome:
    request_id: str
    slug: str
    status: str
    organization_id: str | None = None
    error: str | None = None


@dataclass(frozen=True)
class RunnerReport:
    outcomes: tuple[RunnerOutcome, ...]

    @property
    def has_failures(self) -> bool:
        return any(
            outcome.status == STATUS_FAILED for outcome in self.outcomes
        )


def _native_url(url: str) -> str:
    return (
        make_url(url)
        .set(drivername="postgresql")
        .render_as_string(hide_password=False)
    )


def _safe_error(exc: BaseException) -> str:
    return _CONNECTION_RE.sub(
        "postgresql://[REDACTED]", str(exc)
    )[:500]


def _claim_next(
    control_native: str,
) -> Mapping[str, Any] | None:
    with psycopg.connect(control_native) as conn:
        with conn.transaction():
            row = conn.execute(
                "SELECT id::text, slug, display_name, first_oa_login, "
                "first_oa_name, requested_by FROM provisioning_requests "
                "WHERE status = 'PENDING' "
                "ORDER BY created_at, id "
                "FOR UPDATE SKIP LOCKED LIMIT 1"
            ).fetchone()
            if row is None:
                return None
            claimed = {
                "id": str(row[0]),
                "slug": str(row[1]),
                "display_name": str(row[2]),
                "first_oa_login": str(row[3]),
                "first_oa_name": str(row[4]),
                "requested_by": str(row[5]),
            }
            conn.execute(
                "UPDATE provisioning_requests SET status = 'RUNNING', "
                "updated_at = now() WHERE id = %s",
                (claimed["id"],),
            )
            return claimed


def _finish_request(
    control_native: str,
    *,
    request_id: str,
    actor: str,
    slug: str,
    status: str,
    result: Mapping[str, Any],
    organization_id: str | None,
    outcome: str,
) -> None:
    with psycopg.connect(control_native) as conn:
        with conn.transaction():
            conn.execute(
                "UPDATE provisioning_requests SET status = %s, "
                "result = %s, updated_at = now() WHERE id = %s",
                (status, json.dumps(dict(result), ensure_ascii=False), request_id),
            )
            write_security_event_sync(
                conn,
                event=SecurityEventKind.PROVISIONING,
                actor=actor,
                result=outcome,
                organization_id=organization_id,
                target=slug,
                details={
                    "action": "runner",
                    "request_id": request_id,
                    "status": status,
                },
            )


def _completed_result(
    result: TenantProvisioningResult,
) -> dict[str, Any]:
    return {
        "organization_id": result.organization_id,
        "slug": result.slug,
        "state": result.state,
        "database": result.database,
        "revision": result.revision,
        "first_oa_login": result.first_oa_login,
    }


def run_pending_requests(
    *,
    admin_url: str,
    control_url: str | None = None,
    control_runtime_role: str | None = DEFAULT_CONTROL_RUNTIME_ROLE,
    operator: str = "provisioning-runner",
    limit: int = 10,
    correlation_id: str | None = None,
) -> RunnerReport:
    """Ejecuta solicitudes PENDING con el servicio compartido del CLI.

    ``admin_url`` es una conexión privilegiada suministrada por el
    operador; este runner no debe exponerse desde el proceso web.
    """
    if limit < 1:
        raise RunnerError("limit debe ser mayor que cero")
    control_target = control_url or CONTROL_DATABASE_URL
    control_native = _native_url(control_target)
    base_correlation = correlation_id or uuid4().hex
    outcomes: list[RunnerOutcome] = []

    while len(outcomes) < limit:
        claimed = _claim_next(control_native)
        if claimed is None:
            break
        request_id = claimed["id"]
        slug = claimed["slug"]
        request = TenantProvisioningRequest(
            slug=slug,
            display_name=claimed["display_name"],
            first_oa_login=claimed["first_oa_login"],
            first_oa_name=claimed["first_oa_name"],
            requested_by=claimed["requested_by"],
        )
        correlation = f"{base_correlation}:{request_id}"
        try:
            result = provision_tenant(
                request,
                admin_url=admin_url,
                control_url=control_target,
                control_runtime_role=control_runtime_role,
                correlation_id=correlation,
            )
        except ProvisioningError as exc:
            error = _safe_error(exc)
            _finish_request(
                control_native,
                request_id=request_id,
                actor=operator,
                slug=slug,
                status=STATUS_FAILED,
                result={"step": exc.step, "error": error},
                organization_id=exc.organization_id,
                outcome="failed",
            )
            outcomes.append(
                RunnerOutcome(
                    request_id=request_id,
                    slug=slug,
                    status=STATUS_FAILED,
                    organization_id=exc.organization_id,
                    error=error,
                )
            )
        except Exception as exc:
            error = _safe_error(exc)
            _finish_request(
                control_native,
                request_id=request_id,
                actor=operator,
                slug=slug,
                status=STATUS_FAILED,
                result={
                    "error_type": type(exc).__name__,
                    "error": error,
                },
                organization_id=None,
                outcome="failed",
            )
            outcomes.append(
                RunnerOutcome(
                    request_id=request_id,
                    slug=slug,
                    status=STATUS_FAILED,
                    error=error,
                )
            )
        else:
            payload = _completed_result(result)
            _finish_request(
                control_native,
                request_id=request_id,
                actor=operator,
                slug=slug,
                status=STATUS_COMPLETED,
                result=payload,
                organization_id=result.organization_id,
                outcome="success",
            )
            outcomes.append(
                RunnerOutcome(
                    request_id=request_id,
                    slug=slug,
                    status=STATUS_COMPLETED,
                    organization_id=result.organization_id,
                )
            )

    return RunnerReport(outcomes=tuple(outcomes))
