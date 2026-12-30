import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from app import store, worker
from app.main import app
from app.messaging import Message, Unavailable
from app.search import SearchIndex, get_index


@pytest.fixture
def word():
    """A made-up word that only this test's events contain."""
    return "zq" + "".join(chr(97 + int(c, 16)) for c in uuid.uuid4().hex[:10])


@pytest.fixture
def find(client, word):
    def _find(**params):
        r = client.get("/api/v1/events", params={"q": word} | params)
        assert r.status_code == 200, r.text
        return r.json()
    return _find


def names(page):
    return [e["name"] for e in page["items"]]


def updated(event):
    worker.handle_search_change(Message(str(uuid.uuid4()), "EventUpdated", {"id": event["id"]}))
    get_index().wait_until_idle()


def test_price_and_stock_must_match_in_the_same_category(create, offer, find, word):
    event = create(name=word)
    offer(event, "Cheap, one left", price=20000, available=1)
    offer(event, "Dear, many left", price=90000, available=50)
    assert names(find(quantity=2, maxPrice=30000)) == []
    assert find(quantity=1, maxPrice=30000)["items"][0]["ticketName"] == "Cheap, one left"
    assert find(quantity=2)["items"][0]["price"] == 90000


def test_event_appears_once_with_its_next_date(create, offer, find, word):
    event = create(name=word)
    offer(event, price=45000, in_days=20)
    offer(event, price=60000, in_days=5)
    for sort, price in ((None, 60000), ("date", 60000), ("-rating", 60000), ("price", 45000), ("-price", 60000)):
        page = find(**({"sort": sort} if sort else {}))
        assert (page["totalItems"], page["items"][0]["price"]) == (1, price), sort


def test_date_order_follows_the_date_shown(create, offer, find, word):
    early, middle = create(name=f"{word} early"), create(name=f"{word} middle")
    offer(early, price=90000, in_days=2)
    offer(early, price=10000, in_days=40)  # cheaper, but must not move the event behind the other one
    offer(middle, price=50000, in_days=10)
    page = find(sort="date")
    assert names(page) == [f"{word} early", f"{word} middle"]
    assert [e["startsAt"] for e in page["items"]] == sorted(e["startsAt"] for e in page["items"])


def test_search_covers_city_and_tolerates_typos(create, offer, client, word):
    offer(create(name=f"{word} evening", city="Eskisehir"))
    assert client.get("/api/v1/events", params={"q": f"{word} eskisehr"}).json()["totalItems"] == 1
    assert client.get("/api/v1/events", params={"q": f"{word} ankara"}).json()["totalItems"] == 0


def test_filters_by_date_and_category(create, offer, find, word):
    offer(create(name=f"{word} soon"), in_days=5)
    offer(create(name=f"{word} later", category="THEATRE"), in_days=50)
    day = lambda n: (datetime.now(UTC) + timedelta(days=n)).date().isoformat()
    assert names(find(dateFrom=day(3), dateTo=day(7))) == [f"{word} soon"]
    assert names(find(dateFrom=day(20))) == [f"{word} later"]
    assert names(find(category="THEATRE")) == [f"{word} later"]


def test_sorting_and_pages(create, offer, find, word):
    for n, price in (("b", 200), ("a", 100), ("c", 300)):
        offer(create(name=f"{word} {n}"), price=price)
    assert [n[-1] for n in names(find(sort="price"))] == ["a", "b", "c"]
    assert [n[-1] for n in names(find(sort="-price"))] == ["c", "b", "a"]
    page = find(sort="price", page=2, pageSize=2)
    assert ([n[-1] for n in names(page)], page["totalItems"], page["totalPages"]) == (["c"], 3, 2)


def test_changes_reach_the_index(client, create, offer, find, word, org):
    event = create(name=word)
    category = offer(event, available=1)
    offer(event, available=0, version=2, category=category)
    assert names(find()) == []
    offer(event, available=1, version=1, category=category)  # late message
    assert names(find()) == []
    offer(event, available=3, version=3, category=category)
    client.patch(f"/api/v1/events/{event['id']}", headers={"as": org}, json={"name": f"{word} renamed"})
    updated(event)
    assert names(find()) == [f"{word} renamed"]
    client.patch(f"/api/v1/events/{event['id']}", headers={"as": org}, json={"status": "ARCHIVED"})
    updated(event)
    assert names(find()) == []


def test_drafts_and_past_dates_are_not_found(create, offer, find, word):
    offer(create(name=word, publish=False))
    offer(create(name=word), in_days=-1)
    assert find()["totalItems"] == 0


def test_lost_index_can_be_rebuilt(create, offer, find, word):
    offer(create(name=word))
    index = get_index()
    index._write("DELETE", "/documents")
    index.wait_until_idle()
    assert find()["totalItems"] == 0
    worker.reindex()
    index.wait_until_idle()
    assert names(find()) == [word]


def test_search_outage_is_a_clear_error_and_keeps_the_message(client, create, monkeypatch):
    down = SearchIndex("http://127.0.0.1:1", "", "tickets")
    app.dependency_overrides[get_index] = lambda: down
    r = client.get("/api/v1/events")
    assert (r.status_code, r.json()["error"]["code"]) == (503, "SEARCH_UNAVAILABLE")
    event = create()
    assert client.get(f"/api/v1/events/{event['id']}").status_code == 200
    monkeypatch.setattr(worker, "get_index", lambda: down)
    with pytest.raises(Unavailable):
        worker.index_event(event["id"])


def test_impossible_ranges_are_refused(client):
    for query in ("dateFrom=2027-02-02&dateTo=2027-02-01", "minPrice=2&maxPrice=1"):
        assert client.get(f"/api/v1/events?{query}").json()["error"]["code"] == "INVALID_RANGE"
    for query in ("maxPrice=-1", "quantity=0", "sort=name", "minRating=6", "category=x%22%20OR%20price%20%3E%200"):
        assert client.get(f"/api/v1/events?{query}").json()["error"]["code"] == "VALIDATION_ERROR"
