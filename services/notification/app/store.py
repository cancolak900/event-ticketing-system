"""Notifications in DynamoDB.

One table, keys pk/sk:
  USER#<id> / <time>#<messageId>   a notification; the key comes from the message, so a repeat is not stored twice
  BOOKING#<reference> / STATE      latest known state of a booking. While it is confirmed, gsi1pk REMINDER#<UTC day>
                                   and gsi1sk <startsAt>#<reference> let the reminder job find it by start time
"""
import base64
import json
from datetime import UTC, datetime
from functools import lru_cache

import boto3
from boto3.dynamodb.conditions import Key
from botocore.config import Config
from botocore.exceptions import ClientError

from app.config import get_settings
from app.errors import ApiError

REMINDER_INDEX = "gsi1"


@lru_cache
def _table():
    s = get_settings()
    config = Config(connect_timeout=2, read_timeout=3, retries={"mode": "standard", "max_attempts": 3},
                    max_pool_connections=50)
    return boto3.resource("dynamodb", region_name=s.aws_region, endpoint_url=s.dynamodb_endpoint or None,
                          config=config).Table(s.notification_table)


def _put_if(item: dict, condition: str, **values) -> bool:
    extra = {"ExpressionAttributeValues": values} if values else {}
    try:
        _table().put_item(Item=item, ConditionExpression=condition, **extra)
        return True
    except ClientError as e:
        if e.response["Error"]["Code"] != "ConditionalCheckFailedException":
            raise
        return False


def utc(value: str) -> str:
    """One fixed format, so that text order in keys is time order."""
    return datetime.fromisoformat(value).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def save_booking_state(booking: dict, status: str) -> bool:
    """Keeps the newest state; late or repeated messages change nothing."""
    starts = utc(booking["startsAt"])
    item = {"pk": f"BOOKING#{booking['reference']}", "sk": "STATE", "status": status, "startsAt": starts,
            **{k: booking[k] for k in ("reference", "userId", "eventId", "eventName", "quantity", "occurredAt")}}
    if status == "CONFIRMED":
        item |= {"gsi1pk": f"REMINDER#{starts[:10]}", "gsi1sk": f"{starts}#{booking['reference']}"}
    return _put_if(item, "attribute_not_exists(pk) OR occurredAt < :at", **{":at": booking["occurredAt"]})


def add_notification(message_id: str, user_id: str, kind: str, title: str, text: str, at: str, reference: str) -> bool:
    return _put_if({"pk": f"USER#{user_id}", "sk": f"{at}#{message_id}", "id": message_id, "kind": kind,
                    "title": title, "text": text, "createdAt": at, "reference": reference},
                   "attribute_not_exists(pk)")


def list_notifications(user_id: str, limit: int, cursor: str | None) -> tuple[list[dict], str | None]:
    query = {"KeyConditionExpression": Key("pk").eq(f"USER#{user_id}"), "ScanIndexForward": False, "Limit": limit}
    if cursor:
        try:
            sk = json.loads(base64.urlsafe_b64decode(cursor))
            assert isinstance(sk, str) and sk
        except (ValueError, AssertionError):
            raise ApiError(422, "INVALID_CURSOR", "The cursor is not valid. Start from the first page.")
        query["ExclusiveStartKey"] = {"pk": f"USER#{user_id}", "sk": sk}
    page = _table().query(**query)
    last = page.get("LastEvaluatedKey")
    return page["Items"], base64.urlsafe_b64encode(json.dumps(last["sk"]).encode()).decode() if last else None
