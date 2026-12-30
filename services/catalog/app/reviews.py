"""Reviews: one per customer and event, only after attending."""
from datetime import UTC, datetime

from app import store
from app.errors import ApiError
from app.events import not_found


def add_review(event_id: str, user_id: str, author: str, rating: int, comment: str) -> dict:
    event = store.get_event(event_id)
    if event is None or event["status"] == "DRAFT":
        raise not_found()
    if not store.has_attended(event_id, user_id, datetime.now(UTC)):
        raise ApiError(403, "NOT_ATTENDED", "You can review an event after you have attended it.")
    review = store.save_review(event_id, user_id, author, rating, comment)
    if review is None:
        raise ApiError(409, "ALREADY_REVIEWED", "You have already reviewed this event.")
    return review
