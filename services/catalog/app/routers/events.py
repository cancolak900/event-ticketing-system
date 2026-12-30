from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from app import events, media, store
from app.auth import Organizer
from app.cache import EventCache, get_cache
from app.errors import ErrorResponse
from app.schemas import (EventIn, EventOut, EventPage, EventPatch, InternalEvent, PosterConfirmIn, PosterUploadIn,
                         PosterUploadOut)

router = APIRouter(prefix="/api/v1")
internal = APIRouter(prefix="/internal", include_in_schema=False)
Cache = Annotated[EventCache, Depends(get_cache)]


def errors(*statuses: int) -> dict:
    return {s: {"model": ErrorResponse} for s in statuses}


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
