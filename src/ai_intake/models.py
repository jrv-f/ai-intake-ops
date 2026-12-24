"""Modelos ORM SQLAlchemy 2 para tickets, eventos webhook y corridas de evaluación."""

from datetime import UTC, datetime

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def _utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class Ticket(Base):
    __tablename__ = "tickets"
    __table_args__ = (
        Index("ix_tickets_categoria_prioridad", "categoria", "prioridad"),
        Index("ix_tickets_estado_created", "estado", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    idempotency_key: Mapped[str | None] = mapped_column(
        String(128), unique=True, nullable=True, index=True
    )
    source: Mapped[str] = mapped_column(String(32), default="webhook", nullable=False)
    sender_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    sender_contact: Mapped[str | None] = mapped_column(String(160), nullable=True)
    subject: Mapped[str | None] = mapped_column(String(200), nullable=True)
    raw_message: Mapped[str] = mapped_column(Text, nullable=False)

    categoria: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    prioridad: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    sentimiento: Mapped[str] = mapped_column(String(16), nullable=False)
    estado: Mapped[str] = mapped_column(String(24), default="NUEVO", nullable=False, index=True)

    cliente_detectado: Mapped[str] = mapped_column(String(160), nullable=False)
    cuit_o_email: Mapped[str | None] = mapped_column(String(160), nullable=True)
    monto_ars: Mapped[float | None] = mapped_column(Float, nullable=True)
    resumen: Mapped[str] = mapped_column(String(280), nullable=False)
    accion_sugerida: Mapped[str] = mapped_column(String(280), nullable=False)
    confianza: Mapped[float] = mapped_column(Float, nullable=False)
    provider: Mapped[str] = mapped_column(String(40), default="offline", nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    events: Mapped[list["WebhookEvent"]] = relationship(
        back_populates="ticket", cascade="all, delete-orphan"
    )


class WebhookEvent(Base):
    __tablename__ = "webhook_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticket_id: Mapped[int] = mapped_column(
        ForeignKey("tickets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    deduplicated: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )

    ticket: Mapped[Ticket] = relationship(back_populates="events")


class EvalRun(Base):
    __tablename__ = "eval_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    total_cases: Mapped[int] = mapped_column(Integer, nullable=False)
    passed_cases: Mapped[int] = mapped_column(Integer, nullable=False)
    categoria_accuracy: Mapped[float] = mapped_column(Float, nullable=False)
    prioridad_accuracy: Mapped[float] = mapped_column(Float, nullable=False)
    monto_accuracy: Mapped[float] = mapped_column(Float, nullable=False)
    overall_accuracy: Mapped[float] = mapped_column(Float, nullable=False)
    details_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
