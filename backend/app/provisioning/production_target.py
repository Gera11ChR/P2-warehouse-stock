"""Identidad autorizada del `p2` real para el cutover (S01 / T26, solo preparación).

Módulo SOLO con biblioteca estándar: lo comparten `adopt.py` y el preflight de
solo lectura sin cargar la configuración de la aplicación (`app.config` lee
credenciales locales). No abre ninguna conexión por sí mismo; las funciones que
reciben una conexión solo ejecutan SELECT dentro de una transacción de solo
lectura que se revierte.

Reglas:

* La identidad de producción vive en `PRODUCTION_PROFILE`, constante de código;
  ni la línea de comandos, ni el entorno, ni el archivo de destinos pueden
  cambiarla. El archivo de destinos solo aporta los datos que el propietario
  debe atestiguar (OID, operador, listener, permisos del socket) y se compara
  con el perfil y con el servidor real (pin) antes de cualquier escritura.
* El archivo de destinos y los informes no contienen contraseñas ni secretos;
  cualquier clave desconocida (por ejemplo `password`) se rechaza.
* Los mensajes de error son genéricos: nunca incluyen valores recibidos.
* Producción y ensayo están separados: el perfil de producción exige la
  identidad real y `adopt.py` rechaza esa misma identidad como ensayo.
"""

from __future__ import annotations

import json
import os
import re
import stat
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any

_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,62}$")
_RUNTIME_ROLE_RE = re.compile(r"^dms_[A-Za-z0-9_]+_rt$")
_LISTENER_RE = re.compile(r"^[A-Za-z0-9.,:*_ -]{0,255}$")
_SOCKET_MODE_RE = re.compile(r"^0[0-7]{3}$")
_DIGITS_RE = re.compile(r"^[0-9]+$")

MAX_FILE_BYTES = 32 * 1024 * 1024


class ProductionTargetError(RuntimeError):
    """Identidad, archivo o entorno de producción no autorizado (mensaje genérico)."""


@dataclass(frozen=True)
class ProductionProfile:
    database: str
    owner_role: str
    runtime_role: str
    system_identifier: str
    data_directory: str
    socket: str
    port: int
    major_version: int
    control_database: str
    control_runtime_role: str
    runtime_host: str
    runtime_port: int
    slug: str
    display_name: str
    legacy_revision: str
    control_revision: str


# Identidad aprobada por el propietario (docs/seasontasks.md §E.46/§E.53;
# backend/scripts/t24_backup_identity_prerequisite.py). Cambiarla es una
# decisión de gobierno, no una opción de ejecución.
PRODUCTION_PROFILE = ProductionProfile(
    database="p2",
    owner_role="p2admin",
    runtime_role="dms_p2_rt",
    system_identifier="7675862123398147199",
    data_directory="/var/lib/postgresql/18/main",
    socket="/var/run/postgresql",
    port=5432,
    major_version=18,
    control_database="dms_control",
    control_runtime_role="dms_control_rt",
    runtime_host="127.0.0.1",
    runtime_port=5432,
    slug="dms_telecom",
    display_name="DMS-Telecom",
    legacy_revision="0030",
    control_revision="0002",
)


@dataclass(frozen=True)
class ProductionTarget:
    """Datos atestiguados por el propietario; sin valores por defecto ni secretos."""

    database: str
    database_oid: int | None
    system_identifier: str
    data_directory: str
    socket: str
    port: int
    user: str
    listener: str
    socket_permissions: str


@dataclass(frozen=True)
class RuntimeEndpoint:
    """Punto de conexión operativo del rol runtime que se registra en control."""

    host: str
    port: int
    database: str
    role: str


@dataclass(frozen=True)
class ProductionTargets:
    tenant: ProductionTarget
    control: ProductionTarget
    runtime_endpoint: RuntimeEndpoint


IDENTITY_SQL = """SELECT json_build_object(
 'database',current_database(),
 'database_oid',(SELECT oid::bigint FROM pg_database WHERE datname=current_database()),
 'system_identifier',(SELECT system_identifier::text FROM pg_control_system()),
 'data_directory',current_setting('data_directory'),
 'socket',current_setting('unix_socket_directories'), 'port',current_setting('port')::int,
 'user',session_user, 'current_user',current_user,
 'listener',current_setting('listen_addresses'),
 'socket_permissions',current_setting('unix_socket_permissions'),
 'in_recovery',pg_is_in_recovery(),
 'version',current_setting('server_version_num')::int)"""


def _require(condition: bool, message: str = "unauthorized production target") -> None:
    if not condition:
        raise ProductionTargetError(message)


def reject_environment_overrides(environ: Any = None) -> None:
    """Cualquier variable libpq (PG*) con valor puede redirigir la conexión."""
    source = os.environ if environ is None else environ
    if any(name.upper().startswith("PG") and value for name, value in source.items()):
        raise ProductionTargetError("libpq environment overrides are not allowed for production")


def _exact_dict(cls: type, document: Any) -> dict[str, Any]:
    names = {f.name for f in fields(cls)}
    _require(isinstance(document, dict) and set(document) == names,
             "invalid production target file")
    return dict(document)


def load_production_targets(path: str | os.PathLike[str]) -> ProductionTargets:
    """Carga el archivo de destinos; claves exactas, sin secretos, sin eco de contenido."""
    try:
        raw = read_regular_file(path, private=False)
        document = json.loads(raw.decode("utf-8"))
        _require(isinstance(document, dict)
                 and set(document) == {"tenant", "control", "runtime_endpoint"})
        return ProductionTargets(
            tenant=ProductionTarget(**_exact_dict(ProductionTarget, document["tenant"])),
            control=ProductionTarget(**_exact_dict(ProductionTarget, document["control"])),
            runtime_endpoint=RuntimeEndpoint(
                **_exact_dict(RuntimeEndpoint, document["runtime_endpoint"])),
        )
    except (ProductionTargetError, OSError, ValueError, TypeError):
        raise ProductionTargetError("invalid production target file") from None


def _validate_one(target: ProductionTarget, profile: ProductionProfile, *,
                  control: bool, oid_optional: bool) -> None:
    for value in (target.database, target.system_identifier, target.data_directory,
                  target.socket, target.user, target.listener, target.socket_permissions):
        _require(type(value) is str, "invalid production target fields")
    expected_db = profile.control_database if control else profile.database
    _require(target.database == expected_db, "unauthorized production database")
    if target.database_oid is None:
        _require(control and oid_optional, "database OID is required")
    else:
        _require(type(target.database_oid) is int and target.database_oid > 0,
                 "invalid database OID")
    _require(_DIGITS_RE.fullmatch(target.system_identifier) is not None
             and target.system_identifier == profile.system_identifier,
             "unauthorized production system identifier")
    _require(target.data_directory == profile.data_directory
             and target.socket == profile.socket
             and type(target.port) is int and target.port == profile.port,
             "unauthorized production endpoint")
    _require(_IDENT_RE.fullmatch(target.user) is not None
             and _RUNTIME_ROLE_RE.fullmatch(target.user) is None
             and target.user not in {profile.runtime_role, profile.control_runtime_role},
             "unauthorized production operator")
    _require(_LISTENER_RE.fullmatch(target.listener) is not None
             and _SOCKET_MODE_RE.fullmatch(target.socket_permissions) is not None,
             "invalid production server attestation")


def validate_production_targets(
    targets: ProductionTargets | None, profile: ProductionProfile | None = None, *,
    control_oid_optional: bool = False,
) -> ProductionTargets:
    """Valida los destinos contra el perfil fijo. Falla cerrado ante cualquier diferencia."""
    profile = profile or PRODUCTION_PROFILE
    _require(isinstance(targets, ProductionTargets),
             "explicit production target identities are required")
    assert targets is not None
    for part in (targets.tenant, targets.control, targets.runtime_endpoint):
        _require(part is not None, "explicit production target identities are required")
    t, c, r = targets.tenant, targets.control, targets.runtime_endpoint
    _validate_one(t, profile, control=False, oid_optional=False)
    _validate_one(c, profile, control=True, oid_optional=control_oid_optional)
    _require((t.system_identifier, t.data_directory, t.socket, t.port, t.user)
             == (c.system_identifier, c.data_directory, c.socket, c.port, c.user)
             and t.database != c.database
             and (c.database_oid is None or t.database_oid != c.database_oid),
             "tenant/control production targets conflict")
    _require(all(type(v) is str for v in (r.host, r.database, r.role))
             and type(r.port) is int
             and (r.host, r.port, r.database, r.role)
             == (profile.runtime_host, profile.runtime_port, profile.database,
                 profile.runtime_role),
             "unauthorized production runtime endpoint")
    return targets


def expected_identity(target: ProductionTarget) -> dict[str, Any]:
    _require(target.database_oid is not None, "database OID is required")
    return {
        "database": target.database, "database_oid": target.database_oid,
        "system_identifier": target.system_identifier,
        "data_directory": target.data_directory, "socket": target.socket,
        "port": target.port, "user": target.user, "current_user": target.user,
        "listener": target.listener, "socket_permissions": target.socket_permissions,
        "in_recovery": False,
    }


def verify_identity(conn: Any, target: ProductionTarget,
                    profile: ProductionProfile | None = None) -> None:
    """Fija la identidad real del servidor (solo lectura, transacción revertida)."""
    profile = profile or PRODUCTION_PROFILE
    expected = expected_identity(target)
    with conn.transaction(force_rollback=True):
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        conn.execute("SET LOCAL search_path=pg_catalog")
        conn.execute("SET LOCAL statement_timeout='15s'")
        row = conn.execute(IDENTITY_SQL).fetchone()
        actual = row[0] if row else None
        version = actual.get("version", 0) if isinstance(actual, dict) else 0
        if (not isinstance(actual, dict)
                or any(actual.get(k) != v or type(actual.get(k)) is not type(v)
                       for k, v in expected.items())
                or type(version) is not int
                or not profile.major_version * 10000 <= version
                < (profile.major_version + 1) * 10000):
            raise ProductionTargetError(
                "production database identity pin failed; no writes authorized")


def read_regular_file(path: str | os.PathLike[str], *, private: bool) -> bytes:
    """Lee un archivo regular sin seguir symlinks; con `private`, propio y sin acceso de grupo/otros."""
    flags = os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
    try:
        fd = os.open(os.fspath(path), flags)
    except (OSError, TypeError, ValueError):
        raise ProductionTargetError("unreadable production input file") from None
    try:
        info = os.fstat(fd)
        _require(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= MAX_FILE_BYTES,
                 "unsafe production input file")
        if private:
            _require(info.st_uid == os.geteuid() and not info.st_mode & 0o077,
                     "production input file must be private")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            return stream.read(MAX_FILE_BYTES + 1)
    finally:
        os.close(fd)


def confirmation_token(targets: ProductionTargets) -> str:
    """Cadena exacta que el operador debe repetir inmediatamente antes de ejecutar."""
    return f"{targets.tenant.database}@{targets.tenant.system_identifier}@{targets.tenant.database_oid}"


def private_output_dir(path: str | os.PathLike[str], *, repo_root: Path) -> Path:
    """Directorio de salida: absoluto, propio, modo 0700, sin symlink y fuera del repositorio."""
    raw = os.fspath(path)
    _require(isinstance(raw, str) and os.path.isabs(raw) and "\x00" not in raw,
             "output directory must be an absolute path")
    candidate = Path(raw)
    _require(".." not in candidate.parts and str(candidate) == raw,
             "output directory must be normalized")
    try:
        info = candidate.lstat()
    except OSError:
        raise ProductionTargetError("output directory is unavailable") from None
    _require(stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode)
             and info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o700,
             "output directory must be a private 0700 directory owned by the operator")
    resolved = candidate.resolve(strict=True)
    root = repo_root.resolve()
    inside = resolved == root or root in resolved.parents
    git_tree = any((p / ".git").exists() for p in (resolved, *resolved.parents))
    _require(not inside and not git_tree, "output directory must be outside the repository")
    return resolved
