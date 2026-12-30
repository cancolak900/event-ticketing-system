import botocore.exceptions
import pytest
from fastapi.testclient import TestClient

from app import store
from app.auth import User, current_user
from app.main import app
from app.messaging import Unavailable
from app.worker import handle_booking_event


def kinds(user):
    return [n["kind"] for n in store.list_notifications(user, 50, None)[0]]


def state(reference):
    return store._table().get_item(Key={"pk": f"BOOKING#{reference}", "sk": "STATE"}, ConsistentRead=True)["Item"]


def test_repeated_message_is_stored_once(user, booking_event):
    message = booking_event("BookingCreated")
    for _ in range(3):
        handle_booking_event(message)
    assert kinds(user) == ["BookingCreated"]
    assert state(booking_event.reference)["gsi1pk"] == "REMINDER#2027-02-19"


def test_cancellation_that_arrives_first_still_wins(user, booking_event):
    created, cancelled = booking_event("BookingCreated", 1), booking_event("BookingCancelled", 2)
    handle_booking_event(cancelled)
    handle_booking_event(created)
    now = state(booking_event.reference)
    assert now["status"] == "CANCELLED" and "gsi1pk" not in now
    assert kinds(user) == ["BookingCancelled", "BookingCreated"]


def test_new_date_moves_the_reminder(booking_event):
    handle_booking_event(booking_event("BookingCreated", 1))
    handle_booking_event(booking_event("BookingRescheduled", 2, startsAt="2027-03-01T22:30:00+03:00"))
    assert state(booking_event.reference)["gsi1sk"].startswith("2027-03-01T19:30:00Z#")


def test_database_outage_is_reported_as_temporary(monkeypatch, booking_event):
    def down(*_):
        raise botocore.exceptions.EndpointConnectionError(endpoint_url="x")

    monkeypatch.setattr(store, "save_booking_state", down)
    with pytest.raises(Unavailable):
        handle_booking_event(booking_event("BookingCreated"))


def test_customers_page_through_their_own_notifications(user, booking_event):
    for i in range(3):
        handle_booking_event(booking_event("BookingRescheduled", i))
    app.dependency_overrides[current_user] = lambda: User(user, False)
    client = TestClient(app)
    first = client.get("/api/v1/notifications?limit=2").json()
    second = client.get("/api/v1/notifications", params={"limit": 2, "cursor": first["nextCursor"]}).json()
    assert (len(first["items"]), len(second["items"]), second["nextCursor"]) == (2, 1, None)
    assert client.get("/api/v1/notifications?cursor=x").status_code == 422
    app.dependency_overrides[current_user] = lambda: User("someone-else", False)
    assert client.get("/api/v1/notifications").json()["items"] == []
    app.dependency_overrides = {}
    assert client.get("/api/v1/notifications").json()["error"]["code"] == "UNAUTHENTICATED"
