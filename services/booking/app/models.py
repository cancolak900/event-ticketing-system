import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    type_annotation_map = {datetime: DateTime(timezone=True)}


class EventRef(Base):
    """Local copy of the few event fields Booking needs. The Catalog service owns the event."""

    __tablename__ = "event_refs"

    event_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    organizer_id: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20))
    version: Mapped[int]


class Occurrence(Base):
    __tablename__ = "occurrences"
    __table_args__ = (
        CheckConstraint("sales_open_at < sales_close_at AND sales_close_at <= starts_at", name="valid_schedule"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    event_id: Mapped[str] = mapped_column(ForeignKey("event_refs.event_id"), index=True)
    starts_at: Mapped[datetime] = mapped_column(index=True)
    sales_open_at: Mapped[datetime]
    sales_close_at: Mapped[datetime]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    event: Mapped[EventRef] = relationship()
    categories: Mapped[list["TicketCategory"]] = relationship(
        back_populates="occurrence", order_by="TicketCategory.price"
    )


class TicketCategory(Base):
    """`available` is the authoritative stock. It only changes through conditional UPDATE statements."""

    __tablename__ = "ticket_categories"
    __table_args__ = (
        CheckConstraint("available >= 0 AND available <= capacity", name="stock_in_range"),
        CheckConstraint("price >= 0", name="price_not_negative"),
        UniqueConstraint("occurrence_id", "name"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    occurrence_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("occurrences.id"))
    name: Mapped[str] = mapped_column(String(80))
    price: Mapped[int]
    capacity: Mapped[int]
    available: Mapped[int]
    version: Mapped[int] = mapped_column(default=1)

    occurrence: Mapped[Occurrence] = relationship(back_populates="categories")


class Booking(Base):
    """Names and prices are copied at booking time, so later changes never rewrite history."""

    __tablename__ = "bookings"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="quantity_positive"),
        UniqueConstraint("user_id", "idempotency_key"),
        Index("ix_bookings_user_created", "user_id", text("created_at DESC")),
        Index("ix_bookings_event_created", "event_id", text("created_at DESC")),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    reference: Mapped[str] = mapped_column(String(12), unique=True)
    user_id: Mapped[str] = mapped_column(String(64))
    event_id: Mapped[str] = mapped_column(String(64))
    occurrence_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("occurrences.id"))
    category_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("ticket_categories.id"), index=True)
    event_name: Mapped[str] = mapped_column(String(200))
    category_name: Mapped[str] = mapped_column(String(80))
    quantity: Mapped[int]
    unit_price: Mapped[int]
    discount: Mapped[int]
    total: Mapped[int]
    status: Mapped[str] = mapped_column(String(20), default="CONFIRMED")
    idempotency_key: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    cancelled_at: Mapped[datetime | None]

    occurrence: Mapped[Occurrence] = relationship()


class OutboxEvent(Base):
    """Written in the same transaction as the business change and published to RabbitMQ afterwards."""

    __tablename__ = "outbox"
    __table_args__ = (
        Index("ix_outbox_unpublished", "sequence", postgresql_where=text("published_at IS NULL")),
    )

    sequence: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    event_id: Mapped[uuid.UUID] = mapped_column(unique=True, default=uuid.uuid4)
    type: Mapped[str] = mapped_column(String(60))
    payload: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    published_at: Mapped[datetime | None]
