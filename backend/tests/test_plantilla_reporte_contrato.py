"""Contrato RF-5 [REQ-REPACTA-005] — guard permanente de las cuatro
plantillas corporativas de reportes.

Verifica, a través de la API pública de los generadores, que:

  * los encabezados son ``CANT.`` (A), ``U.M.`` (B:D combinada) y
    ``DESCRIPCION`` (E) en la fila de encabezado propia de cada plantilla;
  * la fecha se escribe en la celda que dicta ``spec.md`` y no en la celda
    obsoleta de la geometría anterior;
  * el título CONSUMO se escribe en la celda propia de Normal/Extenso,
    mientras que ENTREGA e Inventario/Referencia conservan el título de la
    plantilla;
  * cada valor inyectado (cantidad, U.M., descripción) cae bajo el
    encabezado que le corresponde en la primera fila de datos.

Geometría normativa (``spec.md``, RF-5):

    | Plantilla  | Título | Fecha | Encabezado | Datos   |
    |------------|--------|-------|------------|---------|
    | Normal     | A2     | A6    | fila 9     | fila 10 |
    | Extenso    | B2     | A5    | fila 8     | fila 9  |
    | Inventario | E4     | A6    | fila 9     | fila 10 |
    | Referencia | E4     | A6    | fila 9     | fila 10 |

En T1 el rojo de Normal/Extenso es la evidencia del defecto vigente de
``plantilla_reporte.py`` (fecha en A5, título CONSUMO en A2 y columnas
B/E invertidas); T2 corrige el servicio. Prohibido usar
``xfail``/``skip`` para ocultarlo.
"""

import io
import shutil
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal, cast

import pytest
from openpyxl import load_workbook
from openpyxl.worksheet.worksheet import Worksheet

from app.services import plantilla_reporte as pr
from app.services import plantilla_reporte_unidad as pru
from app.services.plantilla_reporte import LineaActa
from app.services.plantilla_reporte_unidad import LineaReporte

# Fecha deliberadamente distinta de las fechas estáticas de las plantillas
# (28/SEPTIEMBRE/2026 y 25/AGOSTO/2026) para que una celda de fecha obsoleta
# o sin inyección sea detectada como error.
FECHA_CONTRATO = date(2031, 7, 19)

# Valores centinela distinguibles entre sí: si las columnas están invertidas,
# la aserción muestra exactamente qué valor cayó en qué celda.
CANTIDAD_CENTINELA = Decimal("7.125")
UM_CENTINELA = "U.M.-SENTINELA"
DESCRIPCION_CENTINELA = "DESCRIPCION-SENTINELA"

# Celdas de la geometría anterior (la que el defecto todavía usa). Solo se
# exigen vacías cuando NO coinciden con la celda normativa del formato.
CELDA_TITULO_OBSOLETA = "A2"
CELDA_FECHA_OBSOLETA = "A5"


@dataclass(frozen=True)
class CasoPlantilla:
    """Contrato geométrico de una de las cuatro plantillas corporativas."""

    id: str
    archivo: str
    familia: Literal["acta", "unidad"]
    tipo: str
    fila_encabezado: int
    fila_datos: int
    celda_titulo: str
    celda_fecha: str
    # Expectativas FIJAS de la plantilla fuente (RF-5): se comparan contra el
    # XLSX corporativo, NUNCA contra un valor derivado de esa misma plantilla
    # mutable. Así una edición manual del título o de la fecha se detecta en CI.
    titulo_plantilla: str
    fecha_plantilla: str


CASOS: tuple[CasoPlantilla, ...] = (
    CasoPlantilla(
        id="normal",
        archivo="1 ACTA DE REPORTE NORMAL.xlsx",
        familia="acta",
        tipo="normal",
        fila_encabezado=9,
        fila_datos=10,
        celda_titulo="A2",
        celda_fecha="A6",
        titulo_plantilla="ACTA DE ENTREGA DE EQUIPOS Y MATERIALES",
        fecha_plantilla="FECHA: 28 / SEPTIEMBRE / 2026",
    ),
    CasoPlantilla(
        id="extenso",
        archivo="2 ACTA DE REPORTE EXTENSO.xlsx",
        familia="acta",
        tipo="extenso",
        fila_encabezado=8,
        fila_datos=9,
        celda_titulo="B2",
        celda_fecha="A5",
        titulo_plantilla="ACTA DE ENTREGA DE MATERIALES",
        fecha_plantilla="FECHA: 25 / AGOSTO / 2026",
    ),
    CasoPlantilla(
        id="inventario",
        archivo="REPORTE INVENTARIO.xlsx",
        familia="unidad",
        tipo="inventario",
        fila_encabezado=9,
        fila_datos=10,
        celda_titulo="E4",
        celda_fecha="A6",
        titulo_plantilla="ACTA DE INVENTARIO",
        fecha_plantilla="FECHA: 28 / SEPTIEMBRE / 2026",
    ),
    CasoPlantilla(
        id="referencia",
        archivo="REPORTE REFERENCIA.xlsx",
        familia="unidad",
        tipo="referencia",
        fila_encabezado=9,
        fila_datos=10,
        celda_titulo="E4",
        celda_fecha="A6",
        titulo_plantilla="ACTA DE REFERENCIA",
        fecha_plantilla="FECHA: 28 / SEPTIEMBRE / 2026",
    ),
)


# ── Helpers de carga / generación (solo API pública) ───────────────────────


def _dir(caso: CasoPlantilla):
    """Directorio de plantillas del servicio que genera el documento (permite
    redirigirlo a copias temporales en la prueba de mutación)."""
    return pr.TEMPLATES_DIR if caso.familia == "acta" else pru.TEMPLATES_DIR


def _cargar(caso: CasoPlantilla) -> Worksheet:
    return cast(
        Worksheet, load_workbook(_dir(caso) / caso.archivo).active
    )


def _desde_bytes(data: bytes) -> Worksheet:
    return cast(Worksheet, load_workbook(io.BytesIO(data)).active)


def _generar_acta(formato: str, tipo: str) -> Worksheet:
    data = pr.generar_acta(
        tipo=cast(pr.TipoActa, tipo),
        formato=cast(pr.FormatoActa, formato),
        fecha=FECHA_CONTRATO,
        lineas=[
            LineaActa(
                cantidad=CANTIDAD_CENTINELA,
                descripcion=DESCRIPCION_CENTINELA,
                u_m=UM_CENTINELA,
            )
        ],
    )
    return _desde_bytes(data)


def _generar_unidad(tipo: str) -> Worksheet:
    data = pru.generar_reporte_unidad(
        tipo=cast(pru.TipoReporteUnidad, tipo),
        fecha=FECHA_CONTRATO,
        lineas=[
            LineaReporte(
                cantidad=CANTIDAD_CENTINELA,
                descripcion=DESCRIPCION_CENTINELA,
                u_m=UM_CENTINELA,
            )
        ],
    )
    return _desde_bytes(data)


# ── Helpers de aserción (acumulan violaciones para evidenciar TODO) ────────


def _merges(ws: Worksheet) -> set[str]:
    return {str(rango) for rango in ws.merged_cells.ranges}


def _anotar_celda(
    violaciones: list[str],
    ws: Worksheet,
    coord: str,
    esperado: object,
    descripcion: str,
) -> None:
    actual = ws[coord].value
    if actual != esperado:
        violaciones.append(
            f"{descripcion}: se esperaba {esperado!r} en {coord}; "
            f"se encontró {actual!r}"
        )


def _comprobar_encabezados(
    ws: Worksheet,
    caso: CasoPlantilla,
    origen: str,
    violaciones: list[str],
) -> None:
    fila = caso.fila_encabezado
    esperados = ((1, "CANT."), (2, "U.M."), (5, "DESCRIPCION"))
    for columna, texto in esperados:
        coord = ws.cell(row=fila, column=columna).coordinate
        _anotar_celda(
            violaciones,
            ws,
            coord,
            texto,
            f"{origen}: encabezado {texto!r} en columna "
            f"{chr(64 + columna)}",
        )
    merge_encabezado = f"B{fila}:D{fila}"
    if merge_encabezado not in _merges(ws):
        violaciones.append(
            f"{origen}: falta la combinación {merge_encabezado} de U.M. "
            f"(B:D); combinaciones presentes: {sorted(_merges(ws))}"
        )


def _cantidad_coincide(actual: object) -> bool:
    if isinstance(actual, bool) or not isinstance(
        actual, (int, float, Decimal)
    ):
        return False
    return Decimal(str(actual)) == CANTIDAD_CENTINELA


def _comprobar_inyeccion(
    ws: Worksheet,
    caso: CasoPlantilla,
    violaciones: list[str],
) -> None:
    """Cada valor debe caer bajo el encabezado que le corresponde (RF-1)."""
    fila = caso.fila_datos

    actual_cant = ws.cell(row=fila, column=1).value
    if not _cantidad_coincide(actual_cant):
        violaciones.append(
            f"inyección cantidad: se esperaba {CANTIDAD_CENTINELA!r} en "
            f"A{fila}; se encontró {actual_cant!r}"
        )

    _anotar_celda(
        violaciones,
        ws,
        f"B{fila}",
        UM_CENTINELA,
        f"inyección U.M. bajo el encabezado U.M. (B:D) en la fila {fila}",
    )
    _anotar_celda(
        violaciones,
        ws,
        f"E{fila}",
        DESCRIPCION_CENTINELA,
        f"inyección DESCRIPCION bajo el encabezado DESCRIPCION en la fila "
        f"{fila}",
    )

    merge_datos = f"B{fila}:D{fila}"
    if merge_datos not in _merges(ws):
        violaciones.append(
            f"inyección U.M.: falta la combinación {merge_datos} en el libro "
            f"generado; la U.M. debe ocupar B:D"
        )


def _mensaje_fallo(caso: CasoPlantilla, violaciones: list[str]) -> str:
    detalle = "\n".join(f"  - {v}" for v in violaciones)
    return (
        f"Contrato RF-5 incumplido en la plantilla {caso.id!r} "
        f"({caso.archivo}):\n{detalle}"
    )


# ── Prueba de contrato RF-5 ────────────────────────────────────────────────


@pytest.mark.parametrize("caso", CASOS, ids=[caso.id for caso in CASOS])
def test_RF_5_contrato_plantillas_encabezado_fecha_titulo_e_inyeccion(
    caso: CasoPlantilla,
) -> None:
    """RF-5: encabezados, fecha, título e inyección de las 4 plantillas."""
    violaciones = _violaciones_contrato(caso)
    assert not violaciones, _mensaje_fallo(caso, violaciones)


def _violaciones_contrato(caso: CasoPlantilla) -> list[str]:
    """Evalúa el contrato RF-5 y devuelve las violaciones encontradas.

    Separado del test para poder invocarlo también contra copias mutadas de
    las plantillas (prueba de que la deriva manual se detecta).
    """
    plantilla = _cargar(caso)
    violaciones: list[str] = []
    fecha_texto = pr.formatear_fecha(FECHA_CONTRATO)

    # 0) Celdas PROTEGIDAS de la plantilla fuente: título y fecha deben ser
    #    exactamente los aprobados. Comparar contra el valor de la propia
    #    plantilla (como hacía el contrato original) NO detecta una edición
    #    manual; por eso la expectativa es una constante del contrato.
    _anotar_celda(
        violaciones,
        plantilla,
        caso.celda_titulo,
        caso.titulo_plantilla,
        "plantilla fuente: título protegido",
    )
    _anotar_celda(
        violaciones,
        plantilla,
        caso.celda_fecha,
        caso.fecha_plantilla,
        "plantilla fuente: fecha protegida",
    )

    # 1) La plantilla corporativa (fuente) tiene los encabezados normativos.
    _comprobar_encabezados(plantilla, caso, "plantilla", violaciones)

    if caso.familia == "acta":
        wb_entrega = _generar_acta(caso.tipo, "ENTREGA")
        wb_consumo = _generar_acta(caso.tipo, "CONSUMO")
        wb_datos = wb_entrega

        # 2) Encabezados del libro realmente generado.
        _comprobar_encabezados(
            wb_entrega, caso, "libro generado (ENTREGA)", violaciones
        )

        # 3) Fecha en la celda propia del formato, nunca en la obsoleta A5.
        _anotar_celda(
            violaciones,
            wb_entrega,
            caso.celda_fecha,
            fecha_texto,
            "fecha generada",
        )
        if caso.celda_fecha != CELDA_FECHA_OBSOLETA:
            _anotar_celda(
                violaciones,
                wb_entrega,
                CELDA_FECHA_OBSOLETA,
                None,
                "fecha generada (celda obsoleta)",
            )

        # 4) ENTREGA conserva el título; CONSUMO lo reemplaza en la celda
        #    propia del formato, nunca en la obsoleta A2.
        _anotar_celda(
            violaciones,
            wb_entrega,
            caso.celda_titulo,
            plantilla[caso.celda_titulo].value,
            "título ENTREGA (debe conservarse intacto)",
        )
        _anotar_celda(
            violaciones,
            wb_consumo,
            caso.celda_titulo,
            pr.TITULO_ACTA_CONSUMO,
            "título CONSUMO",
        )
        if caso.celda_titulo != CELDA_TITULO_OBSOLETA:
            _anotar_celda(
                violaciones,
                wb_consumo,
                CELDA_TITULO_OBSOLETA,
                None,
                "título CONSUMO (celda obsoleta)",
            )
    else:
        wb_datos = _generar_unidad(caso.tipo)

        # 2) Encabezados del libro realmente generado.
        _comprobar_encabezados(wb_datos, caso, "libro generado", violaciones)

        # 3) Fecha en la celda propia y título de la plantilla intacto.
        _anotar_celda(
            violaciones,
            wb_datos,
            caso.celda_fecha,
            fecha_texto,
            "fecha generada",
        )
        _anotar_celda(
            violaciones,
            wb_datos,
            caso.celda_titulo,
            plantilla[caso.celda_titulo].value,
            "título de la plantilla (debe conservarse intacto)",
        )

    # 5) Alineación de la inyección con los encabezados de la plantilla.
    _comprobar_inyeccion(wb_datos, caso, violaciones)

    return violaciones


# ── RF-5: la deriva manual de las celdas protegidas se detecta en CI ────────


@pytest.mark.parametrize("objetivo", ["titulo", "fecha"])
@pytest.mark.parametrize("caso", CASOS, ids=[caso.id for caso in CASOS])
def test_RF_5_detecta_edicion_manual_de_celda_protegida(
    caso: CasoPlantilla,
    objetivo: str,
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RF-5 / escenario «Manual template drift fails CI».

    Se copian las cuatro plantillas a un directorio temporal y se altera UNA
    celda protegida (título o fecha) de UNA plantilla. El contrato debe fallar
    para esa plantilla. Los archivos corporativos reales no se tocan: el
    servicio y la carga se redirigen a las copias.
    """
    for c in CASOS:
        shutil.copy(_dir(c) / c.archivo, tmp_path / c.archivo)
    monkeypatch.setattr(pr, "TEMPLATES_DIR", tmp_path)
    monkeypatch.setattr(pru, "TEMPLATES_DIR", tmp_path)

    coord = caso.celda_titulo if objetivo == "titulo" else caso.celda_fecha
    wb = load_workbook(tmp_path / caso.archivo)
    hoja = cast(Worksheet, wb.active)
    hoja[coord] = "EDICION MANUAL NO AUTORIZADA"
    wb.save(tmp_path / caso.archivo)

    violaciones = _violaciones_contrato(caso)
    assert violaciones, (
        f"RF-5 no detectó la edición manual de {coord} en {caso.archivo}"
    )
    assert any(
        "plantilla fuente" in v and coord in v for v in violaciones
    ), (
        "la violación detectada no corresponde a la celda protegida alterada: "
        f"{violaciones}"
    )
