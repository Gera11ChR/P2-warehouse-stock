"""T15 — matriz RBAC como datos y cobertura del inventario real de rutas.

Cubre REQ-RBAC-001/002/006/010: los códigos, defaults fijos PA/OA,
iniciales y techos SZ/TC, y `ROUTE_PERMISSIONS` deben coincidir con Annex
A-v4 de `spec.md`; toda ruta registrada debe tener regla explícita o ser
pública (AC-RBAC-006.1).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from app.auth import permissions as p

pytestmark = pytest.mark.critical

_SPEC_PATH = (
    Path(__file__).resolve().parents[2]
    / "openspec"
    / "changes"
    / "archive"
    / "2026-11-s01-identidad-tenant-rbac"
    / "spec.md"
)

_ROW_PERMISSIONS: dict[str, tuple[str, ...]] = {
    "R01": (p.Permission.PLATAFORMA_ADMIN,),
    "R02": (p.Permission.PLATAFORMA_ADMIN,),
    "R03": (p.Permission.PLATAFORMA_ADMIN,),
    "R04": (p.Permission.AUDITORIA_CENTRAL_VER,),
    "R05": (p.Permission.AUDITORIA_ORG_VER,),
    "R06": (p.Permission.USUARIOS_ADMIN,),
    "R07": (p.Permission.USUARIOS_ADMIN,),
    "R08": (p.Permission.PERMISOS_ADMIN,),
    "R09": (p.Permission.PERMISOS_ADMIN,),
    "R10": (p.Permission.INV_GENERAL_VER,),
    "R11": (p.Permission.INV_FO_VER,),
    "R12": (p.Permission.INV_STOCK_ADMIN,),
    "R13": (p.Permission.CATALOGO_VER,),
    "R14": (p.Permission.CATALOGO_ADMIN,),
    "R15": (p.Permission.UNIDADES_VER,),
    "R16": (p.Permission.UNIDADES_ADMIN,),
    "R17": (p.Permission.UNIDAD_INV_VER,),
    "R18": (p.Permission.UNIDAD_CONFIG_WRITE,),
    "R19": (p.Permission.TRANSFERENCIAS_OPERAR,),
    "R20": (p.Permission.MOVIMIENTO_CANCELAR,),
    "R21": (p.Permission.CONSUMO_VER,),
    "R22": (p.Permission.CONSUMO_OPERAR,),
    "R23": (p.Permission.ACTIVIDADES_VER,),
    "R24": (p.Permission.ACTIVIDADES_CREAR,),
    "R25": (p.Permission.REFERENCIA_VER,),
    "R26": (p.Permission.REFERENCIA_WRITE,),
    "R27": (p.Permission.REPORTES_VER,),
    "R28": (p.Permission.AUDITORIA_OP_VER,),
}

_ROWS_SIN_PERMISO = {"R29", "R30", "R31"}

# S06 spec.md, REQ-SEC-001: fijo para OA e inicial y configurable para SZ/TC.
_S06_DELTA = {"metricas.ver"}


def _cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _clean(cell: str) -> str:
    return cell.replace("*", "").strip()


def _permitido_pa_oa(cell: str) -> bool:
    return _clean(cell).startswith("✓")


def _permitido_config(cell: str) -> bool:
    clean = _clean(cell)
    return bool(clean) and not clean.startswith("—")


def _seccion(texto: str, inicio: str, fin: str) -> str:
    return texto.split(inicio, 1)[1].split(fin, 1)[0]


def _matriz() -> dict[str, list[str]]:
    texto = _SPEC_PATH.read_text(encoding="utf-8")
    seccion = _seccion(texto, "### 12.1 Matrix", "### 12.2")
    filas: dict[str, list[str]] = {}
    for linea in seccion.splitlines():
        if not linea.strip().startswith("| R"):
            continue
        celdas = _cells(linea)
        if len(celdas) != 8:
            continue
        filas[celdas[0]] = celdas
    return filas


def _registro() -> list[list[str]]:
    texto = _SPEC_PATH.read_text(encoding="utf-8")
    seccion = _seccion(texto, "### 12.2 Register", "### 12.3")
    filas: list[list[str]] = []
    for linea in seccion.splitlines():
        if not linea.strip().startswith("| N-"):
            continue
        celdas = _cells(linea)
        if len(celdas) == 8:
            filas.append(celdas)
    return filas


def test_annex_a_v4_matrix_equals_permission_data() -> None:
    """AC-P09-A base: la matriz §12.1 coincide rol a rol con los datos."""
    filas = _matriz()
    assert set(filas) == set(_ROW_PERMISSIONS) | _ROWS_SIN_PERMISO

    esperado_default: dict[str, set[str]] = {
        p.ROLE_PA: set(),
        p.ROLE_OA: set(),
    }
    esperado_inicial: dict[str, set[str]] = {
        p.ROLE_SZ: set(),
        p.ROLE_TC: set(),
    }
    esperado_techo: dict[str, set[str]] = {
        p.ROLE_SZ: set(),
        p.ROLE_TC: set(),
    }

    for row_id, celdas in filas.items():
        pa, oa, sz_ini, sz_tec, tc_ini, tc_tec = celdas[2:8]
        if row_id in _ROWS_SIN_PERMISO:
            assert not _permitido_pa_oa(pa)
            assert not _permitido_pa_oa(oa)
            assert not _permitido_config(sz_ini)
            assert not _permitido_config(sz_tec)
            assert not _permitido_config(tc_ini)
            assert not _permitido_config(tc_tec)
            continue
        codigos = _ROW_PERMISSIONS[row_id]
        for codigo in codigos:
            if _permitido_pa_oa(pa):
                esperado_default[p.ROLE_PA].add(codigo)
            if _permitido_pa_oa(oa):
                esperado_default[p.ROLE_OA].add(codigo)
            if _permitido_config(sz_ini):
                esperado_inicial[p.ROLE_SZ].add(codigo)
            if _permitido_config(sz_tec):
                esperado_techo[p.ROLE_SZ].add(codigo)
            if _permitido_config(tc_ini):
                esperado_inicial[p.ROLE_TC].add(codigo)
            if _permitido_config(tc_tec):
                esperado_techo[p.ROLE_TC].add(codigo)

    assert esperado_default[p.ROLE_PA] == set(
        p.ROLE_DEFAULT_PERMISSIONS[p.ROLE_PA]
    )
    assert esperado_default[p.ROLE_OA] | _S06_DELTA == set(
        p.ROLE_DEFAULT_PERMISSIONS[p.ROLE_OA]
    )
    assert esperado_inicial[p.ROLE_SZ] | _S06_DELTA == set(
        p.ROLE_INITIAL_PERMISSIONS[p.ROLE_SZ]
    )
    assert esperado_techo[p.ROLE_SZ] | _S06_DELTA == set(
        p.ROLE_CEILING_PERMISSIONS[p.ROLE_SZ]
    )
    assert esperado_inicial[p.ROLE_TC] | _S06_DELTA == set(
        p.ROLE_INITIAL_PERMISSIONS[p.ROLE_TC]
    )
    assert esperado_techo[p.ROLE_TC] | _S06_DELTA == set(
        p.ROLE_CEILING_PERMISSIONS[p.ROLE_TC]
    )


def test_register_initial_values_equal_data() -> None:
    """AC-P09-A: los 14 valores Q5 + catálogo «Ver» (§12.2) son los iniciales."""
    filas = _registro()
    sz_ids = {fila[0] for fila in filas if fila[1] == p.ROLE_SZ}
    tc_ids = {fila[0] for fila in filas if fila[1] == p.ROLE_TC}
    assert sz_ids == {f"N-SZ-{i}" for i in range(1, 8)}
    assert tc_ids == {f"N-TC-{i}" for i in range(1, 10)}

    esperado: dict[str, set[str]] = {
        p.ROLE_SZ: set(),
        p.ROLE_TC: set(),
    }
    for fila in filas:
        role, row_id, initial, ceiling = (
            fila[1],
            fila[2],
            fila[5],
            fila[6],
        )
        if role not in {p.ROLE_SZ, p.ROLE_TC}:
            continue
        codigos = _ROW_PERMISSIONS[row_id]
        assert len(codigos) == 1
        codigo = codigos[0]
        assert _permitido_config(initial), (row_id, initial)
        assert _permitido_config(ceiling), (row_id, ceiling)
        esperado[role].add(codigo)

    assert esperado[p.ROLE_SZ] | _S06_DELTA == set(
        p.ROLE_INITIAL_PERMISSIONS[p.ROLE_SZ]
    )
    assert esperado[p.ROLE_TC] | _S06_DELTA == set(
        p.ROLE_INITIAL_PERMISSIONS[p.ROLE_TC]
    )


def test_permission_data_integrity() -> None:
    assert len(p.ALL_PERMISSIONS) == 25
    assert p.VALID_ROLES == set(p.ROLE_DEFAULT_PERMISSIONS)
    assert p.VALID_ROLES == set(p.VALID_ROLES)
    for role, codes in p.ROLE_DEFAULT_PERMISSIONS.items():
        assert codes <= p.ALL_PERMISSIONS, role
    for role, codes in p.ROLE_INITIAL_PERMISSIONS.items():
        assert codes <= p.ALL_PERMISSIONS, role
        assert codes <= p.ROLE_CEILING_PERMISSIONS[role], role
    for role, codes in p.ROLE_CEILING_PERMISSIONS.items():
        assert codes <= p.ALL_PERMISSIONS, role

    assert p.permissions_for_role(p.ROLE_SZ) == p.ROLE_INITIAL_PERMISSIONS[
        p.ROLE_SZ
    ]
    assert p.permissions_for_role(p.ROLE_TC) == p.ROLE_INITIAL_PERMISSIONS[
        p.ROLE_TC
    ]
    assert p.permissions_for_role("desconocido") == frozenset()

    assert p.effective_permissions(p.ROLE_SZ) == p.ROLE_INITIAL_PERMISSIONS[
        p.ROLE_SZ
    ]
    con_lectura = p.effective_permissions(
        p.ROLE_SZ, {p.Permission.INV_GENERAL_VER}
    )
    assert p.Permission.INV_GENERAL_VER in con_lectura
    sin_admin = p.effective_permissions(
        p.ROLE_SZ, {p.Permission.INV_STOCK_ADMIN}
    )
    assert p.Permission.INV_STOCK_ADMIN not in sin_admin
    assert p.effective_permissions(
        p.ROLE_PA, {p.Permission.INV_GENERAL_VER}
    ) == p.ROLE_DEFAULT_PERMISSIONS[p.ROLE_PA]

    assert p.route_permissions("get", "/api/v1/catalogo") == frozenset(
        {p.Permission.CATALOGO_VER}
    )
    assert p.route_permissions("GET", "/api/v1/no-existe") is None
    assert p.is_public_route("POST", "/api/v1/auth/login") is True
    assert p.is_public_route("GET", "/api/v1/health") is True
    assert p.is_public_route("GET", "/api/v1/catalogo") is False
    assert p.PUBLIC_ROUTES == {
        ("POST", "/api/v1/auth/login"),
        ("GET", "/api/v1/health"),
    }

    for key, codes in p.ROUTE_PERMISSIONS.items():
        assert codes, key
        assert codes <= p.ALL_PERMISSIONS, key


def test_route_inventory_covered() -> None:
    """AC-RBAC-006.1: toda ruta real tiene regla explícita o es pública."""
    from app.main import app

    spec = app.openapi()
    reales: set[tuple[str, str]] = set()
    for path, operations in spec["paths"].items():
        for method in operations:
            if method.lower() in {"get", "post", "put", "patch", "delete"}:
                reales.add((method.upper(), path))

    cubiertas = (
        set(p.ROUTE_PERMISSIONS)
        | set(p.PUBLIC_ROUTES)
        | set(p.AUTHENTICATED_ROUTES)
    )
    faltantes = reales - cubiertas
    assert faltantes == set(), faltantes

    sobrantes = set(p.ROUTE_PERMISSIONS) - reales
    assert sobrantes == set(), sobrantes

    assert len(reales) >= 41
    for key in reales:
        if key in p.PUBLIC_ROUTES or key in p.AUTHENTICATED_ROUTES:
            assert key not in p.ROUTE_PERMISSIONS
        else:
            assert key in p.ROUTE_PERMISSIONS
