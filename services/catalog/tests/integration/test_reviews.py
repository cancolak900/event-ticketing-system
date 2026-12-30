import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest

from app import store, worker
from app.messaging import Message
from tests.integration.conftest import iso

REVIEW = {"author": "Mert T.", "rating": 5, "comment": "Small room, great sound."}


def attend(event, user, days=-2.0, kind="BookingCreated", second=0, ref="GS-1"):
    worker.handle_booking(Message(str(uuid.uuid4()), kind, {
        "eventId": event["id"], "userId": user, "reference": ref, "startsAt": iso(days),
        "occurredAt": f"2026-12-01T10:00:{second:02d}+00:00"}))


@pytest.fixture
def review(client):
    return lambda event, user, **changes: client.post(
        f"/api/v1/events/{event['id']}/reviews", headers={"as": user}, json=REVIEW | changes)


def code(r):
    return r.json()["error"]["code"]


def test_only_people_who_attended_can_review(create, review):
    event = create()
    assert code(review(event, "cust-none")) == "NOT_ATTENDED"
    attend(event, "cust-future", days=3)
    assert code(review(event, "cust-future")) == "NOT_ATTENDED"
    attend(event, "cust-cancelled", kind="BookingCancelled", second=2)
    attend(event, "cust-cancelled", second=1)  # late message does not bring the booking back
    assert code(review(event, "cust-cancelled")) == "NOT_ATTENDED"
    assert review(event, "org-1").status_code == 403
    attend(event, "cust-ok")
    assert review(event, "cust-ok").status_code == 201


def test_one_review_per_customer_even_when_sent_twice_at_once(create, review):
    event = create()
    attend(event, "cust-1")
    with ThreadPoolExecutor(5) as pool:
        codes = sorted(r.status_code for r in pool.map(lambda _: review(event, "cust-1"), range(5)))
    # DynamoDB may refuse a competing transaction with a conflict, which is reported as temporary.
    assert codes[0] == 201 and set(codes[1:]) <= {409, 503}
    assert code(review(event, "cust-1")) == "ALREADY_REVIEWED"


def test_average_rating_counts_each_message_once(client, create, org):
    event = create()
    url = f"/api/v1/events/{event['id']}"
    assert client.get(url).json()["rating"] is None
    messages = [Message(str(uuid.uuid4()), "ReviewSubmitted", {"eventId": event["id"], "rating": r}) for r in (5, 4, 4)]
    for m in messages + messages:
        worker.handle_review(m)
    now = client.get(url).json()
    assert (now["rating"], now["reviewCount"]) == (4.3, 3)


def test_review_is_published_to_the_outbox(create, review):
    event = create()
    attend(event, "cust-1")
    review(event, "cust-1", rating=3)
    sent = []
    while store.relay_outbox(sent.append):
        pass
    assert [m.payload["rating"] for m in sent if m.type == "ReviewSubmitted" and m.payload["eventId"] == event["id"]] == [3]


def test_reviews_are_paged_newest_first(client, create, review):
    event = create()
    for i in range(3):
        attend(event, f"cust-{i}")
        review(event, f"cust-{i}", comment=f"Review {i}")
    url = f"/api/v1/events/{event['id']}/reviews"
    first = client.get(url, params={"limit": 2}).json()
    second = client.get(url, params={"limit": 2, "cursor": first["nextCursor"]}).json()
    assert [r["comment"] for r in first["items"] + second["items"]] == ["Review 2", "Review 1", "Review 0"]


def test_invalid_reviews_are_refused(create, review):
    event = create()
    assert review(event, "cust-1", rating=6).status_code == 422
    assert review(event, "cust-1", comment=" ").status_code == 422
