"""Contrato de lectura de folios de consumo."""

from datetime import date, datetime

from pydantic import BaseModel

from app.schemas.consumo import FolioMaterialOut


class FolioActividadOut(BaseModel):
    actividad_id: int
    folio: str


class FolioResumenOut(BaseModel):
    folio: str
    folio_num: int
    seguimiento_id: int
    acta_id: int | None
    fecha_cierre: datetime
    fecha: date
    actividad: FolioActividadOut | None


class FolioDetalleOut(FolioResumenOut):
    materiales: list[FolioMaterialOut]
