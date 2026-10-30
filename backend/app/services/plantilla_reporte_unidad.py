"""Servicio `PlantillaReporteUnidad` — actas XLSX de INVENTARIO y REFERENCIA
por Unidad (paquete 2026-10-28-reportes-inventario-referencia).

REGLAS (RF-1/4/5/6/11):
  * El backend NUNCA genera un workbook desde cero: SIEMPRE carga
    `REPORTE INVENTARIO.xlsx` o `REPORTE REFERENCIA.xlsx` de
    `backend/app/templates/` con openpyxl e INYECTA datos en sus celdas,
    conservando estilos, celdas combinadas y el logo embebido (requiere
    Pillow).
  * Las rutas de plantilla son CONSTANTES del servidor: ningún dato de
    usuario participa en la construcción de rutas (anti path traversal).
  * Desborde (RF-6): si las líneas exceden las 16 filas base (10–25), se
    insertan filas ANTES de la fila 26 reutilizando
    `plantilla_reporte.insertar_filas_de_datos` (desplaza celdas, merges,
    alturas e imágenes ancladas bajo el punto de inserción) y copiando
    estilo, altura y combinación B:D de la fila 10. `insert_rows` de
    openpyxl no mueve merges, alturas ni anclas de imagen.
  * Mapeo (RF-5): CANT.→A, U.M.→B:D (combinada), DESCRIPCION→E, respetando
    los encabezados rotulados de la plantilla (A9=CANT., B9:D9=U.M.,
    E9=DESCRIPCION). NUNCA se escribe una columna de categoría.
  * Fecha (RF-4): `A6` recibe `FECHA: DD / MES / AAAA`.
  * Sanitización (RF-11): todo texto inyectado se limpia de caracteres de
    control no permitidos por XLSX y se neutraliza la inyección de fórmulas
    (OWASP) reutilizando `plantilla_reporte.sanitizar_celda`.
  * Solo lectura: las cantidades llegan ya calculadas por SQL; aquí solo se
    transportan a celdas (cero aritmética de stock).
"""

import io
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Literal, Sequence, cast

from openpyxl import load_workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.worksheet.worksheet import Worksheet

from app.services.plantilla_reporte import (
    Geometria,
    formatear_fecha,
    insertar_filas_de_datos,
    sanitizar_celda,
)

TipoReporteUnidad = Literal["inventario", "referencia"]

# Límite defensivo de líneas por documento XLSX (RF-10, plan D-1/D-11):
# evita workbooks gigantes y el coste O(n) de la inserción de filas. El
# router lo convierte en 422; aquí actúa como defensa en profundidad.
MAX_LINEAS_XLSX = 1000

# ── Constantes del servidor (jamás derivadas de input de usuario) ─────────
TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
_PLANTILLAS: dict[str, str] = {
    "inventario": "REPORTE INVENTARIO.xlsx",
    "referencia": "REPORTE REFERENCIA.xlsx",
}

# Geometría de las plantillas (verificada con openpyxl contra los XLSX
# corporativos): encabezado en 9, 16 filas de datos (10–25), separador sin
# bordes en 26, bloque de firmas en 27, título en E4 y fecha en A6.
_GEOMETRIA = Geometria(
    primera_fila=10,
    ultima_fila=25,
    fila_estilo=10,
    celda_titulo="E4",
    celda_fecha="A6",
)

_COL_CANT = 1  # A
_COL_UM_INI = 2  # B (combinada B:D)
_COL_UM_FIN = 4  # D
_COL_DESC = 5  # E


@dataclass(frozen=True)
class LineaReporte:
    """Línea ya resuelta del documento: (cantidad, descripción, U.M.).

    `cantidad` es Decimal (RF-12: hasta 3 decimales); para INVENTARIO es el
    stock actual de la Unidad y para REFERENCIA la cantidad semanal."""

    cantidad: Decimal
    descripcion: str
    u_m: str | None


def _sanitizar_texto(valor: str | None) -> str | None:
    """Limpia caracteres de control ilegales en XLSX y neutraliza la
    inyección de fórmulas (RF-11). Los valores numéricos no pasan por
    aquí."""
    if valor is None:
        return None
    limpio = ILLEGAL_CHARACTERS_RE.sub("", valor)
    return sanitizar_celda(limpio)


def generar_reporte_unidad(
    *,
    tipo: TipoReporteUnidad,
    fecha: date,
    lineas: Sequence[LineaReporte],
) -> bytes:
    """Genera el XLSX del acta de Inventario o Referencia inyectando datos
    sobre la plantilla corporativa (nunca desde cero) y devuelve los bytes
    del archivo.

    * `tipo`: 'inventario' o 'referencia' (plantilla corporativa propia).
    * Desborde (RF-6): con más de 16 líneas se insertan filas copiando el
      estilo de la fila 10; el separador y las firmas se desplazan hacia
      abajo intactos.
    * `len(lineas) > MAX_LINEAS_XLSX` levanta ValueError (el router lo
      traduce a 422 antes de llamar).
    """
    if tipo not in _PLANTILLAS:  # defensa: tipo validado por el router
        raise ValueError(f"Tipo de reporte no soportado: {tipo!r}")
    if len(lineas) > MAX_LINEAS_XLSX:  # defensa en profundidad (RF-10)
        raise ValueError(
            f"El reporte excede el límite de {MAX_LINEAS_XLSX} líneas"
        )

    geo = _GEOMETRIA
    wb = load_workbook(TEMPLATES_DIR / _PLANTILLAS[tipo])
    ws = cast(Worksheet, wb.active)

    capacidad = geo.ultima_fila - geo.primera_fila + 1  # 16
    exceso = len(lineas) - capacidad
    if exceso > 0:
        insertar_filas_de_datos(
            ws,
            geo,
            geo.ultima_fila + 1,
            exceso,
            col_desde=_COL_CANT,
            col_hasta=_COL_DESC,
            col_merge_ini=_COL_UM_INI,
            col_merge_fin=_COL_UM_FIN,
        )

    ws[geo.celda_fecha] = formatear_fecha(fecha)

    for i, linea in enumerate(lineas):
        fila = geo.primera_fila + i
        ws.cell(row=fila, column=_COL_CANT, value=linea.cantidad)
        ws.cell(row=fila, column=_COL_UM_INI, value=_sanitizar_texto(linea.u_m))
        ws.cell(
            row=fila, column=_COL_DESC, value=_sanitizar_texto(linea.descripcion)
        )

    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
