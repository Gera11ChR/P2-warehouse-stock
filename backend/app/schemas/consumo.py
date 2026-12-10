"""Contrato HTTP para el cierre directo de consumo en una Unidad."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas._tipos import CantidadMovimiento


class ConsumoDirectoItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    material_id: int = Field(gt=0)
    cantidad_consumida: CantidadMovimiento


class ConsumoDirectoCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[ConsumoDirectoItem] = Field(min_length=1)
    observaciones: str | None = Field(default=None, max_length=2000)
    clave_idempotencia: str = Field(min_length=1, max_length=100, pattern=r"\S")

    @model_validator(mode="after")
    def _validar_materiales_unicos(self) -> "ConsumoDirectoCreate":
        if len({item.material_id for item in self.items}) != len(self.items):
            raise ValueError("items con material_id duplicado.")
        return self


class FolioMaterialOut(BaseModel):
    material_id: int
    codigo: str | None
    descripcion: str
    u_m: str | None
    cantidad_consumida: CantidadMovimiento
    valor_unitario: float | None


class ConsumoDirectoOut(BaseModel):
    folio: str
    folio_num: int
    acta_id: int
    seguimiento_id: int
    equipo_id: int
    fecha_cierre: datetime
    materiales: list[FolioMaterialOut]
