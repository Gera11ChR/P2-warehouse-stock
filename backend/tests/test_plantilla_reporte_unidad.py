"""Servicio PlantillaReporteUnidad — RF-1/4/5/6/11/12
(paquete 2026-10-28-reportes-inventario-referencia).

Pruebas "golden" de la inyección sobre las plantillas corporativas
`REPORTE INVENTARIO.xlsx` y `REPORTE REFERENCIA.xlsx`: jamás desde cero,
conservando estilos, celdas combinadas y el logo embebido, incluso al
desbordar las 16 filas base (10–25).
"""

import hashlib
import io
import zipfile
from datetime import date
from decimal import Decimal
from typing import Any, cast

import pytest
from openpyxl import load_workbook
from openpyxl.worksheet.cell_range import CellRange
from openpyxl.worksheet.worksheet import Worksheet

from app.services import plantilla_reporte_unidad as pru
from app.services.plantilla_reporte_unidad import LineaReporte

TIPOS = ["inventario", "referencia"]

CAPACIDAD = 16
PRIMERA = 10
INSERCION = 26
MERGES_BASE = 19  # B9:D9 + B10:D10..B26:D26 + A27:E27


def _plantilla(tipo: str) -> Worksheet:
    return cast(
        Worksheet,
        load_workbook(pru.TEMPLATES_DIR / pru._PLANTILLAS[tipo]).active,
    )


def _generar(tipo: str, n: int) -> tuple[bytes, Worksheet]:
    lineas = [LineaReporte(Decimal(i + 1), f"MATERIAL {i}", "PZ") for i in range(n)]
    data = pru.generar_reporte_unidad(
        tipo=cast(pru.TipoReporteUnidad, tipo),
        fecha=date(2026, 10, 28),
        lineas=lineas,
    )
    return data, cast(Worksheet, load_workbook(io.BytesIO(data)).active)


@pytest.mark.parametrize("tipo", TIPOS)
def test_las_plantillas_corporativas_no_se_modifican(tipo: str) -> None:
    ruta = pru.TEMPLATES_DIR / pru._PLANTILLAS[tipo]
    antes = hashlib.sha256(ruta.read_bytes()).hexdigest()
    _generar(tipo, 40)
    assert hashlib.sha256(ruta.read_bytes()).hexdigest() == antes


@pytest.mark.parametrize("tipo", TIPOS)
def test_inyeccion_sobre_plantilla_conserva_estilo_merges_y_logo(
    tipo: str,
) -> None:
    data, ws = _generar(tipo, 3)
    orig = _plantilla(tipo)

    # Viene de la plantilla (no de cero): encabezado, título y firmas.
    assert ws["A9"].value == "CANT."
    assert ws["B9"].value == "U.M."
    assert ws["E9"].value == "DESCRIPCION"
    assert ws["E4"].value == orig["E4"].value  # el título no se toca

    # Fecha (RF-4) y datos inyectados en CANT. (A), U.M. (B:D) y
    # DESCRIPCION (E) — RF-5.
    assert ws["A6"].value == "FECHA: 28 / OCTUBRE / 2026"
    assert ws.cell(row=PRIMERA, column=1).value == 1
    assert ws.cell(row=PRIMERA, column=2).value == "PZ"
    assert ws.cell(row=PRIMERA, column=5).value == "MATERIAL 0"

    # Merges idénticos a la plantilla; encabezado y firma intactos.
    assert {str(r) for r in ws.merged_cells.ranges} == {
        str(r) for r in orig.merged_cells.ranges
    }
    for coord in ("A6", "A9", "E9", "E4"):
        a, b = orig[coord], ws[coord]
        assert (
            a.font.sz, a.font.b, a.fill.fgColor.rgb, a.border.left.style
        ) == (b.font.sz, b.font.b, b.fill.fgColor.rgb, b.border.left.style)

    # Logo embebido conservado (archivo de media + ancla).
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert any(
            n.startswith("xl/media/") and n.endswith(".png") for n in z.namelist()
        )
    assert len(cast(Any, ws)._images) == 1
    ancla = cast(Any, ws)._images[0].anchor
    oancla = cast(Any, orig)._images[0].anchor
    assert (ancla._from.col, ancla._from.row) == (
        oancla._from.col,
        oancla._from.row,
    )
    assert (ancla.ext.width, ancla.ext.height) == (
        oancla.ext.width,
        oancla.ext.height,
    )


@pytest.mark.parametrize("tipo", TIPOS)
@pytest.mark.parametrize("exceso", [1, 5, 25])
def test_desborde_inserta_filas_y_desplaza_separador_y_firmas(
    tipo: str, exceso: int
) -> None:
    n = CAPACIDAD + exceso
    data, ws = _generar(tipo, n)
    orig = _plantilla(tipo)

    # Todas las líneas quedan escritas, sin huecos.
    for i in range(n):
        assert ws.cell(row=PRIMERA + i, column=1).value == i + 1
        assert ws.cell(row=PRIMERA + i, column=2).value == "PZ"
        assert ws.cell(row=PRIMERA + i, column=5).value == f"MATERIAL {i}"

    # Merges (RF-6): 19 base + n; los de la plantilla bajo la inserción se
    # desplazan `exceso` filas y cada fila nueva tiene su combinación B:D.
    esperados = set()
    for r in orig.merged_cells.ranges:
        cr = CellRange(str(r))
        if cr.min_row >= INSERCION:
            cr.shift(row_shift=exceso)
        esperados.add(cr.coord)
    for k in range(exceso):
        esperados.add(f"B{INSERCION + k}:D{INSERCION + k}")
    assert {str(r) for r in ws.merged_cells.ranges} == esperados
    assert len(ws.merged_cells.ranges) == MERGES_BASE + exceso

    # Separador y firma desplazados intactos (valor, altura y merge).
    for fila in range(INSERCION, orig.max_row + 1):
        for col in range(1, orig.max_column + 1):
            a = orig.cell(row=fila, column=col)
            b = ws.cell(row=fila + exceso, column=col)
            if isinstance(a.value, str):
                assert b.value == a.value
        assert (
            ws.row_dimensions[fila + exceso].height
            == orig.row_dimensions[fila].height
        )
    firma = 27 + exceso
    assert f"A{firma}:E{firma}" in {str(r) for r in ws.merged_cells.ranges}
    assert ws.row_dimensions[firma].height == orig.row_dimensions[27].height

    # Estilo de las filas nuevas = estilo de la fila de datos 10.
    estilo = ws.cell(row=PRIMERA, column=1)
    for fila in range(PRIMERA, PRIMERA + n):
        for col in (1, 2, 5):
            c = ws.cell(row=fila, column=col)
            assert c.border.bottom.style == "thin"
            assert c.alignment.horizontal == "center"
            assert (c.font.sz, c.font.b, c.number_format) == (
                estilo.font.sz,
                estilo.font.b,
                estilo.number_format,
            )
        assert ws.row_dimensions[fila].height == ws.row_dimensions[PRIMERA].height

    # El logo sigue embebido y anclado en su posición original.
    assert len(cast(Any, ws)._images) == 1
    assert (
        cast(Any, ws)._images[0].anchor._from.row
        == cast(Any, orig)._images[0].anchor._from.row
    )
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert any(n.startswith("xl/media/") for n in z.namelist())


@pytest.mark.parametrize("tipo", TIPOS)
def test_cero_lineas_genera_libro_valido_solo_con_fecha(tipo: str) -> None:
    data, ws = _generar(tipo, 0)
    assert ws["A6"].value == "FECHA: 28 / OCTUBRE / 2026"
    assert {str(r) for r in ws.merged_cells.ranges} == {
        str(r) for r in _plantilla(tipo).merged_cells.ranges
    }
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert any(n.startswith("xl/media/") for n in z.namelist())


@pytest.mark.parametrize("tipo", TIPOS)
def test_1000_lineas_generan_libro_valido(tipo: str) -> None:
    exceso = 1000 - CAPACIDAD
    data, ws = _generar(tipo, 1000)
    assert ws.cell(row=PRIMERA, column=1).value == 1
    assert ws.cell(row=PRIMERA + 999, column=5).value == "MATERIAL 999"
    assert len(ws.merged_cells.ranges) == MERGES_BASE + exceso
    firma = 27 + exceso
    assert f"A{firma}:E{firma}" in {str(r) for r in ws.merged_cells.ranges}
    # Abre sin errores y conserva el logo.
    assert len(cast(Any, ws)._images) == 1


def test_limite_de_lineas_se_rechaza_sin_tocar_el_sistema_de_archivos() -> None:
    ruta = pru.TEMPLATES_DIR / pru._PLANTILLAS["inventario"]
    antes = hashlib.sha256(ruta.read_bytes()).hexdigest()
    lineas = [LineaReporte(Decimal(1), "X", None)] * 1001
    with pytest.raises(ValueError):
        pru.generar_reporte_unidad(
            tipo="inventario", fecha=date(2026, 10, 28), lineas=lineas
        )
    assert hashlib.sha256(ruta.read_bytes()).hexdigest() == antes


@pytest.mark.parametrize(
    "descripcion,u_m",
    [
        ("=cmd|' /C calc'!A0", "@x"),
        ("+1+1", "-2"),
        ("@SUM(A1)", "=EVIL()"),
        ("  =HYPERLINK()", "normal"),
    ],
)
def test_celda_maliciosa_se_escribe_como_texto_no_como_formula(
    descripcion: str, u_m: str
) -> None:
    data, ws = _generar_especial(descripcion, u_m)
    assert ws["E10"].data_type == "s"
    assert ws["E10"].value.startswith("'")
    if u_m.lstrip().startswith(("=", "+", "-", "@")):
        assert ws["B10"].data_type == "s"
        assert ws["B10"].value.startswith("'")
    else:
        assert ws["B10"].value == u_m
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert b"<f>" not in z.read("xl/worksheets/sheet1.xml")


def _generar_especial(descripcion: str, u_m: str | None) -> tuple[bytes, Worksheet]:
    lineas = [LineaReporte(Decimal(1), descripcion, u_m)]
    data = pru.generar_reporte_unidad(
        tipo="inventario", fecha=date(2026, 10, 28), lineas=lineas
    )
    return data, cast(Worksheet, load_workbook(io.BytesIO(data)).active)


def test_caracteres_de_control_eliminados() -> None:
    data, ws = _generar_especial("MATERIAL\x01X\x02", None)
    assert ws["E10"].value == "MATERIALX"


def test_texto_normal_no_se_modifica() -> None:
    data, ws = _generar_especial("Cable coaxial", "CARRETE (1 KM)")
    assert ws["E10"].value == "Cable coaxial"
    assert ws["B10"].value == "CARRETE (1 KM)"


def test_cantidad_decimal_transportada_sin_redondeo() -> None:
    lineas = [LineaReporte(Decimal("1.234"), "X", None)]
    data = pru.generar_reporte_unidad(
        tipo="inventario", fecha=date(2026, 10, 28), lineas=lineas
    )
    ws = cast(Worksheet, load_workbook(io.BytesIO(data)).active)
    assert Decimal(str(ws.cell(row=PRIMERA, column=1).value)) == Decimal("1.234")


def test_u_m_nula_se_escribe_vacia_sin_inventar_valor() -> None:
    data, ws = _generar_especial("Material sin unidad", None)
    assert ws["B10"].value is None


@pytest.mark.parametrize("tipo", TIPOS)
def test_filas_no_usadas_conservan_estilo_de_plantilla(tipo: str) -> None:
    _, ws = _generar(tipo, 3)
    orig = _plantilla(tipo)
    for fila in (13, 25):
        for col in (1, 2, 5):
            a, b = orig.cell(row=fila, column=col), ws.cell(row=fila, column=col)
            assert (a.border.bottom.style, a.alignment.horizontal) == (
                b.border.bottom.style,
                b.alignment.horizontal,
            )


def test_tipo_desconocido_no_toca_el_sistema_de_archivos() -> None:
    with pytest.raises(ValueError):
        pru.generar_reporte_unidad(
            tipo="../../etc/passwd",  # type: ignore[arg-type]
            fecha=date(2026, 10, 28),
            lineas=[],
        )
