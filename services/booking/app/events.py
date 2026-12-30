from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.models import Booking, Occurrence, OutboxEvent, TicketCategory
from app.rules import member_unit_price


def _iso(value: datetime) -> str:
    return value.isoformat()


def record_booking(session: Session, kind: str, booking: Booking, occurrence: Occurrence) -> None:
    """kind is BookingCreated, BookingRescheduled or BookingCancelled. Consumers keep the latest occurredAt."""
    session.add(OutboxEvent(type=kind, payload={
        "occurredAt": _iso(datetime.now(UTC)),
        "reference": booking.reference,
        "userId": booking.user_id,
        "eventId": booking.event_id,
        "eventName": booking.event_name,
        "occurrenceId": str(booking.occurrence_id),
        "startsAt": _iso(occurrence.starts_at),
        "categoryName": booking.category_name,
        "quantity": booking.quantity,
        "total": booking.total,
    }))


def record_availability(session: Session, category: TicketCategory, occurrence: Occurrence) -> None:
    """Carries the full state plus a version, so consumers can drop late or repeated messages."""
    session.add(OutboxEvent(type="TicketAvailabilityChanged", payload={
        "categoryId": str(category.id),
        "occurrenceId": str(occurrence.id),
        "eventId": occurrence.event_id,
        "categoryName": category.name,
        "price": category.price,
        "memberPrice": member_unit_price(category.price),
        "capacity": category.capacity,
        "available": category.available,
        "startsAt": _iso(occurrence.starts_at),
        "salesOpenAt": _iso(occurrence.sales_open_at),
        "salesCloseAt": _iso(occurrence.sales_close_at),
        "version": category.version,
    }))
