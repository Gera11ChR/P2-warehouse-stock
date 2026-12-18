"""Respuestas de consulta para las métricas de inventario."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, WithJsonSchema

ScopeMetricas = Literal["general_fo", "unidad"]
NumeroMetrica = Annotated[Decimal, WithJsonSchema({"type": "number"}, mode="serialization")]


class _MetricaOut(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EstadoStockItemOut(_MetricaOut):
    estado: Literal["CRITICO", "BAJO", "OPTIMO"]
    cantidad: int
    porcentaje: NumeroMetrica | None


class EstadoStockAlertaOut(_MetricaOut):
    estado: Literal["CRITICO", "BAJO"]
    origen: Literal["GENERAL", "FO", "UNIDAD"]
    almacen_id: int | None
    material_id: int
    descripcion: str


class EstadoStockOut(_MetricaOut):
    scope: ScopeMetricas
    generated_at: datetime
    equipo_id: int | None
    total: int
    sin_minimo: int
    estados: list[EstadoStockItemOut]
    alertas: list[EstadoStockAlertaOut]


class CoberturaItemOut(_MetricaOut):
    origen: Literal["GENERAL", "FO", "UNIDAD"]
    almacen_id: int | None
    material_id: int
    codigo: str | None
    descripcion: str
    u_m: str | None
    stock_actual: NumeroMetrica
    salidas_ventana: NumeroMetrica
    consumo_promedio_diario: NumeroMetrica
    dias_cobertura: NumeroMetrica | None
    sin_consumo_registrado: bool


class CoberturaOut(_MetricaOut):
    scope: ScopeMetricas
    generated_at: datetime
    equipo_id: int | None
    window_days: Literal[30, 7]
    total: int
    sin_consumo_registrado: int
    items: list[CoberturaItemOut]


class ValorCategoriaItemOut(_MetricaOut):
    categoria_id: int | None
    categoria: str
    valor: NumeroMetrica
    porcentaje: NumeroMetrica


class ValorCategoriaOut(_MetricaOut):
    scope: ScopeMetricas
    generated_at: datetime
    equipo_id: int | None
    moneda: Literal["MXN"]
    total: NumeroMetrica
    categorias: list[ValorCategoriaItemOut]
