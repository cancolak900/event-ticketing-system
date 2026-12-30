"""Publishes Catalog's outbox and keeps search, ratings and attendance up to date."""
import logging
import sys

from botocore.exceptions import BotoCoreError, ClientError

from app import store
from app.cache import get_cache
from app.config import get_settings
from app.logs import configure_logging
from app.messaging import Handler, Message, Unavailable, Worker
from app.search import get_index

log = logging.getLogger("catalog")


def needs_dynamodb(handler: Handler) -> Handler:
    def wrapped(message: Message) -> None:
        try:
            handler(message)
        except (ClientError, BotoCoreError) as e:
            if isinstance(e, ClientError) and e.response["Error"]["Code"] == "ValidationException":
                raise  # the message is the problem, not DynamoDB
            raise Unavailable("DynamoDB") from e
    return wrapped


def index_event(event_id: str) -> None:
    """Rebuilds the event's documents from current data, so message order and repeats do not matter."""
    event = store.get_event(event_id, consistent=True)
    if event:
        get_index().replace_event(event, store.list_offers(event_id))


@needs_dynamodb
def handle_search_change(message: Message) -> None:
    if message.type == "TicketAvailabilityChanged":
        store.save_offer(message.payload)
        index_event(message.payload["eventId"])
    else:
        index_event(message.payload["id"])


@needs_dynamodb
def handle_booking(message: Message) -> None:
    store.save_attendance(message.payload, active=message.type != "BookingCancelled")


@needs_dynamodb
def handle_review(message: Message) -> None:
    event = store.add_rating(message.payload["eventId"], message.payload["rating"], message.id)
    if event:
        get_cache().put(event)
    else:
        log.info("duplicate message ignored", extra={"fields": {"messageId": message.id}})


def reindex() -> None:
    """Rebuilds the whole index, for example after Meilisearch lost its data: python -m app.worker reindex"""
    get_index().configure()
    count = 0
    for event_id in store.all_event_ids():
        index_event(event_id)
        count += 1
    log.info("reindexed %s events", count)


def main() -> None:
    configure_logging()
    if sys.argv[1:] == ["reindex"]:
        return reindex()
    try:
        get_index().configure()
    except Unavailable:
        log.warning("search is down; index settings will be applied on the next start or reindex")
    Worker(get_settings().rabbitmq_url, {
        "catalog.search-index": handle_search_change,
        "catalog.attendance": handle_booking,
        "catalog.ratings": handle_review,
    }, store.relay_outbox, relay_every=1).run()


if __name__ == "__main__":
    main()
