"""Runs against DynamoDB Local."""
import os
import uuid
from datetime import UTC, datetime, timedelta

import boto3
import pytest

os.environ.setdefault("AWS_DEFAULT_REGION", "eu-central-1")
os.environ["NOTIFICATION_TABLE"] = f"reminder-test-{uuid.uuid4().hex[:8]}"

import app  # noqa: E402

NOW = datetime(2027, 2, 18, 20, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def table():
    keys = lambda h, r: [{"AttributeName": h, "KeyType": "HASH"}, {"AttributeName": r, "KeyType": "RANGE"}]
    app.table.meta.client.create_table(
        TableName=app.table.name, BillingMode="PAY_PER_REQUEST", KeySchema=keys("pk", "sk"),
        AttributeDefinitions=[{"AttributeName": n, "AttributeType": "S"} for n in ("pk", "sk", "gsi1pk", "gsi1sk")],
        GlobalSecondaryIndexes=[{"IndexName": "gsi1", "KeySchema": keys("gsi1pk", "gsi1sk"),
                                 "Projection": {"ProjectionType": "ALL"}}])
    yield
    app.table.delete()


def book(reference, starts_in_hours, status="CONFIRMED", user="u1"):
    starts = f"{NOW + timedelta(hours=starts_in_hours):{app.FORMAT}}"
    item = {"pk": f"BOOKING#{reference}", "sk": "STATE", "status": status, "startsAt": starts, "reference": reference,
            "userId": user, "eventId": "e1", "eventName": "Blue Hour Trio", "quantity": 2}
    if status == "CONFIRMED":
        item |= {"gsi1pk": f"REMINDER#{starts[:10]}", "gsi1sk": f"{starts}#{reference}"}
    app.table.put_item(Item=item)
    return item


def notes(user="u1"):
    return app.table.query(KeyConditionExpression=app.Key("pk").eq(f"USER#{user}"))["Items"]


def test_only_confirmed_bookings_of_the_next_24_hours_are_reminded():
    for reference, hours in (("PAST", -1), ("SOON", 1), ("TOMORROW", 23), ("LIMIT", 24), ("LATER", 25)):
        book(reference, hours)
    book("CANCELLED", 2, status="CANCELLED")
    assert app.handler({}, None, NOW)["sent"] == 3
    assert {n["reference"] for n in notes()} == {"SOON", "TOMORROW", "LIMIT"}


def test_hourly_runs_remind_once_and_again_after_a_new_date():
    book("A", 5)
    assert [app.handler({}, None, NOW + timedelta(hours=h))["sent"] for h in range(3)] == [1, 0, 0]
    book("A", 20)  # the worker replaces the state when the date moves
    assert app.handler({}, None, NOW + timedelta(hours=3))["sent"] == 1
    assert len(notes()) == 2


def test_booking_cancelled_after_it_was_read_is_skipped():
    stale = book("A", 5)
    book("A", 5, status="CANCELLED")
    assert app.remind(stale, NOW) is False
    assert notes() == []


def test_text_uses_local_time():
    book("GS-1", 21.5)
    app.handler({}, None, NOW)
    assert notes()[0]["text"] == "It starts on 19 Feb 2027, 20:30. You have 2 tickets, reference GS-1."
