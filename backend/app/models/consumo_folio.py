"""Folio inmutable de una consumición cerrada en una Unidad."""

from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class ConsumoFolio(Base):
    __tablename__ = "consumo_folios"
    __table_args__ = (
        CheckConstraint("folio_num > 0", name="ck_consumo_folios_num_positivo"),
        UniqueConstraint("folio_num", name="uq_consumo_folios_num"),
        UniqueConstraint("seguimiento_id", name="uq_consumo_folios_seguimiento"),
        Index("ix_consumo_folios_equipo_num", "equipo_id", text("folio_num DESC")),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    folio_num: Mapped[int] = mapped_column(Integer, nullable=False)
    seguimiento_id: Mapped[int] = mapped_column(
        ForeignKey("seguimientos.id", name="fk_consumo_folios_seguimiento", ondelete="RESTRICT"),
        nullable=False,
    )
    equipo_id: Mapped[int] = mapped_column(
        ForeignKey("equipos.equipo_id", name="fk_consumo_folios_equipo", ondelete="RESTRICT"),
        nullable=False,
    )
    acta_id: Mapped[int | None] = mapped_column(
        ForeignKey("actas_reportes.id", name="fk_consumo_folios_acta", ondelete="RESTRICT")
    )
    fecha_cierre: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    materiales: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
