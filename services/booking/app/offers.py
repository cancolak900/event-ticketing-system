"""Organizer use cases: dates, sale periods, prices and capacities of events they own."""
import uuid
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app import rules
from app.catalog import Catalog
from app.errors import ApiError
from app.events import record_availability, record_booking
from app.models import Booking, EventRef, Occurrence, TicketCategory
from app.schemas import CategoryIn, CategoryPatch, OccurrenceIn, OccurrencePatch


def save_event_ref(session: Session, event: dict) -> None:
    """Insert or update the local copy; an older version never overwrites a newer one."""
    values = {k: event[k] for k in ("name", "status", "version")} | {"organizer_id": event["organizerId"]}
    statement = insert(EventRef).values(event_id=event["id"], **values)
    session.execute(statement.on_conflict_do_update(
        index_elements=[EventRef.event_id], set_=values, where=EventRef.version < statement.excluded.version
    ))


def owned_event(session: Session, catalog: Catalog, user_id: str, event_id: str) -> EventRef:
    event = session.get(EventRef, event_id)
    # A draft may have been published a moment ago, with the message still on its way.
    if event is None or event.status == "DRAFT":
        try:
            remote = catalog.get_event(event_id)
        except ApiError:
            if event is None:
                raise
            remote = None
        if remote:
            save_event_ref(session, remote)
            event = session.get(EventRef, event_id, populate_existing=True)
        elif event is None:
            raise ApiError(404, "EVENT_NOT_FOUND", "This event does not exist.")
    _check_owner(event, user_id)
    return event


def _check_owner(event: EventRef, user_id: str) -> None:
    if event.organizer_id != user_id:
        raise ApiError(403, "NOT_EVENT_OWNER", "This event belongs to another organizer.")


def _check_schedule(o: Occurrence) -> None:
    problem = rules.schedule_problem(o.sales_open_at, o.sales_close_at, o.starts_at)
    if problem:
        raise ApiError(422, "INVALID_SCHEDULE", problem)
    if o.starts_at <= datetime.now(UTC):
        raise ApiError(422, "INVALID_SCHEDULE", "The event must start in the future.")


def _new_category(occurrence: Occurrence, data: CategoryIn) -> TicketCategory:
    return TicketCategory(id=uuid.uuid4(), occurrence=occurrence, name=data.name, price=data.price,
                          capacity=data.capacity, available=data.capacity, version=1)


def _commit(session: Session) -> None:
    try:
        session.commit()
    except IntegrityError as e:
        session.rollback()
        if getattr(e.orig, "sqlstate", None) == "23505":
            raise ApiError(409, "CATEGORY_NAME_TAKEN", "This date already has a ticket category with that name.") from e
        raise


def create_occurrence(session: Session, event: EventRef, data: OccurrenceIn) -> Occurrence:
    occurrence = Occurrence(id=uuid.uuid4(), event_id=event.event_id, starts_at=data.starts_at,
                            sales_open_at=data.sales_open_at, sales_close_at=data.sales_close_at)
    _check_schedule(occurrence)
    session.add(occurrence)
    for item in data.categories:
        category = _new_category(occurrence, item)
        session.add(category)
        record_availability(session, category, occurrence)
    _commit(session)
    return occurrence


def _owned_occurrence(session: Session, user_id: str, occurrence_id: uuid.UUID) -> Occurrence:
    # NO KEY UPDATE: does not block, or deadlock with, bookings that reference this row.
    occurrence = session.scalar(
        select(Occurrence).where(Occurrence.id == occurrence_id).with_for_update(key_share=True)
    )
    if occurrence is None:
        raise ApiError(404, "OCCURRENCE_NOT_FOUND", "This event date does not exist.")
    _check_owner(occurrence.event, user_id)
    return occurrence


def update_occurrence(session: Session, user_id: str, occurrence_id: uuid.UUID, data: OccurrencePatch) -> Occurrence:
    occurrence = _owned_occurrence(session, user_id, occurrence_id)
    old_start = occurrence.starts_at
    for field, value in data.model_dump(exclude_none=True).items():
        setattr(occurrence, field, value)
    _check_schedule(occurrence)
    # Consumers order messages by category version, so a new date needs new versions as well.
    changed = session.scalars(
        update(TicketCategory).where(TicketCategory.occurrence_id == occurrence_id)
        .values(version=TicketCategory.version + 1).returning(TicketCategory),
        execution_options={"populate_existing": True},
    ).all()
    for category in changed:
        record_availability(session, category, occurrence)
    if occurrence.starts_at != old_start:
        for booking in session.scalars(select(Booking).filter_by(occurrence_id=occurrence_id, status="CONFIRMED")):
            record_booking(session, "BookingRescheduled", booking, occurrence)
    _commit(session)
    return occurrence


def add_category(session: Session, user_id: str, occurrence_id: uuid.UUID, data: CategoryIn) -> TicketCategory:
    occurrence = _owned_occurrence(session, user_id, occurrence_id)
    category = _new_category(occurrence, data)
    session.add(category)
    record_availability(session, category, occurrence)
    _commit(session)
    return category


def update_category(session: Session, user_id: str, category_id: uuid.UUID, data: CategoryPatch) -> TicketCategory:
    category = session.scalar(select(TicketCategory).where(TicketCategory.id == category_id).with_for_update())
    if category is None:
        raise ApiError(404, "TICKET_CATEGORY_NOT_FOUND", "This ticket category does not exist.")
    _check_owner(category.occurrence.event, user_id)
    if data.capacity is not None:
        sold = category.capacity - category.available  # stable: the row is locked
        if data.capacity < sold:
            raise ApiError(409, "CAPACITY_BELOW_SOLD", f"{sold} tickets are already sold. Enter {sold} or more.",
                           {"sold": sold})
        category.capacity, category.available = data.capacity, data.capacity - sold
    if data.price is not None:
        category.price = data.price
    if data.name is not None:
        category.name = data.name
    category.version += 1
    record_availability(session, category, category.occurrence)
    _commit(session)
    return category


def public_occurrences(session: Session, event_id: str) -> list[Occurrence]:
    event = session.get(EventRef, event_id)
    return list_occurrences(session, event_id) if event and event.status == "PUBLISHED" else []


def list_occurrences(session: Session, event_id: str) -> list[Occurrence]:
    return list(session.scalars(
        select(Occurrence).options(selectinload(Occurrence.categories))
        .where(Occurrence.event_id == event_id).order_by(Occurrence.starts_at)
    ))
