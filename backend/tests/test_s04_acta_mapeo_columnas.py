"""Protege el mapeo de columnas de las actas Normal y Extenso (REQ-ACTA-001)."""

import hashlib
import io
from datetime import date
from decimal import Decimal

import pytest
from openpyxl import load_workbook

from app.services import plantilla_reporte as pr
from app.services.plantilla_reporte import LineaActa

# Fila de encabezado y primera fila de datos por formato.
GEOMETRIAS = {
    "normal": (9, 10),
    "extenso": (8, 9),
}


@pytest.mark.parametrize("formato", ["normal", "extenso"])
def test_mapeo_columnas_acta(formato: pr.FormatoActa) -> None:
    encabezado, primera_fila = GEOMETRIAS[formato]
    ruta = pr.TEMPLATES_DIR / pr._PLANTILLAS[formato]
    huella_original = hashlib.sha256(ruta.read_bytes()).hexdigest()

    plantilla = load_workbook(ruta)
    hoja = plantilla.active
    assert hoja is not None
    assert hoja[f"A{encabezado}"].value == "CANT."
    assert hoja[f"B{encabezado}"].value == "U.M."
    assert hoja[f"E{encabezado}"].value == "DESCRIPCION"
    assert f"B{encabezado}:D{encabezado}" in hoja.merged_cells

    linea = LineaActa(
        cantidad=Decimal("7.125"),
        u_m="UM-SENTINELA",
        descripcion="DESCRIPCION-SENTINELA",
    )
    data = pr.generar_acta(
        tipo="ENTREGA", formato=formato, fecha=date(2031, 7, 19), lineas=[linea]
    )
    acta = load_workbook(io.BytesIO(data)).active
    assert acta is not None
    cantidad = acta[f"A{primera_fila}"]
    assert cantidad.data_type == "n"
    assert Decimal(str(cantidad.value)) == linea.cantidad
    assert acta[f"B{primera_fila}"].value == linea.u_m
    assert acta[f"E{primera_fila}"].value == linea.descripcion
    assert f"B{primera_fila}:D{primera_fila}" in acta.merged_cells
    assert hashlib.sha256(ruta.read_bytes()).hexdigest() == huella_original
