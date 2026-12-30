import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.errors import ApiError
from app.messaging import Message
from app.models import EventRef
from app.worker import handle_event_updated, relay_outbox
from tests.integration.conftest import EVENT


def event_updated(version, **changes):
    payload = {"id": EVENT, "organizerId": "org-1", "name": "Blue Hour Trio", "status": "PUBLISHED", "version": version}
    return Message(str(uuid.uuid4()), "EventUpdated", payload | changes)


def test_outbox_is_published_once_in_order(api):
    api.book(api.add_date()["categories"][0]["id"])
    sent = []
    assert relay_outbox(sent.append) == 3
    assert [m.type for m in sent] == ["TicketAvailabilityChanged", "BookingCreated", "TicketAvailabilityChanged"]
    assert relay_outbox(sent.append) == 0


def test_messages_stay_in_the_outbox_when_the_broker_fails(api):
    api.add_date()

    def broken(_):
        raise ConnectionError

    with pytest.raises(ConnectionError):
        relay_outbox(broken)
    assert relay_outbox(lambda _: None) == 1


def test_event_changes_arrive_and_old_ones_are_ignored(api, db):
    category = api.add_date()["categories"][0]["id"]
    handle_event_updated(event_updated(3, name="New name"))
    handle_event_updated(event_updated(2, name="Old name"))
    handle_event_updated(event_updated(3, name="Repeated"))
    db.expire_all()
    assert db.get(EventRef, EVENT).name == "New name"
    assert api.book(category).json()["eventName"] == "New name"


def test_archived_event_cannot_be_booked_and_hides_its_dates(api, client):
    category = api.add_date()["categories"][0]["id"]
    handle_event_updated(event_updated(2, status="ARCHIVED"))
    assert api.book(category).status_code == 404
    assert client.get(f"/api/v1/events/{EVENT}/availability").json() == []
    assert len(client.get(f"/api/v1/organizer/events/{EVENT}/occurrences", headers={"as": "org-1"}).json()) == 1


def test_moving_the_date_tells_every_active_booking(api, client):
    date = api.add_date()
    category = date["categories"][0]["id"]
    kept, cancelled = (api.book(category).json()["reference"] for _ in range(2))
    api.cancel(cancelled)
    moved = (datetime.now(UTC) + timedelta(days=45)).isoformat()
    client.patch(f"/api/v1/occurrences/{date['id']}", headers={"as": "org-1"}, json={"startsAt": moved})
    assert [(e["reference"], e["startsAt"]) for e in api.outbox("BookingRescheduled")] == [(kept, moved)]


def test_event_can_be_booked_right_after_publishing(api, db, catalog):
    db.get(EventRef, EVENT).status = "DRAFT"
    db.commit()
    published = {"id": EVENT, "organizerId": "org-1", "name": "Blue Hour Trio", "status": "PUBLISHED", "version": 2}
    catalog.events[EVENT] = published  # its message has not arrived yet
    assert api.book(api.add_date()["categories"][0]["id"]).status_code == 201


def test_draft_can_be_prepared_while_the_catalog_is_down(api, db, catalog, monkeypatch):
    def down(_):
        raise ApiError(503, "CATALOG_UNAVAILABLE", "")

    db.get(EventRef, EVENT).status = "DRAFT"
    db.commit()
    monkeypatch.setattr(catalog, "get_event", down)
    assert api.add_date()["categories"]
