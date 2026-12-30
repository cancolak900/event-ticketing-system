"""Events in DynamoDB.

One table, keys pk/sk:
  EVENT#<id> / META        the event; gsi1pk ORG#<organizer>, gsi1sk <createdAt> lists an organizer's events
  OUTBOX / <time>#<id>     business events waiting to be published; removed once the broker has them
"""
import base64
import json
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from functools import lru_cache

import boto3
from boto3.dynamodb.conditions import Key
from botocore.config import Config
from botocore.exceptions import ClientError

from app.config import get_settings
from app.errors import ApiError
from app.messaging import Message

ORGANIZER_INDEX = "organizer-index"
MAX_ATTEMPTS = 5


@lru_cache
def _table():
    s = get_settings()
    config = Config(connect_timeout=2, read_timeout=3, retries={"mode": "standard", "max_attempts": 3},
                    max_pool_connections=50)
    return boto3.resource("dynamodb", region_name=s.aws_region, endpoint_url=s.dynamodb_endpoint or None,
                          config=config).Table(s.catalog_table)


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


def _event_updated(event: dict) -> dict:
    """Outbox item with the full public state plus a version, so consumers can drop late or repeated messages."""
    fields = ("id", "organizerId", "name", "category", "venue", "city", "description", "status", "posterKey",
              "ratingSum", "reviewCount", "version")
    message_id = str(uuid.uuid4())
    return {"pk": "OUTBOX", "sk": f"{now()}#{message_id}", "messageId": message_id, "type": "EventUpdated",
            "payload": json.dumps({k: event[k] for k in fields})}


def _save(event: dict, condition: str, values: dict | None = None) -> None:
    """Writes the event and its EventUpdated message in one transaction."""
    table = _table()
    item = event | _key(event["id"]) | {"gsi1pk": f"ORG#{event['organizerId']}",
                                        "gsi1sk": f"{event['createdAt']}#{event['id']}"}
    put = {"TableName": table.name, "Item": item, "ConditionExpression": condition}
    if values:
        put["ExpressionAttributeValues"] = values
    table.meta.client.transact_write_items(TransactItems=[
        {"Put": put}, {"Put": {"TableName": table.name, "Item": _event_updated(event)}}])


def create_event(organizer_id: str, fields: dict) -> dict:
    at = now()
    event = {"id": uuid.uuid4().hex, "organizerId": organizer_id, **fields, "status": "DRAFT", "posterKey": None,
             "ratingSum": 0, "reviewCount": 0, "version": 1, "createdAt": at, "updatedAt": at}
    _save(event, "attribute_not_exists(pk)")
    return event


def change_event(event_id: str, change: Callable[[dict], None]) -> dict:
    """Applies `change` to the latest state. If someone else saved in between, reads again and retries."""
    for _ in range(MAX_ATTEMPTS):
        event = get_event(event_id, consistent=True)
        if event is None:
            raise ApiError(404, "EVENT_NOT_FOUND", "This event does not exist.")
        change(event)
        read_version = event["version"]
        event |= {"version": read_version + 1, "updatedAt": now()}
        try:
            _save(event, "version = :read", {":read": read_version})
            return event
        except ClientError as e:
            reasons = {r.get("Code") for r in e.response.get("CancellationReasons", [])}
            if not reasons & {"ConditionalCheckFailed", "TransactionConflict"}:
                raise
    raise ApiError(409, "EVENT_BUSY", "This event is being changed by someone else. Try again.")


def list_events(organizer_id: str, limit: int, cursor: str | None) -> tuple[list[dict], str | None]:
    query = {"IndexName": ORGANIZER_INDEX, "KeyConditionExpression": Key("gsi1pk").eq(f"ORG#{organizer_id}"),
             "ScanIndexForward": False, "Limit": limit}
    if cursor:
        query["ExclusiveStartKey"] = _decode_cursor(cursor, organizer_id)
    page = _table().query(**query)
    last = page.get("LastEvaluatedKey")
    return [_clean(i) for i in page["Items"]], _encode_cursor(last) if last else None


def _encode_cursor(key: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps([key["pk"], key["gsi1sk"]]).encode()).decode()


def _decode_cursor(cursor: str, organizer_id: str) -> dict:
    """The organizer comes from the token, never from the cursor."""
    try:
        pk, gsi1sk = json.loads(base64.urlsafe_b64decode(cursor))
        assert isinstance(pk, str) and isinstance(gsi1sk, str)
    except (ValueError, AssertionError):
        raise ApiError(422, "INVALID_CURSOR", "The cursor is not valid. Start from the first page.")
    return {"pk": pk, "sk": "META", "gsi1pk": f"ORG#{organizer_id}", "gsi1sk": gsi1sk}


def relay_outbox(publish: Callable[[Message], None]) -> int:
    """Publishes waiting messages, oldest first. A crash before the delete sends one again, which consumers accept."""
    table = _table()
    items = table.query(KeyConditionExpression=Key("pk").eq("OUTBOX"), Limit=25, ConsistentRead=True)["Items"]
    for item in items:
        publish(Message(item["messageId"], item["type"], json.loads(item["payload"])))
        table.delete_item(Key={"pk": item["pk"], "sk": item["sk"]})
    return len(items)
