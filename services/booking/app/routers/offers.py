import uuid
from typing import Annotated

from fastapi import APIRouter, Depends

from app import bookings, offers
from app.auth import Organizer
from app.catalog import Catalog, get_catalog
from app.routers.common import Db, Page, PageSize, booking_page, category_out, errors, occurrence_out
from app.schemas import (BookingPage, CategoryIn, CategoryOut, CategoryPatch, OccurrenceIn, OccurrenceOut,
                         OccurrencePatch)

router = APIRouter(prefix="/api/v1")
Cat = Annotated[Catalog, Depends(get_catalog)]


@router.get("/events/{event_id}/availability", tags=["Availability"], responses=errors(503),
            summary="Dates, prices and tickets left, read from the authoritative stock")
def availability(event_id: str, db: Db) -> list[OccurrenceOut]:
    return [occurrence_out(o) for o in offers.public_occurrences(db, event_id)]


@router.post("/events/{event_id}/occurrences", status_code=201, tags=["Event administration"],
             responses=errors(401, 403, 404, 409, 422, 503), summary="Add a date to an event")
def create_occurrence(event_id: str, data: OccurrenceIn, db: Db, user: Organizer, catalog: Cat) -> OccurrenceOut:
    event = offers.owned_event(db, catalog, user.id, event_id)
    return occurrence_out(offers.create_occurrence(db, event, data))


@router.patch("/occurrences/{occurrence_id}", tags=["Event administration"],
              responses=errors(401, 403, 404, 422), summary="Change a date or sale period")
def update_occurrence(occurrence_id: uuid.UUID, data: OccurrencePatch, db: Db, user: Organizer) -> OccurrenceOut:
    return occurrence_out(offers.update_occurrence(db, user.id, occurrence_id, data))


@router.post("/occurrences/{occurrence_id}/ticket-categories", status_code=201, tags=["Event administration"],
             responses=errors(401, 403, 404, 409, 422), summary="Add a ticket category")
def add_category(occurrence_id: uuid.UUID, data: CategoryIn, db: Db, user: Organizer) -> CategoryOut:
    return category_out(offers.add_category(db, user.id, occurrence_id, data))


@router.patch("/ticket-categories/{category_id}", tags=["Event administration"],
              responses=errors(401, 403, 404, 409, 422), summary="Change a name, price or capacity")
def update_category(category_id: uuid.UUID, data: CategoryPatch, db: Db, user: Organizer) -> CategoryOut:
    return category_out(offers.update_category(db, user.id, category_id, data))


@router.get("/organizer/events/{event_id}/occurrences", tags=["Event administration"],
            responses=errors(401, 403, 404, 503), summary="Dates and stock of my event, drafts included")
def my_occurrences(event_id: str, db: Db, user: Organizer, catalog: Cat) -> list[OccurrenceOut]:
    offers.owned_event(db, catalog, user.id, event_id)
    return [occurrence_out(o) for o in offers.list_occurrences(db, event_id)]


@router.get("/organizer/events/{event_id}/bookings", tags=["Event administration"],
            responses=errors(401, 403, 404, 422, 503), summary="List the bookings of my event")
def event_bookings(event_id: str, db: Db, user: Organizer, catalog: Cat, page: Page = 1,
                   page_size: PageSize = 20) -> BookingPage:
    offers.owned_event(db, catalog, user.id, event_id)
    items, total = bookings.list_bookings(db, page, page_size, event_id=event_id)
    return booking_page(items, total, page, page_size)
