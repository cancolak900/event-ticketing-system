"""Events, reviews and copies of ticket offers in DynamoDB.

One table, keys pk/sk:
  EVENT#<id> / META        the event; gsi1pk ORG#<organizer>, gsi1sk <createdAt> lists an organizer's events
  EVENT#<id> / OFFER#<category>       copy of a ticket category owned by Booking, for the search index
  EVENT#<id> / ATTENDEE#<user>#<ref>  a booking, to check who may review
  EVENT#<id> / REVIEW#<user>          one review per customer; gsi1pk REVIEWS#<id>, gsi1sk <createdAt> lists them
  DONE#<messageId> / DONE             marks a rating as counted; expires after 14 days
  OUTBOX / <time>#<id>     business events waiting to be published; removed once the broker has them
"""
import base64
import json
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from functools import lru_cache

import boto3
from boto3.dynamodb.conditions import Attr, Key
from botocore.config import Config
from botocore.exceptions import ClientError

from app.config import get_settings
from app.counters import DYNAMODB_CALLS
from app.errors import ApiError
from app.messaging import Message

INDEX = "gsi1"
MAX_ATTEMPTS = 5


@lru_cache
def _table():
    s = get_settings()
    config = Config(connect_timeout=2, read_timeout=3, retries={"mode": "standard", "max_attempts": 3},
                    max_pool_connections=50)
    table = boto3.resource("dynamodb", region_name=s.aws_region, endpoint_url=s.dynamodb_endpoint or None,
                           config=config).Table(s.catalog_table)
    table.meta.client.meta.events.register(
        "before-call.dynamodb", lambda model, **_: DYNAMODB_CALLS.labels(model.name).inc())
    return table


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _key(event_id: str) -> dict:
    return {"pk": f"EVENT#{event_id}", "sk": "META"}


def _clean(item: dict | None) -> dict | None:
    """Drops the key attributes and turns DynamoDB decimals into integers (the table stores no fractions)."""
    if item is None:
        return None
    hidden = {"pk", "sk", "gsi1pk", "gsi1sk"}
    return {k: int(v) if not isinstance(v, (str, bool, type(None))) else v for k, v in item.items() if k not in hidden}


def get_event(event_id: str, consistent: bool = False) -> dict | None:
    return _clean(_table().get_item(Key=_key(event_id), ConsistentRead=consistent).get("Item"))


class AlreadyDone(Exception):
    """An extra item of the transaction exists already, so this change was made before."""


def _event_updated(event: dict) -> dict:
    """Outbox item with the full public state plus a version, so consumers can drop late or repeated messages."""
    fields = ("id", "organizerId", "name", "category", "venue", "city", "description", "status", "posterKey",
              "ratingSum", "reviewCount", "version")
    message_id = str(uuid.uuid4())
    return {"pk": "OUTBOX", "sk": f"{now()}#{message_id}", "messageId": message_id, "type": "EventUpdated",
            "payload": json.dumps({k: event[k] for k in fields})}


def _save(event: dict, condition: str, values: dict | None = None, also: list[dict] = []) -> None:
    """Writes the event, its EventUpdated message and any extra items in one transaction."""
    table = _table()
    item = event | _key(event["id"]) | {"gsi1pk": f"ORG#{event['organizerId']}",
                                        "gsi1sk": f"{event['createdAt']}#{event['id']}"}
    put = {"TableName": table.name, "Item": item, "ConditionExpression": condition}
    if values:
        put["ExpressionAttributeValues"] = values
    table.meta.client.transact_write_items(TransactItems=[
        {"Put": put}, {"Put": {"TableName": table.name, "Item": _event_updated(event)}}, *also])


def create_event(organizer_id: str, fields: dict) -> dict:
    at = now()
    event = {"id": uuid.uuid4().hex, "organizerId": organizer_id, **fields, "status": "DRAFT", "posterKey": None,
             "ratingSum": 0, "reviewCount": 0, "version": 1, "createdAt": at, "updatedAt": at}
    _save(event, "attribute_not_exists(pk)")
    return event


def change_event(event_id: str, change: Callable[[dict], None], also: list[dict] = []) -> dict:
    """Applies `change` to the latest state. If someone else saved in between, reads again and retries."""
    for _ in range(MAX_ATTEMPTS):
        event = get_event(event_id, consistent=True)
        if event is None:
            raise ApiError(404, "EVENT_NOT_FOUND", "This event does not exist.")
        change(event)
        read_version = event["version"]
        event |= {"version": read_version + 1, "updatedAt": now()}
        try:
            _save(event, "version = :read", {":read": read_version}, also)
            return event
        except ClientError as e:
            codes = [r.get("Code") for r in e.response.get("CancellationReasons", [])]
            if "ConditionalCheckFailed" in codes[2:]:
                raise AlreadyDone from e
            reasons = set(codes)
            if not reasons & {"ConditionalCheckFailed", "TransactionConflict"}:
                raise
    raise ApiError(409, "EVENT_BUSY", "This event is being changed by someone else. Try again.")


def list_events(organizer_id: str, limit: int, cursor: str | None) -> tuple[list[dict], str | None]:
    return _list(f"ORG#{organizer_id}", limit, cursor)


def _list(partition: str, limit: int, cursor: str | None) -> tuple[list[dict], str | None]:
    """One page of an index partition, newest first."""
    query = {"IndexName": INDEX, "KeyConditionExpression": Key("gsi1pk").eq(partition),
             "ScanIndexForward": False, "Limit": limit}
    if cursor:
        query["ExclusiveStartKey"] = _decode_cursor(cursor, partition)
    page = _table().query(**query)
    last = page.get("LastEvaluatedKey")
    return [_clean(i) for i in page["Items"]], _encode_cursor(last) if last else None


def _encode_cursor(key: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps([key["pk"], key["sk"], key["gsi1sk"]]).encode()).decode()


def _decode_cursor(cursor: str, partition: str) -> dict:
    """The partition comes from the request itself, never from the cursor."""
    try:
        parts = json.loads(base64.urlsafe_b64decode(cursor))
        assert isinstance(parts, list) and len(parts) == 3 and all(isinstance(p, str) and p for p in parts)
    except (ValueError, AssertionError):
        raise ApiError(422, "INVALID_CURSOR", "The cursor is not valid. Start from the first page.")
    return {"pk": parts[0], "sk": parts[1], "gsi1pk": partition, "gsi1sk": parts[2]}


def relay_outbox(publish: Callable[[Message], None]) -> int:
    """Publishes waiting messages, oldest first. A crash before the delete sends one again, which consumers accept."""
    table = _table()
    items = table.query(KeyConditionExpression=Key("pk").eq("OUTBOX"), Limit=25, ConsistentRead=True)["Items"]
    for item in items:
        publish(Message(item["messageId"], item["type"], json.loads(item["payload"])))
        table.delete_item(Key={"pk": item["pk"], "sk": item["sk"]})
    return len(items)


# --- copies of Booking data ---

def _put_if(item: dict, condition: str, **values) -> bool:
    extra = {"ExpressionAttributeValues": values} if values else {}
    try:
        _table().put_item(Item=item, ConditionExpression=condition, **extra)
        return True
    except ClientError as e:
        if e.response["Error"]["Code"] != "ConditionalCheckFailedException":
            raise
        return False


def save_offer(offer: dict) -> bool:
    """Late or repeated messages carry an older or equal version and change nothing."""
    item = offer | {"pk": f"EVENT#{offer['eventId']}", "sk": f"OFFER#{offer['categoryId']}"}
    return _put_if(item, "attribute_not_exists(pk) OR version < :new", **{":new": offer["version"]})


def list_offers(event_id: str) -> list[dict]:
    query = {"KeyConditionExpression": Key("pk").eq(f"EVENT#{event_id}") & Key("sk").begins_with("OFFER#"),
             "ConsistentRead": True}
    items = []
    while True:
        page = _table().query(**query)
        items += [_clean(i) for i in page["Items"]]
        if "LastEvaluatedKey" not in page:
            return items
        query["ExclusiveStartKey"] = page["LastEvaluatedKey"]


def all_event_ids():
    """Scans the table; only the full reindex uses it."""
    query = {"FilterExpression": Attr("sk").eq("META"), "ProjectionExpression": "id"}
    while True:
        page = _table().scan(**query)
        yield from (i["id"] for i in page["Items"])
        if "LastEvaluatedKey" not in page:
            return
        query["ExclusiveStartKey"] = page["LastEvaluatedKey"]


def save_attendance(booking: dict, active: bool) -> bool:
    return _put_if({"pk": f"EVENT#{booking['eventId']}", "sk": f"ATTENDEE#{booking['userId']}#{booking['reference']}",
                    "startsAt": booking["startsAt"], "active": active, "occurredAt": booking["occurredAt"]},
                   "attribute_not_exists(pk) OR occurredAt < :at", **{":at": booking["occurredAt"]})


# --- reviews ---

def has_attended(event_id: str, user_id: str, at: datetime) -> bool:
    items = _table().query(KeyConditionExpression=Key("pk").eq(f"EVENT#{event_id}")
                           & Key("sk").begins_with(f"ATTENDEE#{user_id}#"))["Items"]
    return any(i["active"] and datetime.fromisoformat(i["startsAt"]) < at for i in items)


def save_review(event_id: str, user_id: str, author: str, rating: int, comment: str) -> dict | None:
    """Stores the review with its ReviewSubmitted message. Returns None if the customer already has one."""
    table, at, message_id = _table(), now(), str(uuid.uuid4())
    review = {"id": uuid.uuid4().hex, "author": author, "rating": rating, "comment": comment, "createdAt": at}
    item = review | {"pk": f"EVENT#{event_id}", "sk": f"REVIEW#{user_id}",
                     "gsi1pk": f"REVIEWS#{event_id}", "gsi1sk": f"{at}#{review['id']}"}
    message = {"pk": "OUTBOX", "sk": f"{at}#{message_id}", "messageId": message_id, "type": "ReviewSubmitted",
               "payload": json.dumps({"eventId": event_id, "reviewId": review["id"], "rating": rating})}
    try:
        table.meta.client.transact_write_items(TransactItems=[
            {"Put": {"TableName": table.name, "Item": item, "ConditionExpression": "attribute_not_exists(pk)"}},
            {"Put": {"TableName": table.name, "Item": message}}])
    except ClientError as e:
        if "ConditionalCheckFailed" in [r.get("Code") for r in e.response.get("CancellationReasons", [])]:
            return None
        raise
    return review


def list_reviews(event_id: str, limit: int, cursor: str | None) -> tuple[list[dict], str | None]:
    return _list(f"REVIEWS#{event_id}", limit, cursor)


def add_rating(event_id: str, rating: int, message_id: str) -> dict | None:
    """Adds one rating to the event's totals. Returns None if this message was counted before."""
    def change(event: dict) -> None:
        event["ratingSum"] += rating
        event["reviewCount"] += 1

    marker = {"Put": {"TableName": _table().name, "ConditionExpression": "attribute_not_exists(pk)",
                      "Item": {"pk": f"DONE#{message_id}", "sk": "DONE", "expiresAt": int(time.time()) + 14 * 86400}}}
    try:
        return change_event(event_id, change, also=[marker])
    except AlreadyDone:
        return None
