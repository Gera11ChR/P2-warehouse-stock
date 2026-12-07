from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class NotificacionOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    tipo: Literal["STOCK_CRITICO", "TRANSFERENCIA"]
    origen: str
    descripcion: str | None
    cancelada: bool
    emitida_en: datetime
    leida: bool


class NotificacionesOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total: int
    items: list[NotificacionOut]
