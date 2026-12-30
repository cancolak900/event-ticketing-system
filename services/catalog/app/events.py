"""Event use cases."""
from app import media, store
from app.cache import EventCache
from app.counters import CACHE_READS
from app.errors import ApiError
from app.schemas import EventOut

NEXT_STATUS = {"DRAFT": {"PUBLISHED", "ARCHIVED"}, "PUBLISHED": {"ARCHIVED"}, "ARCHIVED": set()}


def event_out(e: dict) -> EventOut:
    return EventOut(
        id=e["id"], name=e["name"], category=e["category"], venue=e["venue"], city=e["city"],
        description=e["description"], status=e["status"], poster_url=media.poster_url(e["posterKey"]),
        rating=round(e["ratingSum"] / e["reviewCount"], 1) if e["reviewCount"] else None,
        review_count=e["reviewCount"], updated_at=e["updatedAt"])


def not_found() -> ApiError:
    return ApiError(404, "EVENT_NOT_FOUND", "This event does not exist.")


def public_event(cache: EventCache, event_id: str) -> tuple[dict, str]:
    """Returns the event and how it was found: HIT, MISS or BYPASS."""
    event = cache.get(event_id)
    if event:
        source = "HIT"
    else:
        source = "MISS" if cache.active else "BYPASS"
        event = store.get_event(event_id)
        if event is None:
            raise not_found()
        cache.put(event)
    CACHE_READS.labels(source).inc()
    if event["status"] != "PUBLISHED":
        raise not_found()
    return event, source


def check_owner(event: dict, user_id: str) -> None:
    if event["organizerId"] != user_id:
        raise ApiError(403, "NOT_EVENT_OWNER", "This event belongs to another organizer.")


def owned_event(user_id: str, event_id: str) -> dict:
    event = store.get_event(event_id, consistent=True)
    if event is None:
        raise not_found()
    check_owner(event, user_id)
    return event


def update_event(cache: EventCache, user_id: str, event_id: str, changes: dict) -> dict:
    def change(event: dict) -> None:
        check_owner(event, user_id)
        status = changes.get("status", event["status"])
        if status != event["status"] and status not in NEXT_STATUS[event["status"]]:
            raise ApiError(409, "INVALID_STATUS_CHANGE", f"An event cannot go from {event['status']} to {status}.")
        event.update(changes)

    event = store.change_event(event_id, change)
    cache.put(event)
    return event


def set_poster(cache: EventCache, user_id: str, event_id: str, upload_id: str) -> dict:
    owned_event(user_id, event_id)
    return update_event(cache, user_id, event_id, {"posterKey": media.confirm_upload(event_id, upload_id)})
