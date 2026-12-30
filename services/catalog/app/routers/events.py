from datetime import UTC, date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response

from app import events, media, reviews, store
from app.auth import Customer, Organizer
from app.cache import EventCache, get_cache
from app.errors import ApiError, ErrorResponse
from app.schemas import (Category, EventIn, EventOut, EventPage, EventPatch, EventSummary, InternalEvent,
                         PosterConfirmIn, PosterUploadIn, PosterUploadOut, ReviewIn, ReviewOut, ReviewPage, SearchPage)
from app.search import SearchIndex, get_index

router = APIRouter(prefix="/api/v1")
internal = APIRouter(prefix="/internal", include_in_schema=False)
Cache = Annotated[EventCache, Depends(get_cache)]
Index = Annotated[SearchIndex, Depends(get_index)]


def errors(*statuses: int) -> dict:
    return {s: {"model": ErrorResponse} for s in statuses}


@router.get("/events", tags=["Events"], summary="Search events", responses=errors(422, 503),
            description="Finds published events that still have enough tickets in one category. Results come from the "
                        "search index and can lag a moment behind; the Booking API confirms stock and price.")
def search_events(
    index: Index,
    q: Annotated[str | None, Query(max_length=200, description="Event name, city, venue or description")] = None,
    date_from: Annotated[date | None, Query(alias="dateFrom", description="First day, Istanbul time")] = None,
    date_to: Annotated[date | None, Query(alias="dateTo", description="Last day, included")] = None,
    quantity: Annotated[int, Query(ge=1, le=10, description="Tickets needed")] = 1,
    min_price: Annotated[int | None, Query(alias="minPrice", ge=0, le=100_000_000, description="Kurus, undiscounted")] = None,
    max_price: Annotated[int | None, Query(alias="maxPrice", ge=0, le=100_000_000, description="Kurus, undiscounted")] = None,
    category: Category | None = None,
    min_rating: Annotated[float | None, Query(alias="minRating", ge=1, le=5)] = None,
    sort: Annotated[Literal["price", "-price", "-rating", "date"] | None,
                    Query(description="Default: relevance with `q`, otherwise the earliest date")] = None,
    page: Annotated[int, Query(ge=1, le=1000)] = 1,
    page_size: Annotated[int, Query(alias="pageSize", ge=1, le=50)] = 12,
) -> SearchPage:
    if date_from and date_to and date_from > date_to:
        raise ApiError(422, "INVALID_RANGE", "The first day must not be after the last day.")
    if min_price is not None and max_price is not None and min_price > max_price:
        raise ApiError(422, "INVALID_RANGE", "The lowest price must not be above the highest price.")
    hits, total = index.search(q=q, date_from=date_from, date_to=date_to, quantity=quantity, min_price=min_price,
                               max_price=max_price, category=category, min_rating=min_rating, sort=sort, page=page,
                               page_size=page_size)
    items = [EventSummary(
        id=h["eventId"], poster_url=media.poster_url(h["posterKey"]), starts_at=datetime.fromtimestamp(h["startsAt"], UTC),
        **{k: h[k] for k in ("name", "category", "venue", "city", "rating", "reviewCount", "ticketName", "price",
                             "memberPrice")}) for h in hits]
    return SearchPage(items=items, page=page, page_size=page_size, total_items=total,
                      total_pages=-(-total // page_size))


@router.get("/events/{event_id}/reviews", tags=["Reviews"], summary="List reviews, newest first",
            responses=errors(422, 503))
def list_reviews(event_id: str, limit: Annotated[int, Query(ge=1, le=50)] = 10,
                 cursor: Annotated[str | None, Query(max_length=500)] = None) -> ReviewPage:
    items, next_cursor = store.list_reviews(event_id, limit, cursor)
    return ReviewPage(items=[ReviewOut(**r) for r in items], next_cursor=next_cursor)


@router.post("/events/{event_id}/reviews", status_code=201, tags=["Reviews"], summary="Review an event I attended",
             responses=errors(401, 403, 404, 409, 422, 503),
             description="Needs a booking that was not cancelled, for a date that has passed. One review per event. "
                         "The average rating is updated in the background.")
def add_review(event_id: str, data: ReviewIn, user: Customer) -> ReviewOut:
    return ReviewOut(**reviews.add_review(event_id, user.id, data.author, data.rating, data.comment))


@router.get("/events/{event_id}", tags=["Events"], summary="Get a published event", responses=errors(404, 503),
            description="Served from Redis when possible. `X-Cache` says HIT, MISS or BYPASS. "
                        "Ticket stock is never part of this response.")
def get_event(event_id: str, cache: Cache, response: Response) -> EventOut:
    event, source = events.public_event(cache, event_id)
    response.headers["X-Cache"] = source
    return events.event_out(event)


@router.post("/events", status_code=201, tags=["Event administration"], summary="Create a draft event",
             responses=errors(401, 403, 422, 503))
def create_event(data: EventIn, user: Organizer, response: Response) -> EventOut:
    event = store.create_event(user.id, data.model_dump())
    response.headers["Location"] = f"/api/v1/organizer/events/{event['id']}"
    return events.event_out(event)


@router.patch("/events/{event_id}", tags=["Event administration"], summary="Change or publish my event",
              responses=errors(401, 403, 404, 409, 422, 503))
def update_event(event_id: str, data: EventPatch, user: Organizer, cache: Cache) -> EventOut:
    return events.event_out(events.update_event(cache, user.id, event_id, data.model_dump(exclude_none=True)))


@router.post("/events/{event_id}/poster-uploads", status_code=201, tags=["Event administration"],
             summary="Get a signed form to upload a poster", responses=errors(401, 403, 404, 422, 503))
def start_poster_upload(event_id: str, data: PosterUploadIn, user: Organizer) -> PosterUploadOut:
    events.owned_event(user.id, event_id)
    return PosterUploadOut(**media.start_upload(event_id, data.content_type))


@router.put("/events/{event_id}/poster", tags=["Event administration"], summary="Use an uploaded image as the poster",
            responses=errors(401, 403, 404, 422, 503))
def set_poster(event_id: str, data: PosterConfirmIn, user: Organizer, cache: Cache) -> EventOut:
    return events.event_out(events.set_poster(cache, user.id, event_id, data.upload_id))


@router.get("/organizer/events", tags=["Event administration"], summary="List my events, newest first",
            responses=errors(401, 403, 422, 503))
def my_events(user: Organizer, limit: Annotated[int, Query(ge=1, le=100)] = 20,
              cursor: Annotated[str | None, Query(max_length=500)] = None) -> EventPage:
    items, next_cursor = store.list_events(user.id, limit, cursor)
    return EventPage(items=[events.event_out(e) for e in items], next_cursor=next_cursor)


@router.get("/organizer/events/{event_id}", tags=["Event administration"], summary="Get my event, drafts included",
            responses=errors(401, 403, 404, 503))
def my_event(event_id: str, user: Organizer) -> EventOut:
    return events.event_out(events.owned_event(user.id, event_id))


@internal.get("/events/{event_id}")
def internal_event(event_id: str) -> InternalEvent:
    """For other services on the private network. The gateway has no route to /internal."""
    event = store.get_event(event_id, consistent=True)
    if event is None:
        raise events.not_found()
    return InternalEvent(**{k: event[k] for k in ("id", "organizerId", "name", "status", "version")})
