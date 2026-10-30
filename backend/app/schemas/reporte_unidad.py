"""DTOs del contrato de Reportes de Inventario y Referencia por Unidad
(paquete 2026-10-28-reportes-inventario-referencia, plan §3).

Contrato Backend-First congelable en T8: estos modelos son la fuente del
snapshot OpenAPI. ENTRADAS y SALIDAS con `extra="forbid"` (campos no
declarados → 422, Constitución §3.5). `cantidad` reutiliza
`CantidadDecimal` (≥ 0, hasta 12 dígitos en total y 3 decimales,
serializada como número JSON — RF-12).
"""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas._tipos import CantidadDecimal

FormatoReporteUnidad = Literal["json", "xlsx"]


class FiltrosReporteUnidad(BaseModel):
    """Parámetros de GET /reportes/inventario y /reportes/referencia
    (RF-8). `equipo_id` es REQUERIDO, positivo y dentro de INT4; un
    parámetro no declarado responde 422 `extra_forbidden`."""

    model_config = ConfigDict(extra="forbid")

    equipo_id: int = Field(gt=0, le=2147483647)
    formato: FormatoReporteUnidad = "json"


class LineaReporteUnidadOut(BaseModel):
    """Línea del documento y de la tabla de la UI: CANTIDAD, U.M. y
    DESCRIPCIÓN (RF-5/RF-7). Sin columna de categoría (RF-5): cualquier
    campo adicional se rechaza. Solo lectura."""

    model_config = ConfigDict(extra="forbid")

    material_id: int
    cantidad: CantidadDecimal
    u_m: str | None
    descripcion: str


class ReporteUnidadOut(BaseModel):
    """Listado `formato=json` (RF-7): fuente única de la tabla de la UI,
    con el mismo orden que el XLSX. `fecha` es la fecha del documento en
    REPORTES_TZ (RF-4). Solo lectura."""

    model_config = ConfigDict(extra="forbid")

    equipo_id: int
    equipo_nombre: str
    fecha: date
    lineas: list[LineaReporteUnidadOut]
