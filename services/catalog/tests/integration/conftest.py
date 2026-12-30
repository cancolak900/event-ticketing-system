"""Runs against DynamoDB Local, Redis and an S3 emulator."""
import uuid

import pytest
from fastapi import Header
from fastapi.testclient import TestClient

from app import local_setup
from app.auth import User, current_user
from app.cache import EventCache, get_cache
from app.config import get_settings
from app.main import app


@pytest.fixture(scope="session", autouse=True)
def resources():
    if get_settings().s3_endpoint:
        local_setup.main()


@pytest.fixture
def cache():
    c = get_cache()
    c._skip_until = 0
    return c


@pytest.fixture
def client(cache):
    def fake_user(as_: str = Header(alias="as")):
        return User(as_, is_organizer=as_.startswith("org"))

    app.dependency_overrides = {current_user: fake_user, get_cache: lambda: cache}
    with TestClient(app) as c:
        yield c
    app.dependency_overrides = {}


@pytest.fixture
def org():
    """A new organizer per test, so tests never see each other's events."""
    return f"org-{uuid.uuid4().hex}"


@pytest.fixture
def create(client, org):
    def _create(publish=True, user=org, **fields):
        body = {"name": "Blue Hour Trio", "category": "CONCERT", "venue": "Yeldeğirmeni Sahnesi", "city": "Istanbul"}
        r = client.post("/api/v1/events", headers={"as": user}, json=body | fields)
        assert r.status_code == 201, r.text
        event = r.json()
        if publish:
            event = client.patch(f"/api/v1/events/{event['id']}", headers={"as": user}, json={"status": "PUBLISHED"}).json()
        return event
    return _create


@pytest.fixture
def broken_cache():
    import redis
    return EventCache(redis.Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.1), ttl=60)
