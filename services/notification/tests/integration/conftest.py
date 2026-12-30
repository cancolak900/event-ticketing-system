import uuid

import pytest

from app import local_setup
from app.messaging import Message


@pytest.fixture(scope="session", autouse=True)
def table():
    local_setup.main()


@pytest.fixture
def user():
    return f"cust-{uuid.uuid4().hex}"


@pytest.fixture
def booking_event(user):
    reference = f"GS-{uuid.uuid4().hex[:8]}"

    def make(kind, second=0, **changes):
        payload = {"occurredAt": f"2027-01-05T10:00:{second:02d}.500000+00:00", "reference": reference, "userId": user,
                   "eventId": "e1", "eventName": "Blue Hour Trio", "occurrenceId": "o1", "categoryName": "Balcony",
                   "startsAt": "2027-02-19T17:30:00+00:00", "quantity": 2, "total": 102000}
        return Message(str(uuid.uuid4()), kind, payload | changes)

    make.reference = reference
    return make
