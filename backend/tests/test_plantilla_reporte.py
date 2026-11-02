"""Servicio PlantillaReporte — REQ-P2-REP-001/002/004/006/007.

Verifica que el XLSX se obtiene INYECTANDO datos sobre las plantillas
corporativas (jamás desde cero), conservando estilos, celdas combinadas y el
logo embebido, incluso al desbordar las filas de la plantilla.

Trazabilidad del cambio 2026-10-30-reportes-inventario-referencia-paridad:

  * RF-1 [REQ-REPACTA-001]: CANT. en ``A``, U.M. en ``B:D`` y
    DESCRIPCIÓN en ``E``.
  * RF-2 [REQ-REPACTA-002]: fecha en ``A6`` (Normal) y ``A5`` (Extenso).
  * RF-3 [REQ-REPACTA-003]: título CONSUMO en ``A2`` (Normal) y ``B2``
    (Extenso); ENTREGA lo conserva intacto.
  * RF-4 [REQ-REPACTA-004]: desborde con estilo, altura y combinación
    ``B:D``, desplazando intactos los bloques inferiores (texto, merges,
    alturas e imagen anclada).
"""

import hashlib
import io
import zipfile
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, cast

import pytest
from openpyxl import load_workbook
from openpyxl.worksheet.cell_range import CellRange
from openpyxl.worksheet.worksheet import Worksheet

from app.services import plantilla_reporte as pr
from app.services.plantilla_reporte import LineaActa

FECHA_POR_DEFECTO = date(2026, 10, 2)

# Deliberadamente distinta de las fechas estáticas de las plantillas
# (28/SEPTIEMBRE/2026 y 25/AGOSTO/2026): demuestra que la fecha se inyecta.
FECHA_GOLDEN = date(2031, 7, 19)


@dataclass(frozen=True)
class GeometriaActa:
    """Geometría verificada de una plantilla de acta (``spec.md``)."""

    capacidad: int
    primera_fila: int
    insercion: int
    fila_encabezado: int
    celda_titulo: str
    celda_fecha: str


GEOMETRIAS: dict[str, GeometriaActa] = {
    "normal": GeometriaActa(
        capacidad=16,
        primera_fila=10,
        insercion=26,
        fila_encabezado=9,
        celda_titulo="A2",
        celda_fecha="A6",
    ),
    "extenso": GeometriaActa(
        capacidad=20,
        primera_fila=9,
        insercion=29,
        fila_encabezado=8,
        celda_titulo="B2",
        celda_fecha="A5",
    ),
}


# ── Helpers ────────────────────────────────────────────────────────────────


def _plantilla(formato: str) -> Worksheet:
    return cast(
        Worksheet,
        load_workbook(pr.TEMPLATES_DIR / pr._PLANTILLAS[formato]).active,
    )


def _generar(
    formato: str,
    n: int,
    tipo: str = "ENTREGA",
    fecha: date = FECHA_POR_DEFECTO,
) -> tuple[bytes, Worksheet]:
    lineas = [
        LineaActa(Decimal(i + 1), f"MATERIAL {i}", "PZ") for i in range(n)
    ]
    data = pr.generar_acta(
        tipo=cast(pr.TipoActa, tipo),
        formato=cast(pr.FormatoActa, formato),
        fecha=fecha,
        lineas=lineas,
    )
    return data, cast(Worksheet, load_workbook(io.BytesIO(data)).active)


def _merges(ws: Worksheet) -> set[str]:
    return {str(rango) for rango in ws.merged_cells.ranges}


def _merges_esperados(
    plantilla: Worksheet, insercion: int, exceso: int
) -> set[str]:
    """Merges de la plantilla con los de ``min_row >= insercion`` desplazados
    y la combinación ``B:D`` añadida a cada fila nueva (RF-4)."""
    esperados: set[str] = set()
    for rango in plantilla.merged_cells.ranges:
        cr = CellRange(str(rango))
        if exceso > 0 and cr.min_row >= insercion:
            cr.shift(row_shift=exceso)
        esperados.add(cr.coord)
    for k in range(exceso):
        esperados.add(f"B{insercion + k}:D{insercion + k}")
    return esperados


def _estilo(celda: Any) -> tuple[Any, ...]:
    return (
        celda.font.sz,
        celda.font.b,
        celda.fill.fgColor.rgb,
        celda.border.left.style,
        celda.alignment.horizontal,
    )


def _cantidad_es(valor: Any, esperado: Decimal) -> bool:
    """La cantidad debe ser numérica (nunca texto ni booleano)."""
    if isinstance(valor, bool) or not isinstance(valor, (int, float, Decimal)):
        return False
    return Decimal(str(valor)) == esperado


def _comprobar_logo(
    data: bytes, ws: Worksheet, plantilla: Worksheet
) -> None:
    """El logo se conserva embebido, con el mismo ancla y dimensiones."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        medias = [
            nombre
            for nombre in z.namelist()
            if nombre.startswith("xl/media/") and nombre.endswith(".png")
        ]
    assert len(medias) == 1
    assert len(cast(Any, ws)._images) == 1
    ancla = cast(Any, ws)._images[0].anchor
    ancla_original = cast(Any, plantilla)._images[0].anchor
    assert (ancla._from.col, ancla._from.row) == (
        ancla_original._from.col,
        ancla_original._from.row,
    )
    assert (ancla.ext.width, ancla.ext.height) == (
        ancla_original.ext.width,
        ancla_original.ext.height,
    )


# ── Pruebas existentes (mapeo enmendado a A / B:D / E) ─────────────────────


def test_pillow_instalado_requisito_para_conservar_el_logo() -> None:
    """Sin Pillow openpyxl descarta silenciosamente las imágenes: el test
    FALLA si la dependencia no está instalada (REQ de T2.1)."""
    import PIL  # noqa: F401

    _, ws = _generar("normal", 1)
    assert len(cast(Any, ws)._images) == 1


@pytest.mark.parametrize("formato", ["normal", "extenso"])
def test_las_plantillas_corporativas_no_se_modifican(formato: str) -> None:
    ruta = pr.TEMPLATES_DIR / pr._PLANTILLAS[formato]
    antes = hashlib.sha256(ruta.read_bytes()).hexdigest()
    _generar(formato, 30)
    assert hashlib.sha256(ruta.read_bytes()).hexdigest() == antes


@pytest.mark.parametrize("formato", ["normal", "extenso"])
def test_inyeccion_sobre_plantilla_conserva_estilo_merges_y_logo(
    formato: str,
) -> None:
    """RF-1 y RF-2: columnas ``A`` / ``B:D`` / ``E`` y fecha por formato."""
    geo = GEOMETRIAS[formato]
    data, ws = _generar(formato, 3)
    orig = _plantilla(formato)

    # Viene de la plantilla (no de cero): conserva su encabezado y firmas.
    textos = [
        c.value
        for row in ws.iter_rows()
        for c in row
        if isinstance(c.value, str)
    ]
    assert any("NOMBRE" in t and "FIRMA" in t for t in textos)

    # RF-3 (ENTREGA): el título se conserva en la celda propia del formato.
    # En Extenso la celda del título es B2; A2 está vacía y no debe usarse.
    titulo = ws[geo.celda_titulo]
    assert titulo.value == orig[geo.celda_titulo].value
    assert isinstance(titulo.value, str) and titulo.value
    if formato == "extenso":
        assert ws["A2"].value is None

    # RF-1: CANT. en A, U.M. en B (combinada B:D) y DESCRIPCIÓN en E.
    assert ws.cell(row=geo.primera_fila, column=1).value == 1
    assert ws.cell(row=geo.primera_fila, column=2).value == "PZ"
    assert ws.cell(row=geo.primera_fila, column=5).value == "MATERIAL 0"
    assert f"B{geo.primera_fila}:D{geo.primera_fila}" in _merges(ws)

    # RF-2: la fecha va en la celda propia del formato (A6 Normal, A5
    # Extenso); A5 permanece vacía en Normal, donde es una celda obsoleta.
    assert ws[geo.celda_fecha].value == pr.formatear_fecha(FECHA_POR_DEFECTO)
    if formato == "normal":
        assert ws["A5"].value is None

    # Merges idénticos a la plantilla; estilo de título, fecha y encabezado.
    assert _merges(ws) == _merges(orig)
    for coord in (
        geo.celda_titulo,
        geo.celda_fecha,
        f"A{geo.fila_encabezado}",
    ):
        assert _estilo(orig[coord]) == _estilo(ws[coord])

    # Logo embebido conservado (archivo de media + ancla).
    _comprobar_logo(data, ws, orig)


@pytest.mark.parametrize("formato", ["normal", "extenso"])
@pytest.mark.parametrize("exceso", [1, 5, 25])
def test_desborde_inserta_filas_y_desplaza_firmas_merges_y_logo(
    formato: str, exceso: int
) -> None:
    """RF-4: el desborde inserta filas con estilo/altura/merge B:D y
    desplaza intactos firmas, colaboradores, merges, alturas y logo."""
    geo = GEOMETRIAS[formato]
    n = geo.capacidad + exceso
    ruta = pr.TEMPLATES_DIR / pr._PLANTILLAS[formato]
    hash_antes = hashlib.sha256(ruta.read_bytes()).hexdigest()
    data, ws = _generar(formato, n)
    # La plantilla corporativa es inmutable: generarla no la reescribe.
    assert hashlib.sha256(ruta.read_bytes()).hexdigest() == hash_antes
    orig = _plantilla(formato)

    # Todas las líneas quedan escritas, sin huecos:
    # A = cantidad (numérica), B = U.M. ("PZ"), E = descripción.
    for i in range(n):
        fila = geo.primera_fila + i
        assert _cantidad_es(ws.cell(row=fila, column=1).value, Decimal(i + 1))
        assert ws.cell(row=fila, column=2).value == "PZ"
        assert ws.cell(row=fila, column=5).value == f"MATERIAL {i}"
        assert f"B{fila}:D{fila}" in _merges(ws)

    # Merges: los de la plantilla bajo la inserción se desplazan `exceso`
    # filas y cada fila nueva tiene su combinación B:D.
    assert _merges(ws) == _merges_esperados(orig, geo.insercion, exceso)

    # Los bloques de firma/colaboradores se desplazaron intactos.
    for fila in range(geo.insercion, orig.max_row + 1):
        for col in range(1, orig.max_column + 1):
            original = orig.cell(row=fila, column=col).value
            if isinstance(original, str):
                assert ws.cell(row=fila + exceso, column=col).value == original
        assert (
            ws.row_dimensions[fila + exceso].height
            == orig.row_dimensions[fila].height
        )

    # Estilo de las filas nuevas = estilo de las filas de datos (bordes).
    for fila in range(geo.primera_fila, geo.primera_fila + n):
        for col in (1, 2, 5):
            c = ws.cell(row=fila, column=col)
            assert c.border.bottom.style == "thin"
            assert c.alignment.horizontal == "center"

    # El logo sigue embebido y anclado en su posición original.
    _comprobar_logo(data, ws, orig)


@pytest.mark.parametrize("formato", ["normal", "extenso"])
def test_acta_de_consumo_ajusta_el_titulo(formato: str) -> None:
    """RF-3: CONSUMO reemplaza el título en A2 (Normal) o B2 (Extenso),
    conservando el estilo de la plantilla; ENTREGA lo deja intacto."""
    geo = GEOMETRIAS[formato]
    orig = _plantilla(formato)
    _, entrega = _generar(formato, 2)
    _, consumo = _generar(formato, 2, tipo="CONSUMO")

    # ENTREGA conserva el título de la plantilla.
    assert entrega[geo.celda_titulo].value == orig[geo.celda_titulo].value
    # CONSUMO lo reemplaza en la misma celda, con el estilo original.
    assert consumo[geo.celda_titulo].value == pr.TITULO_ACTA_CONSUMO
    assert _estilo(consumo[geo.celda_titulo]) == _estilo(
        orig[geo.celda_titulo]
    )
    if formato == "extenso":
        # En Extenso A2 no es la celda del título: no debe escribirse.
        assert consumo["A2"].value is None
    else:
        # En Normal A5 no es la celda de la fecha: no debe escribirse.
        assert consumo["A5"].value is None


def test_formato_fecha_en_espanol() -> None:
    assert pr.formatear_fecha(date(2026, 9, 28)) == "FECHA: 28 / SEPTIEMBRE / 2026"
    assert pr.formatear_fecha(date(2026, 1, 5)) == "FECHA: 05 / ENERO / 2026"


@pytest.mark.parametrize(
    "valor,esperado",
    [
        ("=cmd|' /C calc'!A0", "'=cmd|' /C calc'!A0"),
        ("+1+1", "'+1+1"),
        ("-2", "'-2"),
        ("@SUM(A1)", "'@SUM(A1)"),
        ("  =HYPERLINK()", "'  =HYPERLINK()"),
        ("Cable normal", "Cable normal"),
        (7, 7),
        (None, None),
    ],
)
def test_sanitizacion_anti_formula(valor, esperado) -> None:
    assert pr.sanitizar_celda(valor) == esperado


def test_celda_maliciosa_se_escribe_como_texto_no_como_formula() -> None:
    """RF-1 + sanitización: con el mapeo normativo B es U.M. y E es
    descripción, por lo que B10/E10 reciben el texto controlado."""
    lineas = [LineaActa(Decimal(1), "=cmd|' /C calc'!A0", "@x")]
    data = pr.generar_acta(
        tipo="ENTREGA", formato="normal", fecha=date(2026, 10, 2), lineas=lineas
    )
    ws = cast(Worksheet, load_workbook(io.BytesIO(data)).active)
    # B10 = U.M. sanitizada; E10 = descripción sanitizada.
    assert ws["B10"].value == "'@x"
    assert ws["E10"].value == "'=cmd|' /C calc'!A0"
    for coord in ("B10", "E10"):
        assert ws[coord].data_type == "s"
        assert ws[coord].value.startswith("'")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert b"<f>" not in z.read("xl/worksheets/sheet1.xml")


def test_nombre_de_archivo_sanitizado_y_solo_constantes() -> None:
    assert pr.nombre_archivo_acta("ENTREGA", "normal", date(2026, 10, 2)) == (
        "acta-entrega-normal-2026-10-02.xlsx"
    )
    peligroso = pr.sanitizar_nombre_archivo('../../etc/passwd"\r\nX: y')
    assert peligroso == "etc_passwd___X__y"
    assert not any(c in peligroso for c in '/\\"\r\n:')
    assert pr.sanitizar_nombre_archivo("...") == "acta"


def test_formato_desconocido_no_toca_el_sistema_de_archivos() -> None:
    """Las rutas son constantes del servidor: un formato arbitrario (p. ej.
    un intento de path traversal) se rechaza sin construir ninguna ruta."""
    with pytest.raises(ValueError):
        pr.generar_acta(
            tipo="ENTREGA",
            formato="../../etc/passwd",  # type: ignore[arg-type]
            fecha=date(2026, 10, 2),
            lineas=[],
        )


# ── Golden: casos límite de capacidad y desborde (RF-1..RF-4) ──────────────

CASOS_GOLDEN: tuple[tuple[str, int], ...] = (
    # Normal: capacidad 16.
    ("normal", 0),
    ("normal", 3),
    ("normal", 16),
    ("normal", 17),
    ("normal", 40),
    # Extenso: capacidad 20.
    ("extenso", 0),
    ("extenso", 3),
    ("extenso", 20),
    ("extenso", 21),
    ("extenso", 40),
)


@pytest.mark.parametrize(
    ("formato", "n"),
    CASOS_GOLDEN,
    ids=[f"{formato}-{n}-lineas" for formato, n in CASOS_GOLDEN],
)
def test_RF_1_RF_2_RF_3_RF_4_golden_limites_columnas_fecha_titulo_merges_alturas_logo_y_bloques(
    formato: str, n: int
) -> None:
    """RF-1..RF-4: casos límite Normal 0/3/16/17/40 y Extenso 0/3/20/21/40.

    Verifica encabezados, fecha y título por formato, columnas A / B:D / E,
    merges (incluido el desplazamiento por desborde), alturas, logo y el
    bloque inferior desplazado intacto.
    """
    geo = GEOMETRIAS[formato]
    orig = _plantilla(formato)
    fecha_texto = pr.formatear_fecha(FECHA_GOLDEN)
    exceso = max(0, n - geo.capacidad)

    # Ambas actas se generan para probar la fecha y el título sin excepción.
    for tipo in ("ENTREGA", "CONSUMO"):
        data, ws = _generar(formato, n, tipo=tipo, fecha=FECHA_GOLDEN)
        merges = _merges(ws)

        # (a) Encabezados intactos en la fila propia de la plantilla.
        fila_encabezado = geo.fila_encabezado
        assert ws.cell(row=fila_encabezado, column=1).value == "CANT."
        assert ws.cell(row=fila_encabezado, column=2).value == "U.M."
        assert ws.cell(row=fila_encabezado, column=5).value == "DESCRIPCION"
        assert f"B{fila_encabezado}:D{fila_encabezado}" in merges

        # (b) Fecha inyectada en la celda propia del formato.
        assert ws[geo.celda_fecha].value == fecha_texto

        # (c) Título: ENTREGA conserva el de la plantilla; CONSUMO lo cambia
        #     en la misma celda y nunca escribe en la celda obsoleta.
        celda_titulo = ws[geo.celda_titulo]
        if tipo == "ENTREGA":
            assert celda_titulo.value == orig[geo.celda_titulo].value
            assert isinstance(celda_titulo.value, str)
            assert "ENTREGA" in celda_titulo.value
        else:
            assert celda_titulo.value == pr.TITULO_ACTA_CONSUMO
            assert _estilo(celda_titulo) == _estilo(orig[geo.celda_titulo])
            if formato == "extenso":
                assert ws["A2"].value is None
        if formato == "normal":
            # A5 era la celda de fecha de la geometría anterior.
            assert ws["A5"].value is None

        # (d) Columnas por línea y combinación B:D en cada fila de datos.
        for i in range(n):
            fila = geo.primera_fila + i
            assert _cantidad_es(
                ws.cell(row=fila, column=1).value, Decimal(i + 1)
            )
            assert ws.cell(row=fila, column=2).value == "PZ"
            assert ws.cell(row=fila, column=5).value == f"MATERIAL {i}"
            assert f"B{fila}:D{fila}" in merges

        # (i) Cero líneas: no se escribe ninguna celda de datos.
        if n == 0:
            for fila in range(geo.primera_fila, geo.insercion):
                assert ws.cell(row=fila, column=1).value is None
                assert ws.cell(row=fila, column=2).value is None
                assert ws.cell(row=fila, column=5).value is None

        # (e) Merges exactos: plantilla intacta o desplazada + filas nuevas.
        assert merges == _merges_esperados(orig, geo.insercion, exceso)

        # (f) Alturas: filas de datos con la altura de la fila de estilo;
        #     sin desborde se conservan todas; con desborde, las filas en/bajo
        #     la inserción conservan su altura tras el desplazamiento.
        altura_datos = orig.row_dimensions[10].height
        for i in range(n):
            fila = geo.primera_fila + i
            assert ws.row_dimensions[fila].height == altura_datos
        if exceso:
            for fila in range(1, geo.insercion):
                assert (
                    ws.row_dimensions[fila].height
                    == orig.row_dimensions[fila].height
                )
            for fila in range(geo.insercion, orig.max_row + 1):
                assert (
                    ws.row_dimensions[fila + exceso].height
                    == orig.row_dimensions[fila].height
                )
            for k in range(exceso):
                assert (
                    ws.row_dimensions[geo.insercion + k].height
                    == altura_datos
                )
        else:
            for fila in range(1, orig.max_row + 1):
                assert (
                    ws.row_dimensions[fila].height
                    == orig.row_dimensions[fila].height
                )

        # (g) Logo embebido, con el mismo ancla y dimensiones.
        _comprobar_logo(data, ws, orig)

        # (h) Bloque inferior desplazado intacto (texto y alturas).
        if exceso:
            for fila in range(geo.insercion, orig.max_row + 1):
                for col in range(1, orig.max_column + 1):
                    original = orig.cell(row=fila, column=col).value
                    if isinstance(original, str):
                        assert (
                            ws.cell(row=fila + exceso, column=col).value
                            == original
                        )
                assert (
                    ws.row_dimensions[fila + exceso].height
                    == orig.row_dimensions[fila].height
                )
