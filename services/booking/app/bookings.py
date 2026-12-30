"""Booking use cases. Stock, booking and outbox rows always change in one transaction."""
import secrets
import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, joinedload

from app import rules
from app.errors import ApiError
from app.events import record_availability, record_booking
from app.models import Booking, EventRef, Occurrence, TicketCategory

# No 0/O, 1/I/L or U: references are read aloud and typed.
REFERENCE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTVWXYZ"

SALES_MESSAGES = {
    "EVENT_STARTED": "This event has already started.",
    "SALES_NOT_OPEN": "Ticket sales have not opened yet.",
    "SALES_CLOSED": "Ticket sales have closed.",
}


def new_reference() -> str:
    return "GS-" + "".join(secrets.choice(REFERENCE_ALPHABET) for _ in range(8))


def _load_offer(
    session: Session, category_id: uuid.UUID, hold_date: bool = False
) -> tuple[TicketCategory, Occurrence, EventRef]:
    query = (
        select(TicketCategory, Occurrence, EventRef)
        .join(Occurrence, TicketCategory.occurrence_id == Occurrence.id)
        .join(EventRef, Occurrence.event_id == EventRef.event_id)
        .where(TicketCategory.id == category_id)
    )
    if hold_date:
        # Bookings share this lock, but the date cannot move until they commit. Otherwise a new booking
        # could miss the BookingRescheduled message.
        query = query.with_for_update(read=True, of=Occurrence)
    row = session.execute(query).one_or_none()
    if row is None or row.EventRef.status != "PUBLISHED":
        raise ApiError(404, "TICKET_CATEGORY_NOT_FOUND", "This ticket category does not exist.")
    return row.TicketCategory, row.Occurrence, row.EventRef


def _check_on_sale(occurrence: Occurrence, now: datetime) -> None:
    problem = rules.sales_problem(now, occurrence.sales_open_at, occurrence.sales_close_at, occurrence.starts_at)
    if problem:
        raise ApiError(409, problem, SALES_MESSAGES[problem])


def quote(session: Session, category_id: uuid.UUID, quantity: int) -> tuple[TicketCategory, rules.Price]:
    category, occurrence, _ = _load_offer(session, category_id)
    _check_on_sale(occurrence, datetime.now(UTC))
    return category, rules.price_for(category.price, quantity)


def create_booking(
    session: Session, user_id: str, key: str, category_id: uuid.UUID, quantity: int, expected_total: int | None
) -> tuple[Booking, bool]:
    """Returns the booking and whether this call created it."""
    # Repeats of the same request wait here for the first one, then find its booking below.
    session.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(f"{user_id}:{key}", 0))))
    existing = session.scalar(
        select(Booking).options(joinedload(Booking.occurrence))
        .where(Booking.user_id == user_id, Booking.idempotency_key == key)
    )
    if existing:
        if existing.category_id != category_id or existing.quantity != quantity:
            raise ApiError(409, "IDEMPOTENCY_KEY_REUSED", "This Idempotency-Key was used for a different booking.")
        return existing, False

    _, occurrence, event = _load_offer(session, category_id, hold_date=True)
    _check_on_sale(occurrence, datetime.now(UTC))

    # The condition and the decrement are one statement: PostgreSQL locks the row and re-checks the
    # condition after waiting, so concurrent requests cannot sell the same ticket twice.
    category = session.scalar(
        update(TicketCategory)
        .where(TicketCategory.id == category_id, TicketCategory.available >= quantity)
        .values(available=TicketCategory.available - quantity, version=TicketCategory.version + 1)
        .returning(TicketCategory),
        execution_options={"populate_existing": True},
    )
    if category is None:
        left = session.scalar(select(TicketCategory.available).where(TicketCategory.id == category_id))
        raise ApiError(409, "NOT_ENOUGH_TICKETS", "There are not enough tickets left in this category.",
                       {"requested": quantity, "available": left})

    # Priced from the row just locked, so a concurrent price change cannot slip in between.
    price = rules.price_for(category.price, quantity)
    if expected_total is not None and expected_total != price.total:
        raise ApiError(409, "PRICE_CHANGED", "The price has changed. Check the new total before you book.",
                       {"expectedTotal": expected_total, "total": price.total})

    booking = Booking(
        reference=new_reference(), user_id=user_id, idempotency_key=key, event_id=event.event_id,
        event_name=event.name, occurrence_id=occurrence.id, category_id=category.id, category_name=category.name,
        quantity=quantity, unit_price=price.unit_price, discount=price.discount, total=price.total,
    )
    booking.occurrence = occurrence
    session.add(booking)
    record_booking(session, "BookingCreated", booking, occurrence)
    record_availability(session, category, occurrence)
    session.commit()
    return booking, True


def cancel_booking(session: Session, user_id: str, reference: str) -> Booking:
    booking = session.scalar(
        select(Booking).where(Booking.reference == reference, Booking.user_id == user_id).with_for_update()
    )
    if booking is None:
        raise ApiError(404, "BOOKING_NOT_FOUND", "You have no booking with this reference.")
    if booking.status == "CANCELLED":
        return booking  # repeated request: tickets were already returned once

    now, occurrence = datetime.now(UTC), booking.occurrence
    if not rules.can_cancel(now, occurrence.starts_at):
        raise ApiError(409, "CANCELLATION_CLOSED", "Bookings can be cancelled until 24 hours before the start.")

    booking.status, booking.cancelled_at = "CANCELLED", now
    category = session.scalar(
        update(TicketCategory).where(TicketCategory.id == booking.category_id)
        .values(available=TicketCategory.available + booking.quantity, version=TicketCategory.version + 1)
        .returning(TicketCategory),
        execution_options={"populate_existing": True},
    )
    record_booking(session, "BookingCancelled", booking, occurrence)
    record_availability(session, category, occurrence)
    session.commit()
    return booking


def get_booking(session: Session, user_id: str, reference: str) -> Booking:
    booking = session.scalar(
        select(Booking).options(joinedload(Booking.occurrence))
        .where(Booking.reference == reference, Booking.user_id == user_id)
    )
    if booking is None:
        raise ApiError(404, "BOOKING_NOT_FOUND", "You have no booking with this reference.")
    return booking


def list_bookings(session: Session, page: int, page_size: int, **filters) -> tuple[list[Booking], int]:
    total = session.scalar(select(func.count()).select_from(Booking).filter_by(**filters))
    items = session.scalars(
        select(Booking).options(joinedload(Booking.occurrence)).filter_by(**filters)
        .order_by(Booking.created_at.desc(), Booking.id).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return list(items), total
