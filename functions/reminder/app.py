"""Reminds customers of events that start within 24 hours.

EventBridge Scheduler runs this every hour. It reads the notification service's own table, needs no server and
costs next to nothing, and it keeps working while the EC2 host is down. Each booking is reminded once per date.
"""
import json
import os
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

table = boto3.resource("dynamodb", endpoint_url=os.environ.get("DYNAMODB_ENDPOINT")).Table(os.environ["NOTIFICATION_TABLE"])
FORMAT = "%Y-%m-%dT%H:%M:%SZ"
ISTANBUL = ZoneInfo("Europe/Istanbul")


def due_bookings(now: datetime):
    """Confirmed bookings starting in the next 24 hours. The index holds one partition per UTC day."""
    end = now + timedelta(hours=24)
    for day in (now, end):
        query = {"IndexName": "gsi1", "KeyConditionExpression":
                 Key("gsi1pk").eq(f"REMINDER#{day:%Y-%m-%d}") & Key("gsi1sk").between(f"{now:{FORMAT}}", f"{end:{FORMAT}}~")}
        while True:
            page = table.query(**query)
            yield from page["Items"]
            if "LastEvaluatedKey" not in page:
                break
            query["ExclusiveStartKey"] = page["LastEvaluatedKey"]


def remind(booking: dict, now: datetime) -> bool:
    """Marks the booking and stores the notification together, so a retry or parallel run cannot repeat it."""
    at, starts = f"{now:{FORMAT}}", booking["startsAt"]
    local = datetime.strptime(starts, FORMAT).replace(tzinfo=UTC).astimezone(ISTANBUL)
    count = int(booking["quantity"])
    message_id = f"reminder-{booking['reference']}-{starts}"
    try:
        table.meta.client.transact_write_items(TransactItems=[
            {"Update": {
                "TableName": table.name, "Key": {"pk": booking["pk"], "sk": booking["sk"]},
                "UpdateExpression": "SET remindedAt = :at REMOVE gsi1pk, gsi1sk",
                "ConditionExpression": "#s = :confirmed AND startsAt = :starts AND attribute_not_exists(remindedAt)",
                "ExpressionAttributeNames": {"#s": "status"},
                "ExpressionAttributeValues": {":at": at, ":confirmed": "CONFIRMED", ":starts": starts}}},
            {"Put": {"TableName": table.name, "Item": {
                "pk": f"USER#{booking['userId']}", "sk": f"{at}#{message_id}", "id": message_id, "kind": "EventReminder",
                "title": f"{booking['eventName']} is coming up",
                "text": f"It starts on {local:%d %b %Y, %H:%M}. You have {count} {'ticket' if count == 1 else 'tickets'}, "
                        f"reference {booking['reference']}.",
                "createdAt": at, "reference": booking["reference"]}}}])
        return True
    except ClientError as e:
        if "ConditionalCheckFailed" in [r.get("Code") for r in e.response.get("CancellationReasons", [])]:
            return False  # cancelled, moved or reminded since it was read
        raise


def handler(event, context, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    results = [remind(b, now) for b in due_bookings(now)]
    summary = {"message": "reminders finished", "due": len(results), "sent": sum(results)}
    print(json.dumps(summary))
    return summary
