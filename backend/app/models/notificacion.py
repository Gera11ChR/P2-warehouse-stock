import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class EpisodioCriticoStock(Base):
    __tablename__ = "stock_episodios_criticos"
    __table_args__ = (
        CheckConstraint(
            "origen IN ('GENERAL','FO','UNIDAD')",
            name="ck_stock_episodios_criticos_origen",
        ),
        Index(
            "ux_episodio_abierto",
            "origen",
            "origen_id",
            "material_id",
            unique=True,
            postgresql_where=text("cerrado_en IS NULL"),
        ),
        Index("ix_stock_episodios_criticos_iniciado_en", "iniciado_en"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    origen: Mapped[str] = mapped_column(Text, nullable=False)
    origen_id: Mapped[int] = mapped_column(Integer, nullable=False)
    material_id: Mapped[int] = mapped_column(
        ForeignKey("catalogo_materiales.id_lista", ondelete="RESTRICT"),
        nullable=False,
    )
    iniciado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    cerrado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    inicializado_en_activacion: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )


class NotificacionEstadoUsuario(Base):
    __tablename__ = "notificaciones_estado_usuario"
    __table_args__ = (
        CheckConstraint(
            "tipo IN ('STOCK','TRANSFERENCIA')",
            name="ck_notificaciones_estado_usuario_tipo",
        ),
        CheckConstraint(
            "eliminada_en IS NULL OR leida_en IS NOT NULL",
            name="ck_notificaciones_estado_usuario_leida_antes_de_eliminar",
        ),
    )

    account_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    tipo: Mapped[str] = mapped_column(Text, primary_key=True)
    ref_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    leida_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    eliminada_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
