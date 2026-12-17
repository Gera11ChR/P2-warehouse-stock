"""Datos de la matriz RBAC aprobada (Annex A-v4, P09) — REQ-RBAC-001/002/006.

Fuente única en código de:

* los códigos de permiso;
* los conjuntos fijos de PA y OA;
* los valores iniciales y los techos configurables de SZ/TC (registro
  §12.2: los 14 valores de Q5 más catálogo «Ver»);
* `ROUTE_PERMISSIONS` para cada ruta registrada, con semántica "cualquiera
  de" cuando una pantalla admite más de un permiso;
* el conjunto mínimo de rutas públicas.

`authorize` (T16) consume estos datos con default deny: una ruta ausente
de `ROUTE_PERMISSIONS` y de `PUBLIC_ROUTES` se deniega.
"""

from __future__ import annotations

from collections.abc import Iterable

ROLE_PA = "PA"
ROLE_OA = "OA"
ROLE_SZ = "SZ"
ROLE_TC = "TC"

VALID_ROLES = frozenset({ROLE_PA, ROLE_OA, ROLE_SZ, ROLE_TC})
ADMIN_ROLES = frozenset({ROLE_PA, ROLE_OA})


class Permission:
    INV_GENERAL_VER = "inv_general.ver"
    INV_FO_VER = "inv_fo.ver"
    INV_STOCK_ADMIN = "inv_stock.admin"
    CATALOGO_VER = "catalogo.ver"
    CATALOGO_ADMIN = "catalogo.admin"
    UNIDADES_VER = "unidades.ver"
    UNIDADES_ADMIN = "unidades.admin"
    UNIDAD_INV_VER = "unidad_inv.ver"
    UNIDAD_CONFIG_WRITE = "unidad_config.write"
    TRANSFERENCIAS_OPERAR = "transferencias.operar"
    MOVIMIENTO_CANCELAR = "movimiento.cancelar"
    CONSUMO_VER = "consumo.ver"
    CONSUMO_OPERAR = "consumo.operar"
    ACTIVIDADES_VER = "actividades.ver"
    ACTIVIDADES_CREAR = "actividades.crear"
    REFERENCIA_VER = "referencia.ver"
    REFERENCIA_WRITE = "referencia.write"
    REPORTES_VER = "reportes.ver"
    AUDITORIA_OP_VER = "auditoria_op.ver"
    USUARIOS_ADMIN = "usuarios.admin"
    PERMISOS_ADMIN = "permisos.admin"
    AUDITORIA_ORG_VER = "auditoria_org.ver"
    PLATAFORMA_ADMIN = "plataforma.admin"
    AUDITORIA_CENTRAL_VER = "auditoria_central.ver"
    METRICAS_VER = "metricas.ver"


ALL_PERMISSIONS = frozenset(
    value
    for name, value in vars(Permission).items()
    if not name.startswith("_") and isinstance(value, str)
)

_PA_FIXED = frozenset(
    {
        Permission.PLATAFORMA_ADMIN,
        Permission.AUDITORIA_CENTRAL_VER,
    }
)

_OA_FIXED = frozenset(
    {
        Permission.INV_GENERAL_VER,
        Permission.INV_FO_VER,
        Permission.INV_STOCK_ADMIN,
        Permission.CATALOGO_VER,
        Permission.CATALOGO_ADMIN,
        Permission.UNIDADES_VER,
        Permission.UNIDADES_ADMIN,
        Permission.UNIDAD_INV_VER,
        Permission.UNIDAD_CONFIG_WRITE,
        Permission.TRANSFERENCIAS_OPERAR,
        Permission.MOVIMIENTO_CANCELAR,
        Permission.CONSUMO_VER,
        Permission.CONSUMO_OPERAR,
        Permission.ACTIVIDADES_VER,
        Permission.ACTIVIDADES_CREAR,
        Permission.REFERENCIA_VER,
        Permission.REFERENCIA_WRITE,
        Permission.REPORTES_VER,
        Permission.AUDITORIA_OP_VER,
        Permission.USUARIOS_ADMIN,
        Permission.PERMISOS_ADMIN,
        Permission.AUDITORIA_ORG_VER,
        Permission.METRICAS_VER,
    }
)

_SZ_INITIAL = frozenset(
    {
        Permission.UNIDADES_VER,
        Permission.UNIDAD_INV_VER,
        Permission.CONSUMO_VER,
        Permission.ACTIVIDADES_VER,
        Permission.REFERENCIA_VER,
        Permission.REPORTES_VER,
        Permission.CATALOGO_VER,
        Permission.METRICAS_VER,
    }
)

_TC_INITIAL = frozenset(
    {
        Permission.UNIDADES_VER,
        Permission.UNIDAD_INV_VER,
        Permission.CONSUMO_VER,
        Permission.CONSUMO_OPERAR,
        Permission.ACTIVIDADES_VER,
        Permission.ACTIVIDADES_CREAR,
        Permission.REFERENCIA_VER,
        Permission.REPORTES_VER,
        Permission.CATALOGO_VER,
        Permission.METRICAS_VER,
    }
)

_SZ_CEILING = frozenset(
    set(_SZ_INITIAL)
    | {
        Permission.INV_GENERAL_VER,
        Permission.INV_FO_VER,
        Permission.TRANSFERENCIAS_OPERAR,
        Permission.CONSUMO_OPERAR,
        Permission.ACTIVIDADES_CREAR,
    }
)

_TC_CEILING = frozenset(
    set(_TC_INITIAL)
    | {
        Permission.INV_GENERAL_VER,
        Permission.INV_FO_VER,
    }
)

ROLE_DEFAULT_PERMISSIONS: dict[str, frozenset[str]] = {
    ROLE_PA: _PA_FIXED,
    ROLE_OA: _OA_FIXED,
    ROLE_SZ: _SZ_INITIAL,
    ROLE_TC: _TC_INITIAL,
}

ROLE_INITIAL_PERMISSIONS: dict[str, frozenset[str]] = {
    ROLE_SZ: _SZ_INITIAL,
    ROLE_TC: _TC_INITIAL,
}

ROLE_CEILING_PERMISSIONS: dict[str, frozenset[str]] = {
    ROLE_SZ: _SZ_CEILING,
    ROLE_TC: _TC_CEILING,
}

_CUALQUIERA_INVENTARIO = frozenset(
    {
        Permission.INV_GENERAL_VER,
        Permission.INV_FO_VER,
        Permission.TRANSFERENCIAS_OPERAR,
    }
)

ROUTE_PERMISSIONS: dict[tuple[str, str], frozenset[str]] = {
    ("GET", "/api/v1/metricas/estado-stock"): frozenset({Permission.METRICAS_VER}),
    ("GET", "/api/v1/metricas/cobertura"): frozenset({Permission.METRICAS_VER}),
    ("GET", "/api/v1/metricas/valor-categoria"): frozenset({Permission.METRICAS_VER}),
    ("GET", "/api/v1/notificaciones"): frozenset(
        {Permission.INV_GENERAL_VER, Permission.INV_FO_VER, Permission.UNIDAD_INV_VER, Permission.UNIDADES_VER}
    ),
    ("POST", "/api/v1/notificaciones/{notificacion_id}/leida"): frozenset(
        {Permission.INV_GENERAL_VER, Permission.INV_FO_VER, Permission.UNIDAD_INV_VER, Permission.UNIDADES_VER}
    ),
    ("DELETE", "/api/v1/notificaciones/{notificacion_id}"): frozenset(
        {Permission.INV_GENERAL_VER, Permission.INV_FO_VER, Permission.UNIDAD_INV_VER, Permission.UNIDADES_VER}
    ),
    ("POST", "/api/v1/ajustes/carga-inicial"): frozenset(
        {Permission.INV_STOCK_ADMIN}
    ),
    ("POST", "/api/v1/ajustes/stock-almacen"): frozenset(
        {Permission.INV_STOCK_ADMIN}
    ),
    ("GET", "/api/v1/auditoria"): frozenset(
        {Permission.AUDITORIA_OP_VER}
    ),
    ("GET", "/api/v1/catalogo"): frozenset(
        {Permission.CATALOGO_VER}
    ),
    ("POST", "/api/v1/catalogo"): frozenset(
        {Permission.CATALOGO_ADMIN}
    ),
    ("GET", "/api/v1/catalogo/categorias"): frozenset(
        {Permission.CATALOGO_VER}
    ),
    ("POST", "/api/v1/catalogo/categorias"): frozenset(
        {Permission.CATALOGO_ADMIN}
    ),
    (
        "DELETE",
        "/api/v1/catalogo/categorias/{categoria_id}",
    ): frozenset({Permission.CATALOGO_ADMIN}),
    (
        "PUT",
        "/api/v1/catalogo/categorias/{categoria_id}",
    ): frozenset({Permission.CATALOGO_ADMIN}),
    ("GET", "/api/v1/catalogo/um"): frozenset(
        {Permission.CATALOGO_VER}
    ),
    ("POST", "/api/v1/catalogo/um"): frozenset(
        {Permission.CATALOGO_ADMIN}
    ),
    ("DELETE", "/api/v1/catalogo/um/{um_id}"): frozenset(
        {Permission.CATALOGO_ADMIN}
    ),
    ("PUT", "/api/v1/catalogo/um/{um_id}"): frozenset(
        {Permission.CATALOGO_ADMIN}
    ),
    ("DELETE", "/api/v1/catalogo/{id_lista}"): frozenset(
        {Permission.CATALOGO_ADMIN}
    ),
    ("GET", "/api/v1/catalogo/{id_lista}"): frozenset(
        {Permission.CATALOGO_VER}
    ),
    ("PATCH", "/api/v1/catalogo/{id_lista}"): frozenset(
        {Permission.CATALOGO_ADMIN}
    ),
    ("GET", "/api/v1/equipos"): frozenset(
        {Permission.UNIDADES_VER}
    ),
    ("POST", "/api/v1/equipos"): frozenset(
        {Permission.UNIDADES_ADMIN}
    ),
    ("DELETE", "/api/v1/equipos/{equipo_id}"): frozenset(
        {Permission.UNIDADES_ADMIN}
    ),
    ("GET", "/api/v1/equipos/{equipo_id}"): frozenset(
        {Permission.UNIDADES_VER}
    ),
    ("PATCH", "/api/v1/equipos/{equipo_id}"): frozenset(
        {Permission.UNIDADES_ADMIN}
    ),
    (
        "GET",
        "/api/v1/equipos/{equipo_id}/actividades",
    ): frozenset({Permission.ACTIVIDADES_VER}),
    (
        "POST",
        "/api/v1/equipos/{equipo_id}/actividades",
    ): frozenset({Permission.ACTIVIDADES_CREAR}),
    (
        "GET",
        "/api/v1/equipos/{equipo_id}/actividades/pendiente",
    ): frozenset({Permission.ACTIVIDADES_VER}),
    (
        "GET",
        "/api/v1/equipos/{equipo_id}/folios",
    ): frozenset({Permission.ACTIVIDADES_VER}),
    (
        "GET",
        "/api/v1/equipos/{equipo_id}/folios/{folio_num}",
    ): frozenset({Permission.ACTIVIDADES_VER}),
    (
        "GET",
        "/api/v1/equipos/{equipo_id}/inventario",
    ): frozenset({Permission.UNIDAD_INV_VER}),
    (
        "PATCH",
        "/api/v1/equipos/{equipo_id}/inventario/{material_id}",
    ): frozenset({Permission.UNIDAD_CONFIG_WRITE}),
    (
        "GET",
        "/api/v1/equipos/{equipo_id}/referencia",
    ): frozenset({Permission.REFERENCIA_VER}),
    (
        "POST",
        "/api/v1/equipos/{equipo_id}/referencia",
    ): frozenset({Permission.REFERENCIA_WRITE}),
    (
        "DELETE",
        "/api/v1/equipos/{equipo_id}/referencia/{material_id}",
    ): frozenset({Permission.REFERENCIA_WRITE}),
    (
        "PATCH",
        "/api/v1/equipos/{equipo_id}/referencia/{material_id}",
    ): frozenset({Permission.REFERENCIA_WRITE}),
    (
        "GET",
        "/api/v1/equipos/{equipo_id}/seguimientos",
    ): frozenset({Permission.CONSUMO_VER}),
    (
        "POST",
        "/api/v1/equipos/{equipo_id}/consumos",
    ): frozenset({Permission.CONSUMO_OPERAR}),
    (
        "GET",
        "/api/v1/equipos/{equipo_id}/seguimientos/{seguimiento_id}",
    ): frozenset({Permission.CONSUMO_VER}),
    (
        "POST",
        "/api/v1/equipos/{equipo_id}/seguimientos/"
        "{seguimiento_id}/cerrar",
    ): frozenset({Permission.CONSUMO_OPERAR}),
    ("GET", "/api/v1/fibra"): frozenset({Permission.INV_FO_VER}),
    ("POST", "/api/v1/fibra/ajuste"): frozenset(
        {Permission.INV_STOCK_ADMIN}
    ),
    ("POST", "/api/v1/fibra/carga-inicial"): frozenset(
        {Permission.INV_STOCK_ADMIN}
    ),
    ("DELETE", "/api/v1/fibra/materiales/{material_id}"): frozenset(
        {Permission.INV_STOCK_ADMIN}
    ),
    ("PATCH", "/api/v1/fibra/materiales/{material_id}"): frozenset(
        {Permission.INV_STOCK_ADMIN}
    ),
    ("POST", "/api/v1/inventario/mover"): frozenset(
        {Permission.INV_STOCK_ADMIN}
    ),
    ("GET", "/api/v1/inventario/resumen-general"): frozenset(
        {Permission.INV_GENERAL_VER, Permission.INV_FO_VER}
    ),
    ("GET", "/api/v1/inventario/secciones"): frozenset(
        {Permission.INV_GENERAL_VER}
    ),
    (
        "GET",
        "/api/v1/inventario/secciones/transferibles",
    ): _CUALQUIERA_INVENTARIO,
    (
        "GET",
        "/api/v1/inventario/secciones/{almacen_id}",
    ): frozenset({Permission.INV_GENERAL_VER}),
    ("POST", "/api/v1/inventario/sumar-cantidad"): frozenset(
        {Permission.INV_STOCK_ADMIN}
    ),
    ("GET", "/api/v1/movimientos"): frozenset(
        {Permission.TRANSFERENCIAS_OPERAR}
    ),
    ("POST", "/api/v1/movimientos"): frozenset(
        {Permission.TRANSFERENCIAS_OPERAR}
    ),
    ("POST", "/api/v1/movimientos/procesar"): frozenset(
        {Permission.TRANSFERENCIAS_OPERAR}
    ),
    ("DELETE", "/api/v1/movimientos/{movimiento_id}"): frozenset(
        {Permission.TRANSFERENCIAS_OPERAR}
    ),
    ("GET", "/api/v1/movimientos/{movimiento_id}"): frozenset(
        {Permission.TRANSFERENCIAS_OPERAR}
    ),
    ("PATCH", "/api/v1/movimientos/{movimiento_id}"): frozenset(
        {Permission.TRANSFERENCIAS_OPERAR}
    ),
    (
        "POST",
        "/api/v1/movimientos/{movimiento_id}/cancelar",
    ): frozenset({Permission.MOVIMIENTO_CANCELAR}),
    ("GET", "/api/v1/organizacion/auditoria"): frozenset(
        {Permission.AUDITORIA_ORG_VER}
    ),
    ("GET", "/api/v1/plataforma/auditoria"): frozenset(
        {Permission.AUDITORIA_CENTRAL_VER}
    ),
    ("GET", "/api/v1/plataforma/organizaciones"): frozenset(
        {Permission.PLATAFORMA_ADMIN}
    ),
    ("POST", "/api/v1/plataforma/organizaciones"): frozenset(
        {Permission.PLATAFORMA_ADMIN}
    ),
    (
        "GET",
        "/api/v1/plataforma/organizaciones/{organizacion_id}",
    ): frozenset({Permission.PLATAFORMA_ADMIN}),
    (
        "PATCH",
        "/api/v1/plataforma/organizaciones/{organizacion_id}/estado",
    ): frozenset({Permission.PLATAFORMA_ADMIN}),
    ("GET", "/api/v1/reportes/actividades"): frozenset(
        {Permission.REPORTES_VER}
    ),
    ("GET", "/api/v1/reportes/consumo"): frozenset(
        {Permission.REPORTES_VER}
    ),
    ("GET", "/api/v1/reportes/entrega"): frozenset(
        {Permission.REPORTES_VER}
    ),
    ("GET", "/api/v1/reportes/inventario"): frozenset(
        {Permission.REPORTES_VER}
    ),
    ("GET", "/api/v1/reportes/referencia"): frozenset(
        {Permission.REPORTES_VER}
    ),
    ("GET", "/api/v1/usuarios"): frozenset(
        {Permission.USUARIOS_ADMIN}
    ),
    ("POST", "/api/v1/usuarios"): frozenset(
        {Permission.USUARIOS_ADMIN}
    ),
    ("PATCH", "/api/v1/usuarios/{account_id}"): frozenset(
        {Permission.USUARIOS_ADMIN}
    ),
    ("GET", "/api/v1/permisos"): frozenset(
        {Permission.PERMISOS_ADMIN}
    ),
    ("PUT", "/api/v1/permisos/{account_id}"): frozenset(
        {Permission.PERMISOS_ADMIN}
    ),
}

PUBLIC_ROUTES = frozenset(
    {
        ("POST", "/api/v1/auth/login"),
        ("GET", "/api/v1/health"),
    }
)

# El resumen suma General y FO; no puede mostrarse con una sola lectura.
ROUTES_REQUIRE_ALL_PERMISSIONS = frozenset({
    ("GET", "/api/v1/inventario/resumen-general"),
})

# Rutas que solo exigen sesión (no una celda de permiso). El router /auth
# las protege con `get_principal`; el inventario las reconoce aparte.
PRE_MFA_ROUTES = frozenset(
    {
        ("POST", "/api/v1/auth/logout"),
        ("POST", "/api/v1/auth/totp/verify"),
    }
)
AUTHENTICATED_ROUTES = PRE_MFA_ROUTES | {("GET", "/api/v1/auth/me")}

# Rutas administrativas y operaciones destructivas que requieren elevación TOTP.
ROUTE_MFA = frozenset(
    {
        ("POST", "/api/v1/usuarios"),
        ("PATCH", "/api/v1/usuarios/{account_id}"),
        ("PUT", "/api/v1/permisos/{account_id}"),
        ("POST", "/api/v1/plataforma/organizaciones"),
        ("PATCH", "/api/v1/plataforma/organizaciones/{organizacion_id}/estado"),
        ("GET", "/api/v1/plataforma/auditoria"),
        ("POST", "/api/v1/ajustes/stock-almacen"),
        ("POST", "/api/v1/fibra/ajuste"),
        ("PATCH", "/api/v1/fibra/materiales/{material_id}"),
        ("DELETE", "/api/v1/fibra/materiales/{material_id}"),
        ("POST", "/api/v1/inventario/mover"),
        ("POST", "/api/v1/movimientos/{movimiento_id}/cancelar"),
        ("DELETE", "/api/v1/equipos/{equipo_id}"),
    }
)


def permissions_for_role(role: str) -> frozenset[str]:
    """Permisos por defecto del rol; rol desconocido ⇒ conjunto vacío."""
    return ROLE_DEFAULT_PERMISSIONS.get(role, frozenset())


def ceiling_for_role(role: str) -> frozenset[str]:
    """Máximo configurable de SZ/TC; PA/OA son fijos (sin celdas)."""
    return ROLE_CEILING_PERMISSIONS.get(role, frozenset())


def effective_permissions(
    role: str, granted: Iterable[str] = ()
) -> frozenset[str]:
    """Permisos efectivos: fijos para PA/OA, iniciales + grants dentro del techo."""
    if role in ADMIN_ROLES:
        return ROLE_DEFAULT_PERMISSIONS.get(role, frozenset())
    if role not in ROLE_CEILING_PERMISSIONS:
        return frozenset()
    ceiling = ROLE_CEILING_PERMISSIONS[role]
    return ROLE_DEFAULT_PERMISSIONS[role] | (
        frozenset(granted) & ceiling
    )


def route_permissions(
    method: str, path: str
) -> frozenset[str] | None:
    """Permisos exigidos por una ruta; ``None`` si no está catalogada."""
    return ROUTE_PERMISSIONS.get((method.upper(), path))


def is_public_route(method: str, path: str) -> bool:
    return (method.upper(), path) in PUBLIC_ROUTES


def is_authenticated_route(method: str, path: str) -> bool:
    return (method.upper(), path) in AUTHENTICATED_ROUTES


def route_requires_mfa(method: str, path: str) -> bool:
    return (method.upper(), path) in ROUTE_MFA
