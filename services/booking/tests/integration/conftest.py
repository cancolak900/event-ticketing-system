"""Runs against a real PostgreSQL: row locks and constraints are what these tests are about."""
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.auth import User, current_user
from app.catalog import get_catalog
from app.db import get_engine
from app.main import app
from app.models import EventRef, OutboxEvent, TicketCategory

EVENT = "evt-1"


class FakeCatalog:
    def __init__(self):
        self.events = {}

    def get_event(self, event_id):
        return self.events.get(event_id)


@pytest.fixture(scope="session", autouse=True)
def schema():
    assert get_engine().url.database.endswith("_test"), "refusing to clear a database that is not a test database"
    command.upgrade(Config("alembic.ini"), "head")


@pytest.fixture
def db(schema):
    with Session(get_engine()) as session:
        session.execute(text("TRUNCATE outbox, bookings, ticket_categories, occurrences, event_refs CASCADE"))
        session.add(EventRef(event_id=EVENT, organizer_id="org-1", name="Blue Hour Trio", status="PUBLISHED", version=1))
        session.commit()
        yield session


@pytest.fixture
def catalog():
    return FakeCatalog()


@pytest.fixture
def client(db, catalog):
    """The caller picks the user with an `as` header; token checks have their own unit tests."""
    from fastapi import Header

    def fake_user(as_: str = Header(alias="as")):
        return User(as_, is_organizer=as_.startswith("org"))

    app.dependency_overrides = {current_user: fake_user, get_catalog: lambda: catalog}
    with TestClient(app) as c:
        yield c
    app.dependency_overrides = {}


class Api:
    def __init__(self, client, db):
        self.client, self.db = client, db

    def add_date(self, *, starts_in=timedelta(days=30), price=45000, capacity=10, name="General admission"):
        now = datetime.now(UTC)
        r = self.client.post(f"/api/v1/events/{EVENT}/occurrences", headers={"as": "org-1"}, json={
            "startsAt": (now + starts_in).isoformat(), "salesOpenAt": (now - timedelta(days=1)).isoformat(),
            "salesCloseAt": (now + starts_in).isoformat(),
            "categories": [{"name": name, "price": price, "capacity": capacity}]})
        assert r.status_code == 201, r.text
        return r.json()

    def book(self, category, quantity=1, *, user="cust-1", key=None, **extra):
        return self.client.post("/api/v1/bookings", headers={"as": user, "Idempotency-Key": key or str(uuid.uuid4())},
                                json={"categoryId": category, "quantity": quantity, **extra})

    def cancel(self, reference, user="cust-1"):
        return self.client.post(f"/api/v1/bookings/{reference}/cancel", headers={"as": user})

    def available(self, category):
        self.db.rollback()
        return self.db.scalar(select(TicketCategory.available).where(TicketCategory.id == uuid.UUID(category)))

    def outbox(self, kind):
        self.db.rollback()
        return [e.payload for e in self.db.scalars(
            select(OutboxEvent).where(OutboxEvent.type == kind).order_by(OutboxEvent.sequence))]


@pytest.fixture
def api(client, db):
    return Api(client, db)
