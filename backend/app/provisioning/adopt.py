"""Adopción del `p2` legado como Tenant #1 y reconciliación de actores (T24).

Implementa los pasos del plan §3.8 que el propietario ha autorizado:
registro del tenant, migración 0031 (aditiva) por el runner existente,
rutina única de grants del rol runtime, verificación de metadatos y
reconciliación de actores históricos (REQ-MIGR-007, REQ-TENANT-006,
REQ-MIGR-009).

Reglas de la política de reconciliación aprobada por el propietario:

* los identificadores históricos se conservan EXACTOS (sin normalizar
  mayúsculas, acentos ni espacios) y nunca se reescriben; el ledger
  `auditoria_eventos` y los demás actores solo se LEEN;
* `legacy_actor_map` contiene únicamente vínculos válidos con cuentas
  existentes; los actores sin cuenta se informan aparte como
  `deferred_*` (rol previsto, cuenta aún no creada) o `historical_only`;
* esta rutina NO crea cuentas, contraseñas ni asignaciones de Unidad;
  las cuentas se gestionan con la administración de usuarios;
* todo identificador observado que no figure en la política (o sea
  NULL/vacío) detiene el paso antes de escribir cualquier cosa;
* el único dato operativo que se escribe es `equipos_integrantes.account_id`
  de las filas cuyo `usuario` coincide byte a byte con un actor TC ya
  vinculado y todavía sin cuenta.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Any, Callable, Mapping
from uuid import uuid4

import psycopg
from psycopg import sql

from sqlalchemy.engine import make_url
from app.control.audit import SecurityEventKind, write_security_event_sync
from app.provisioning import production_target as pt
from app.provisioning.service import (
    DEFAULT_CONTROL_RUNTIME_ROLE,
    STEP_ACTIVATION,
    STEP_FIRST_OA,
    STEP_GRANTS,
    STEP_MIGRATIONS,
    STEP_VERIFICATION,
    ProvisioningError,
    _apply_grants,
    _audit,
    _control_database_name,
    _host_and_port,
    _Identifiers,
    _mark_pending_activation,
    _native_url,
    _register_first_oa,
    _safe_error_message,
    _url_for_database,
    TenantProvisioningRequest,
    apply_tenant_chain,
    verify_tenant_metadata,
)

STEP_PREFLIGHT = "preflight"
STEP_REGISTRY = "registry"
STEP_ACTORS = "actors"

STATUS_LINK = "LINK"
STATUS_HISTORICAL_ONLY = "HISTORICAL_ONLY"
LINKABLE_ROLES = frozenset({"OA", "SZ", "TC"})  # PA nunca es un actor de tenant
MEMBERSHIP_ROLES = frozenset({"TC"})  # roles cuya pertenencia a Unidad se enlaza
LEGACY_REVISIONS = frozenset({"0030", "0031"})
_LEGACY_TARGET_REVISION = "0031"
POLICY_VERSION = 1

# Misma lista documentada que el descubrimiento (REQ-MIGR-007): las cinco
# columnas canónicas más las columnas operativas adicionales inventariadas.
ACTOR_FIELDS: tuple[tuple[str, str], ...] = (
    ("administradores", "actor_id"),
    ("actor_almacen_scopes", "actor_id"),
    ("equipos_integrantes", "usuario"),
    ("auditoria_eventos", "usuario"),
    ("operaciones_idempotencia", "actor"),
    ("movimientos_cabecera", "usuario"),
    ("seguimientos", "usuario"),
    ("actividades_reportes", "usuario"),
    ("historial_importaciones", "usuario"),
)

_SLUG_RE = re.compile(r"^[a-z][a-z0-9_]{0,48}$")
_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,62}$")
_RUNTIME_ROLE_RE = re.compile(r"^dms_[A-Za-z0-9_]+_rt$")
SOURCE_SYSTEM_IDENTIFIER = "7675862123398147199"


@dataclass(frozen=True)
class RehearsalTarget:
    """Owner-supplied identity of an isolated database, never a DSN default."""

    database: str
    database_oid: int
    system_identifier: str
    data_directory: str
    socket: str
    port: int
    user: str


@dataclass(frozen=True)
class RehearsalTargets:
    tenant: RehearsalTarget
    control: RehearsalTarget


def load_rehearsal_targets(path: str) -> RehearsalTargets:
    try:
        document = json.loads(Path(path).read_text(encoding="utf-8"))
        if set(document) != {"tenant", "control"}:
            raise ValueError()
        return RehearsalTargets(**{
            name: RehearsalTarget(**document[name]) for name in ("tenant", "control")
        })
    except (OSError, ValueError, TypeError):
        raise AdoptionError("invalid rehearsal target file") from None


def _validate_target(target: RehearsalTarget) -> None:
    if not all(isinstance(value, str) for value in (
        target.database, target.system_identifier, target.data_directory, target.socket, target.user
    )):
        raise AdoptionError("invalid rehearsal target fields")
    if (
        not _IDENT_RE.fullmatch(target.database)
        or target.database in {"p2", "p2_test", "postgres", "template0", "template1"}
        or type(target.database_oid) is not int or target.database_oid <= 0
        or not isinstance(target.system_identifier, str)
        or not re.fullmatch(r"[0-9]+", target.system_identifier)
        or target.system_identifier == SOURCE_SYSTEM_IDENTIFIER
        or type(target.port) is not int or not 1 <= target.port <= 65535
        or not _IDENT_RE.fullmatch(target.user)
    ):
        raise AdoptionError("unauthorized rehearsal target identity")
    for path in (target.data_directory, target.socket):
        if (not isinstance(path, str) or not path.startswith("/")
                or str(Path(path)) != path or ".." in Path(path).parts
                or re.search(r"[\s,'\x00]", path)
                or path.startswith(("/var/run/postgresql", "/run/postgresql",
                                    "/var/lib/postgresql/18/main"))):
            raise AdoptionError("unauthorized rehearsal target path")


def _checked_url(url: str | None, target: RehearsalTarget | pt.ProductionTarget) -> str:
    """Reject libpq overrides instead of attempting to sanitize ambiguous DSNs."""
    try:
        parsed = make_url(url or "")
        if (parsed.drivername not in {"postgresql", "postgresql+psycopg"}
                or parsed.database != target.database or parsed.username != target.user
                or parsed.port != target.port or parsed.host is not None
                or dict(parsed.query) != {"host": target.socket}):
            raise ValueError()
        return parsed.set(drivername="postgresql").render_as_string(hide_password=False)
    except Exception:
        kind = "production" if isinstance(target, pt.ProductionTarget) else "rehearsal"
        raise AdoptionError(f"explicit URL does not match the authorized {kind} target") from None


def validate_rehearsal_targets(
    request: AdoptionRequest, admin_url: str, control_url: str | None,
    targets: RehearsalTargets | None,
) -> tuple[str, str]:
    if targets is None:
        raise AdoptionError("explicit rehearsal target identities are required")
    _validate_target(targets.tenant)
    _validate_target(targets.control)
    if any(name.startswith("PG") and value for name, value in os.environ.items()):
        raise AdoptionError("libpq environment overrides are not allowed for rehearsal")
    t, c = targets.tenant, targets.control
    if (request.database != t.database or t.database == c.database
            or t.database_oid == c.database_oid
            or (t.system_identifier, t.data_directory, t.socket, t.port, t.user)
            != (c.system_identifier, c.data_directory, c.socket, c.port, c.user)):
        raise AdoptionError("tenant/control rehearsal targets conflict")
    return _checked_url(admin_url, t), _checked_url(control_url, c)


_TARGET_IDENTITY_SQL = pt.IDENTITY_SQL


def _pin_connection(conn: Any, target: RehearsalTarget | pt.ProductionTarget) -> None:
    if isinstance(target, pt.ProductionTarget):
        try:
            pt.verify_identity(conn, target)
        except pt.ProductionTargetError as exc:
            raise AdoptionError(str(exc)) from None
        return
    with conn.transaction(force_rollback=True):
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        conn.execute("SET LOCAL search_path=pg_catalog")
        conn.execute("SET LOCAL statement_timeout='15s'")
        row = conn.execute(_TARGET_IDENTITY_SQL).fetchone()
        actual = row[0] if row else None
        expected = {**vars(target), "current_user": target.user, "listener": "",
                    "socket_permissions": "0700", "in_recovery": False}
        if (not isinstance(actual, dict)
                or any(actual.get(k) != v or type(actual.get(k)) is not type(v)
                       for k, v in expected.items())
                or not 180000 <= actual.get("version", 0) < 190000):
            raise AdoptionError("rehearsal database identity pin failed; no writes authorized")


def _pin_targets(admin_url: str, control_url: str,
                 targets: RehearsalTargets | pt.ProductionTargets) -> None:
    for url, target in ((admin_url, targets.tenant), (control_url, targets.control)):
        with psycopg.connect(url, autocommit=True, connect_timeout=5,
                             options="-c default_transaction_read_only=on") as conn:
            _pin_connection(conn, target)


class AdoptionError(RuntimeError):
    """Error de configuración, política o precondición de la adopción."""


class ActorReconciliationHalt(AdoptionError):
    """Un actor no verificable detiene el paso (AC-MIGR-007.2)."""

    def __init__(self, message: str, reasons: list[str]) -> None:
        super().__init__(message)
        self.reasons = reasons


# ---------------------------------------------------------------------------
# Política aprobada por el propietario (archivo local, fuera del repositorio)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PolicyEntry:
    legacy_actor: str
    status: str
    intended_role: str | None
    account_login: str | None


def parse_policy(document: Any) -> tuple[PolicyEntry, ...]:
    """Valida la política; nunca normaliza los identificadores."""
    if (
        not isinstance(document, dict)
        or set(document) != {"version", "entries"}
        or document["version"] != POLICY_VERSION
        or not isinstance(document["entries"], list)
        or not document["entries"]
    ):
        raise AdoptionError("política de actores inválida: estructura")
    entries: list[PolicyEntry] = []
    seen: set[str] = set()
    for raw in document["entries"]:
        if not isinstance(raw, dict) or set(raw) != {
            "legacy_actor",
            "status",
            "intended_role",
            "account_login",
        }:
            raise AdoptionError("política de actores inválida: entrada")
        actor, status = raw["legacy_actor"], raw["status"]
        role, login = raw["intended_role"], raw["account_login"]
        if not isinstance(actor, str) or not actor or actor in seen:
            raise AdoptionError(
                "política de actores inválida: actor vacío o duplicado"
            )
        seen.add(actor)
        if status == STATUS_HISTORICAL_ONLY:
            if role is not None or login is not None:
                raise AdoptionError(
                    "política inválida: HISTORICAL_ONLY no admite rol ni cuenta"
                )
        elif status == STATUS_LINK:
            if role not in LINKABLE_ROLES:
                raise AdoptionError(
                    "política inválida: LINK exige un rol OA, SZ o TC"
                )
            if login is not None and (
                not isinstance(login, str)
                or not login.strip()
                or len(login) > 100
            ):
                raise AdoptionError("política inválida: account_login")
        else:
            raise AdoptionError("política inválida: status desconocido")
        entries.append(PolicyEntry(actor, status, role, login))
    return tuple(entries)


def load_policy(path: str | os.PathLike[str]) -> tuple[PolicyEntry, ...]:
    try:
        with open(path, "r", encoding="utf-8") as stream:
            document = json.load(stream)
    except (OSError, ValueError):
        raise AdoptionError(
            "no se pudo leer la política de actores"
        ) from None
    return parse_policy(document)


# ---------------------------------------------------------------------------
# Planificación pura (sin base de datos)
# ---------------------------------------------------------------------------

Inventory = Mapping[tuple[str, str], list[tuple[bytes | None, int]]]
AccountIndex = Mapping[str, tuple[str, str | None, str]]  # lower(login)->(id, org, role)


@dataclass
class ActorDecision:
    legacy_actor: str
    status: str
    intended_role: str | None
    account_login: str | None
    occurrences: dict[str, int] = field(default_factory=dict)
    account_id: str | None = None

    @property
    def total(self) -> int:
        return sum(self.occurrences.values())


@dataclass
class ReconciliationPlan:
    decisions: list[ActorDecision]
    organization_id: str

    def by_status(self, status: str) -> list[ActorDecision]:
        return [d for d in self.decisions if d.status == status]


def plan_reconciliation(
    inventory: Inventory,
    policy: tuple[PolicyEntry, ...],
    accounts: AccountIndex,
    organization_id: str,
) -> ReconciliationPlan:
    """Clasifica cada actor observado; detiene ante cualquier no verificable."""
    entries = {entry.legacy_actor: entry for entry in policy}
    occurrences: dict[str, dict[str, int]] = defaultdict(dict)
    reasons: list[str] = []

    for (table, column), rows in inventory.items():
        label = f"{table}.{column}"
        for raw, count in rows:
            if raw is None or raw == b"":
                reasons.append(
                    f"{label}: {count} fila(s) con actor NULL o vacío"
                )
                continue
            try:
                actor = raw.decode("utf-8")
            except UnicodeDecodeError:
                reasons.append(
                    f"{label}: actor no UTF-8 (hex {raw.hex()})"
                )
                continue
            if actor not in entries:
                reasons.append(
                    f"{label}: actor no listado por el propietario "
                    f"({json.dumps(actor, ensure_ascii=True)})"
                )
                continue
            occurrences[actor][label] = (
                occurrences[actor].get(label, 0) + count
            )

    decisions: list[ActorDecision] = []
    for entry in policy:
        seen = occurrences.get(entry.legacy_actor, {})
        decision = ActorDecision(
            entry.legacy_actor,
            "not_observed",
            entry.intended_role,
            entry.account_login,
            dict(seen),
        )
        if not seen:
            pass
        elif entry.status == STATUS_HISTORICAL_ONLY:
            decision.status = "historical_only"
        elif entry.account_login is None:
            decision.status = "deferred_no_login"
        else:
            account = accounts.get(entry.account_login.lower())
            if account is None:
                decision.status = "deferred_account_not_found"
            else:
                account_id, account_org, account_role = account
                if (
                    account_org != organization_id
                    or account_role != entry.intended_role
                ):
                    reasons.append(
                        "cuenta existente con organización o rol distintos "
                        f"del previsto para {json.dumps(entry.legacy_actor, ensure_ascii=True)}"
                    )
                else:
                    decision.status = "linked"
                    decision.account_id = account_id
        decisions.append(decision)

    if reasons:
        raise ActorReconciliationHalt(
            "reconciliación de actores detenida: "
            f"{len(reasons)} condición(es) no verificable(s)",
            reasons,
        )
    return ReconciliationPlan(decisions, organization_id)


def report_dict(
    plan: ReconciliationPlan, membership_rows_linked: int = 0
) -> dict[str, Any]:
    counts: dict[str, int] = defaultdict(int)
    for decision in plan.decisions:
        counts[decision.status] += 1
    return {
        "organization_id": plan.organization_id,
        "totals": {
            "policy_entries": len(plan.decisions),
            "occurrences": sum(d.total for d in plan.decisions),
            **{key: counts[key] for key in (
                "linked",
                "deferred_no_login",
                "deferred_account_not_found",
                "historical_only",
                "not_observed",
            )},
        },
        "membership_rows_linked": membership_rows_linked,
        "actors": [
            {
                "legacy_actor": d.legacy_actor,
                "status": d.status,
                "intended_role": d.intended_role,
                "account_linked": d.account_id is not None,
                "occurrences": dict(sorted(d.occurrences.items())),
                "total": d.total,
            }
            for d in plan.decisions
        ],
        "mappings_created_accounts": False,
    }


# ---------------------------------------------------------------------------
# Acceso a bases de datos
# ---------------------------------------------------------------------------


def collect_inventory(tenant: psycopg.Connection[Any]) -> Inventory:
    """Inventario exacto por bytes (sin collation ni normalización)."""
    inventory: dict[tuple[str, str], list[tuple[bytes | None, int]]] = {}
    for table, column in ACTOR_FIELDS:
        rows = tenant.execute(
            sql.SQL(
                "SELECT convert_to({col}::text, 'UTF8'), count(*) "
                "FROM public.{tab} GROUP BY 1 ORDER BY 1 NULLS FIRST"
            ).format(col=sql.Identifier(column), tab=sql.Identifier(table))
        ).fetchall()
        inventory[(table, column)] = [
            (bytes(raw) if raw is not None else None, int(count))
            for raw, count in rows
        ]
    return inventory


def load_accounts(
    control: psycopg.Connection[Any], policy: tuple[PolicyEntry, ...]
) -> dict[str, tuple[str, str | None, str]]:
    logins = sorted(
        {e.account_login.lower() for e in policy if e.account_login}
    )
    if not logins:
        return {}
    rows = control.execute(
        "SELECT lower(login), id::text, organization_id::text, role "
        "FROM accounts WHERE lower(login) = ANY(%s)",
        (logins,),
    ).fetchall()
    return {
        str(login): (str(account_id), org, str(role))
        for login, account_id, org, role in rows
    }


def reconcile_legacy_actors(
    *,
    control: psycopg.Connection[Any],
    tenant: psycopg.Connection[Any],
    organization_id: str,
    policy: tuple[PolicyEntry, ...],
    requested_by: str,
    correlation_id: str,
) -> dict[str, Any]:
    """Planifica y aplica la reconciliación; todo o nada por base de datos.

    Se detiene antes de escribir si hay cualquier actor no verificable. Es
    idempotente: repetirla converge sin duplicar vínculos.
    """
    with tenant.transaction(), control.transaction():
        tenant.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        plan = plan_reconciliation(
            collect_inventory(tenant),
            policy,
            load_accounts(control, policy),
            organization_id,
        )
        membership_rows = 0
        for decision in plan.by_status("linked"):
            account_id = decision.account_id
            assert account_id is not None
            existing = control.execute(
                "SELECT account_id::text FROM legacy_actor_map "
                "WHERE legacy_actor = %s",
                (decision.legacy_actor,),
            ).fetchone()
            if existing is not None and str(existing[0]) != account_id:
                raise ActorReconciliationHalt(
                    "reconciliación de actores detenida: vínculo previo "
                    "distinto en legacy_actor_map",
                    [json.dumps(decision.legacy_actor, ensure_ascii=True)],
                )
            if decision.intended_role in MEMBERSHIP_ROLES:
                conflicts = tenant.execute(
                    "SELECT count(*) FROM public.equipos_integrantes "
                    "WHERE convert_to(usuario, 'UTF8') = %s::bytea "
                    "AND account_id IS NOT NULL AND account_id <> %s::uuid",
                    (decision.legacy_actor.encode("utf-8"), account_id),
                ).fetchone()
                if conflicts is not None and int(conflicts[0]) > 0:
                    raise ActorReconciliationHalt(
                        "reconciliación de actores detenida: membresía ya "
                        "asignada a otra cuenta",
                        [json.dumps(decision.legacy_actor, ensure_ascii=True)],
                    )
        for decision in plan.by_status("linked"):
            account_id = decision.account_id
            assert account_id is not None
            control.execute(
                "INSERT INTO legacy_actor_map (legacy_actor, account_id) "
                "VALUES (%s, %s::uuid) ON CONFLICT (legacy_actor) DO NOTHING",
                (decision.legacy_actor, account_id),
            )
            if decision.intended_role in MEMBERSHIP_ROLES:
                cursor = tenant.execute(
                    "UPDATE public.equipos_integrantes SET account_id = %s::uuid "
                    "WHERE convert_to(usuario, 'UTF8') = %s::bytea "
                    "AND account_id IS NULL",
                    (account_id, decision.legacy_actor.encode("utf-8")),
                )
                membership_rows += cursor.rowcount
        report = report_dict(plan, membership_rows)
        write_security_event_sync(
            control,
            event=SecurityEventKind.IDENTITY,
            actor=requested_by,
            result="success",
            organization_id=organization_id,
            target="legacy_actor_reconciliation",
            correlation_id=correlation_id,
            details={"step": STEP_ACTORS, **report["totals"],
                     "membership_rows_linked": membership_rows},
        )
    return report


# ---------------------------------------------------------------------------
# Adopción del tenant
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AdoptionRequest:
    slug: str
    display_name: str
    database: str
    owner_role: str = "p2admin"
    runtime_role: str = "dms_p2_rt"
    first_oa_login: str | None = None
    first_oa_name: str | None = None
    requested_by: str = "adopt-tenant"


@dataclass(frozen=True)
class AdoptionResult:
    organization_id: str
    slug: str
    database: str
    state: str
    revision: str
    first_oa: str
    actors: dict[str, Any]
    verification: dict[str, Any] | None = None


class CutoverVerificationFailed(AdoptionError):
    """La comparación posterior contra el baseline previo encontró diferencias no documentadas."""

    def __init__(self, differences: list[str]) -> None:
        super().__init__("post-cutover baseline comparison failed")
        self.differences = differences


def validate_adoption_request(request: AdoptionRequest) -> None:
    if _SLUG_RE.fullmatch(request.slug) is None:
        raise AdoptionError(
            "slug inválido: minúsculas, dígitos o '_' (máximo 49)"
        )
    if not request.display_name.strip():
        raise AdoptionError("display_name no puede estar vacío")
    for label, value in (
        ("base", request.database),
        ("rol propietario", request.owner_role),
        ("rol runtime", request.runtime_role),
    ):
        if _IDENT_RE.fullmatch(value) is None:
            raise AdoptionError(f"{label} inválido")
    if _RUNTIME_ROLE_RE.fullmatch(request.runtime_role) is None:
        raise AdoptionError("el rol runtime debe tener la forma dms_*_rt")
    if request.runtime_role == request.owner_role:
        raise AdoptionError("el rol runtime y el propietario deben diferir")
    if (request.first_oa_login is None) != (request.first_oa_name is None):
        raise AdoptionError(
            "first_oa_login y first_oa_name se indican juntos o ninguno"
        )


def _preflight(admin_url: str, request: AdoptionRequest) -> dict[str, Any]:
    with psycopg.connect(_native_url(admin_url), autocommit=True,
                         options="-c default_transaction_read_only=on") as admin:
        owner = admin.execute(
            "SELECT pg_get_userbyid(datdba) FROM pg_database "
            "WHERE datname = %s",
            (request.database,),
        ).fetchone()
    if owner is None:
        raise AdoptionError("la base de datos a adoptar no existe")
    if str(owner[0]) != request.owner_role:
        raise AdoptionError(
            "la base a adoptar pertenece a otro rol; no se mueve la propiedad"
        )
    url = _url_for_database(admin_url, request.database, "postgresql")
    with psycopg.connect(url, autocommit=True,
                         options="-c default_transaction_read_only=on") as conn:
        row = conn.execute(
            "SELECT version_num FROM public.alembic_version"
        ).fetchone()
    revision = str(row[0]) if row else ""
    if revision not in LEGACY_REVISIONS:
        raise AdoptionError(
            f"revisión {revision!r} no adoptable; se esperaba 0030 o 0031"
        )
    return {"database": request.database, "revision": revision}


def _register(
    control: psycopg.Connection[Any],
    request: AdoptionRequest,
    *,
    admin_url: str,
    correlation_id: str,
    registry_endpoint: tuple[str, int] | None = None,
) -> tuple[str, str]:
    """Devuelve (organization_id, estado). Crea o reanuda el registro.

    ``registry_endpoint`` (host, puerto) es el punto operativo del rol runtime;
    sin él (ensayo) se copia el de la URL administrativa.
    """
    row = control.execute(
        "SELECT id::text, state, display_name, db_name, runtime_role, db_host, db_port "
        "FROM organizations WHERE slug = %s",
        (request.slug,),
    ).fetchone()
    other = control.execute(
        "SELECT slug FROM organizations WHERE db_name = %s AND slug <> %s",
        (request.database, request.slug),
    ).fetchone()
    if other is not None:
        raise AdoptionError("la base ya está registrada con otro slug")
    if row is None:
        host, port = registry_endpoint or _host_and_port(admin_url)
        inserted = control.execute(
            "INSERT INTO organizations (slug, display_name, db_name, "
            "db_host, db_port, runtime_role, state) "
            "VALUES (%s, %s, %s, %s, %s, %s, 'PROVISIONING') "
            "RETURNING id::text",
            (request.slug, request.display_name, request.database, host,
             port, request.runtime_role),
        ).fetchone()
        assert inserted is not None
        organization_id, state, action = str(inserted[0]), "PROVISIONING", "create"
    else:
        organization_id, state, display, database, runtime = (
            str(row[0]), str(row[1]), str(row[2]), str(row[3]), str(row[4]),
        )
        if (database, runtime, display) != (
            request.database, request.runtime_role, request.display_name
        ):
            raise AdoptionError(
                "el slug ya está registrado con otra base, rol o nombre"
            )
        host, port = registry_endpoint or _host_and_port(admin_url)
        if (str(row[5]), int(row[6])) != (host, port):
            raise AdoptionError("registered endpoint differs from the authorized target")
        if state == "SUSPENDED":
            raise AdoptionError("el tenant está SUSPENDED; no se readopta")
        action = "resume"
        if state == "FAILED":
            control.execute(
                "UPDATE organizations SET state = 'PROVISIONING', "
                "failed_step = NULL, updated_at = now() WHERE id = %s",
                (organization_id,),
            )
            state = "PROVISIONING"
    _audit(
        control,
        organization_id=organization_id,
        actor=request.requested_by,
        step=STEP_REGISTRY,
        result="success",
        target=request.slug,
        correlation_id=correlation_id,
        details={"action": action, "database": request.database},
    )
    return organization_id, state


# ---------------------------------------------------------------------------
# Producción (T26, solo preparación): salvaguardas previas a cualquier escritura
# ---------------------------------------------------------------------------

# Cuentas sintéticas de la repetición T24: jamás son identidades de producción.
SYNTHETIC_LOGIN_PREFIXES = ("t24.",)


def _load_baseline_module() -> ModuleType:
    path = Path(__file__).resolve().parents[2] / "scripts" / "baseline_p2.py"
    spec = importlib.util.spec_from_file_location("baseline_p2", path)
    if spec is None or spec.loader is None:
        raise AdoptionError("baseline module unavailable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _capture_production_baseline(admin_url: str, target: pt.ProductionTarget) -> dict[str, Any]:
    """Baseline de solo lectura: el pin y la captura usan transacciones separadas (F3)."""
    module = _load_baseline_module()
    try:
        with psycopg.connect(admin_url, autocommit=True, connect_timeout=5,
                             options="-c default_transaction_read_only=on") as conn:
            _pin_connection(conn, target)
            captured: dict[str, Any] = module.capture(conn, expect_database=target.database)
            return captured
    except SystemExit:
        raise AdoptionError("production baseline capture refused the connected database") from None


def _load_expected_baseline(path: str | None) -> dict[str, Any]:
    profile = pt.PRODUCTION_PROFILE
    if not path:
        raise AdoptionError("a pre-cutover baseline file is required for production")
    try:
        document = json.loads(pt.read_regular_file(path, private=True).decode("utf-8"))
    except (pt.ProductionTargetError, ValueError):
        raise AdoptionError("invalid pre-cutover baseline file") from None
    if (not isinstance(document, dict) or document.get("format") != 1
            or document.get("database") != profile.database
            or document.get("revision") != profile.legacy_revision):
        raise AdoptionError("pre-cutover baseline does not describe the legacy database")
    return document


def validate_production_inputs(
    request: AdoptionRequest, *, admin_url: str, control_url: str | None,
    policy: tuple[PolicyEntry, ...], targets: pt.ProductionTargets | None,
    control_runtime_role: str | None, confirmation: str | None,
) -> tuple[str, str]:
    """Todas las comprobaciones sin conexión; devuelve las URL validadas (tenant, control)."""
    profile = pt.PRODUCTION_PROFILE
    try:
        pt.reject_environment_overrides()
        validated = pt.validate_production_targets(targets)
    except pt.ProductionTargetError as exc:
        raise AdoptionError(str(exc)) from None
    if (request.slug, request.display_name, request.database, request.owner_role,
            request.runtime_role) != (profile.slug, profile.display_name, profile.database,
                                      profile.owner_role, profile.runtime_role):
        raise AdoptionError("adoption request does not match the production profile")
    if control_runtime_role != profile.control_runtime_role:
        raise AdoptionError("control runtime role does not match the production profile")
    if not (request.first_oa_login and request.first_oa_login.strip()
            and request.first_oa_name and request.first_oa_name.strip()):
        raise AdoptionError("production cutover requires the first Organization Administrator")
    if not policy:
        raise AdoptionError("production cutover requires the owner-approved actor policy")
    logins = [e.account_login for e in policy if e.account_login] + [request.first_oa_login]
    if any(login.strip().lower().startswith(SYNTHETIC_LOGIN_PREFIXES) for login in logins):
        raise AdoptionError("synthetic rehearsal accounts cannot be production identities")
    if confirmation != pt.confirmation_token(validated):
        raise AdoptionError("production confirmation does not match the target identity")
    for url in (admin_url, control_url):
        try:
            if make_url(url or "").password is not None:
                raise ValueError()
        except Exception:
            raise AdoptionError("production URLs must be explicit and must not embed secrets") from None
    return (_checked_url(admin_url, validated.tenant),
            _checked_url(control_url, validated.control))


def adopt_tenant(
    request: AdoptionRequest,
    *,
    admin_url: str,
    policy: tuple[PolicyEntry, ...],
    control_url: str | None = None,
    control_runtime_role: str | None = DEFAULT_CONTROL_RUNTIME_ROLE,
    correlation_id: str | None = None,
    rehearsal_targets: RehearsalTargets | None = None,
    production_targets: pt.ProductionTargets | None = None,
    production_confirmation: str | None = None,
    baseline_file: str | None = None,
) -> AdoptionResult:
    """Registra la base existente como tenant y reconcilia sus actores.

    No copia, trunca ni renombra filas. Sin primer OA indicado, el tenant
    queda en PROVISIONING (no enrutable, fail-closed) y puede completarse
    en una repetición; un tenant ya PENDING/ACTIVE solo reejecuta la
    reconciliación de actores (por ejemplo, tras crear cuentas).
    """
    validate_adoption_request(request)
    if (rehearsal_targets is None) == (production_targets is None):
        raise AdoptionError("exactly one of rehearsal or production targets is required")
    active_targets: RehearsalTargets | pt.ProductionTargets
    registry_endpoint: tuple[str, int] | None = None
    pre_baseline: dict[str, Any] | None = None
    if production_targets is not None:
        admin_url, control_target = validate_production_inputs(
            request, admin_url=admin_url, control_url=control_url, policy=policy,
            targets=production_targets, control_runtime_role=control_runtime_role,
            confirmation=production_confirmation,
        )
        pre_baseline = _load_expected_baseline(baseline_file)
        active_targets = production_targets
        registry_endpoint = (production_targets.runtime_endpoint.host,
                             production_targets.runtime_endpoint.port)
    else:
        admin_url, control_target = validate_rehearsal_targets(
            request, admin_url, control_url, rehearsal_targets
        )
        assert rehearsal_targets is not None
        active_targets = rehearsal_targets
    # Both identities and the existing tenant are checked BEFORE registry/audit writes.
    _pin_targets(admin_url, control_target, active_targets)
    _preflight(admin_url, request)
    if production_targets is not None and pre_baseline is not None:
        # Strict pre-write equality; a resumed run (already 0031) may differ only
        # by the documented additive changes.
        current = _capture_production_baseline(admin_url, production_targets.tenant)
        module = _load_baseline_module()
        gate = module.compare(pre_baseline, current,
                              strict=current.get("revision") == pre_baseline.get("revision"))
        if not gate["passed"]:
            raise CutoverVerificationFailed(list(gate["differences"]))
    correlation = correlation_id or uuid4().hex
    control_database = _control_database_name(control_target)
    ids = _Identifiers(
        database=request.database,
        owner_role=request.owner_role,
        runtime_role=request.runtime_role,
    )

    with psycopg.connect(_native_url(control_target), autocommit=True) as control:
        _pin_connection(control, active_targets.control)
        organization_id, state = _register(
            control, request, admin_url=admin_url, correlation_id=correlation,
            registry_endpoint=registry_endpoint,
        )

        def audit_failure(step: str, exc: BaseException) -> None:
            if state == "PROVISIONING":
                # Un tenant ya PENDING/ACTIVE no se degrada por un fallo de
                # la reconciliación repetida; solo se audita.
                control.execute(
                    "UPDATE organizations SET state = 'FAILED', "
                    "failed_step = %s, updated_at = now() WHERE id = %s",
                    (step, organization_id),
                )
            _audit(
                control,
                organization_id=organization_id,
                actor=request.requested_by,
                step=step,
                result="failed",
                target=request.slug,
                correlation_id=correlation,
                details={"error_type": type(exc).__name__},
            )

        def run_step(
            name: str, func: Callable[[], Mapping[str, Any]]
        ) -> Mapping[str, Any]:
            try:
                _pin_targets(admin_url, control_target, active_targets)
                details = func()
                _audit(
                    control,
                    organization_id=organization_id,
                    actor=request.requested_by,
                    step=name,
                    result="success",
                    target=request.slug,
                    correlation_id=correlation,
                    details=details,
                )
                return details
            except ActorReconciliationHalt as exc:
                audit_failure(name, exc)
                raise
            except Exception as exc:
                audit_failure(name, exc)
                raise ProvisioningError(
                    name, _safe_error_message(exc), organization_id
                ) from exc

        revision = ""
        if state == "PROVISIONING":
            run_step(STEP_PREFLIGHT, lambda: _preflight(admin_url, request))
            revision = str(
                run_step(
                    STEP_MIGRATIONS,
                    lambda: {
                        "revision": apply_tenant_chain(
                            admin_url=admin_url,
                            database=ids.database,
                            owner_role=ids.owner_role,
                            target_revision=_LEGACY_TARGET_REVISION,
                            expected_revision=_LEGACY_TARGET_REVISION,
                        )
                    },
                )["revision"]
            )
            run_step(
                STEP_GRANTS,
                lambda: {
                    "runtime_role": _apply_grants(
                        admin_url=admin_url,
                        ids=ids,
                        control_database=control_database,
                        control_runtime_role=control_runtime_role,
                    ).runtime_role
                },
            )
            run_step(
                STEP_VERIFICATION,
                lambda: {
                    "checks_passed": verify_tenant_metadata(
                        admin_url=admin_url,
                        database=ids.database,
                        expected_revision=_LEGACY_TARGET_REVISION,
                        state="PROVISIONING",
                        owner_role=ids.owner_role,
                    ).passed
                },
            )

        tenant_url = _url_for_database(admin_url, request.database, "postgresql")
        with psycopg.connect(tenant_url, autocommit=True) as tenant:
            _pin_connection(tenant, active_targets.tenant)
            actors: dict[str, Any] = {}

            def reconcile() -> Mapping[str, Any]:
                actors.update(
                    reconcile_legacy_actors(
                        control=control,
                        tenant=tenant,
                        organization_id=organization_id,
                        policy=policy,
                        requested_by=request.requested_by,
                        correlation_id=correlation,
                    )
                )
                return {
                    **actors["totals"],
                    "membership_rows_linked": actors["membership_rows_linked"],
                }

            run_step(STEP_ACTORS, reconcile)
            if not revision:
                revision = str(
                    tenant.execute(
                        "SELECT version_num FROM public.alembic_version"
                    ).fetchone()[0]  # type: ignore[index]
                )

        first_oa = "deferred"
        if state == "PROVISIONING" and request.first_oa_login is not None:
            oa = run_step(
                STEP_FIRST_OA,
                lambda: _register_first_oa(
                    control,
                    TenantProvisioningRequest(
                        slug=request.slug,
                        display_name=request.display_name,
                        first_oa_login=str(request.first_oa_login),
                        first_oa_name=str(request.first_oa_name),
                        requested_by=request.requested_by,
                    ),
                    organization_id,
                ),
            )
            state = str(
                run_step(
                    STEP_ACTIVATION,
                    lambda: _mark_pending_activation(control, organization_id),
                )["state"]
            )
            first_oa = str(oa["login"])
        elif state != "PROVISIONING":
            first_oa = "existing"

    verification: dict[str, Any] | None = None
    if production_targets is not None and pre_baseline is not None:
        # Post-migration: only the documented 0030->0031 additive changes may differ.
        after = _capture_production_baseline(admin_url, production_targets.tenant)
        outcome = _load_baseline_module().compare(pre_baseline, after, strict=False)
        if not outcome["passed"]:
            raise CutoverVerificationFailed(list(outcome["differences"]))
        verification = {"passed": True,
                        "documented_additive_changes": list(outcome["documented_additive_changes"]),
                        "semantic_check_equivalences": list(outcome["semantic_check_equivalences"])}
    return AdoptionResult(
        organization_id=organization_id,
        slug=request.slug,
        database=request.database,
        state=state,
        revision=revision,
        first_oa=first_oa,
        actors=actors,
        verification=verification,
    )
