import uuid
from datetime import timedelta

from sqlalchemy import text


def code(response):
    return response.json()["error"]["code"]


def test_booking_stores_price_reduces_stock_and_records_events(api):
    category = api.add_date()["categories"][0]["id"]
    r = api.book(category, 2)
    assert r.status_code == 201
    body = r.json()
    assert (body["unitPrice"], body["discount"], body["total"]) == (45000, 13500, 76500)
    assert body["reference"].startswith("GS-") and r.headers["Location"].endswith(body["reference"])
    assert api.available(category) == 8
    assert [e["reference"] for e in api.outbox("BookingCreated")] == [body["reference"]]
    assert [e["available"] for e in api.outbox("TicketAvailabilityChanged")] == [10, 8]


def test_quote_matches_the_booking_total(api, client):
    category = api.add_date(price=333)["categories"][0]["id"]
    q = client.post("/api/v1/quotes", headers={"as": "cust-1"}, json={"categoryId": category, "quantity": 3}).json()
    assert q["total"] == api.book(category, 3).json()["total"] == 849


def test_repeated_request_returns_the_same_booking_once(api):
    category = api.add_date()["categories"][0]["id"]
    first, second = (api.book(category, 2, key="same-key-1") for _ in range(2))
    assert (first.status_code, second.status_code) == (201, 200)
    assert first.json()["reference"] == second.json()["reference"]
    assert api.available(category) == 8
    assert len(api.outbox("BookingCreated")) == 1


def test_idempotency_key_cannot_be_reused_for_another_selection(api):
    category = api.add_date()["categories"][0]["id"]
    api.book(category, 1, key="same-key-1")
    r = api.book(category, 2, key="same-key-1")
    assert (r.status_code, code(r)) == (409, "IDEMPOTENCY_KEY_REUSED")
    assert api.book(category, 2, user="cust-2", key="same-key-1").status_code == 201


def test_more_tickets_than_left_is_refused_without_side_effects(api):
    category = api.add_date(capacity=1)["categories"][0]["id"]
    r = api.book(category, 2)
    assert (r.status_code, code(r)) == (409, "NOT_ENOUGH_TICKETS")
    assert r.json()["error"]["details"] == {"requested": 2, "available": 1}
    assert api.available(category) == 1 and api.outbox("BookingCreated") == []


def test_price_changed_since_it_was_shown_is_refused(api, client):
    category = api.add_date()["categories"][0]["id"]
    client.patch(f"/api/v1/ticket-categories/{category}", headers={"as": "org-1"}, json={"price": 50000})
    r = api.book(category, 1, expectedTotal=38250)
    assert (r.status_code, code(r)) == (409, "PRICE_CHANGED")
    assert api.available(category) == 10


def test_later_price_change_does_not_touch_existing_bookings(api, client):
    category = api.add_date()["categories"][0]["id"]
    ref = api.book(category, 1).json()["reference"]
    client.patch(f"/api/v1/ticket-categories/{category}", headers={"as": "org-1"}, json={"price": 99900})
    assert client.get(f"/api/v1/bookings/{ref}", headers={"as": "cust-1"}).json()["total"] == 38250


def test_sales_period_is_enforced(api, db):
    category = api.add_date()["categories"][0]["id"]
    db.execute(text("UPDATE occurrences SET sales_close_at = now() - interval '1 minute', "
                    "sales_open_at = now() - interval '1 day'"))
    db.commit()
    assert code(api.book(category)) == "SALES_CLOSED"


def test_cancel_returns_tickets_once(api):
    category = api.add_date()["categories"][0]["id"]
    ref = api.book(category, 3).json()["reference"]
    assert api.cancel(ref).json()["status"] == "CANCELLED"
    assert api.cancel(ref).status_code == 200
    assert api.available(category) == 10
    assert len(api.outbox("BookingCancelled")) == 1


def test_cancel_is_refused_within_24_hours(api):
    category = api.add_date(starts_in=timedelta(hours=23))["categories"][0]["id"]
    booking = api.book(category).json()
    assert booking["cancellable"] is False
    r = api.cancel(booking["reference"])
    assert (r.status_code, code(r)) == (409, "CANCELLATION_CLOSED")
    assert api.available(category) == 9


def test_customers_cannot_see_or_cancel_each_others_bookings(api, client):
    category = api.add_date()["categories"][0]["id"]
    ref = api.book(category).json()["reference"]
    assert client.get(f"/api/v1/bookings/{ref}", headers={"as": "cust-2"}).status_code == 404
    assert api.cancel(ref, user="cust-2").status_code == 404
    assert client.get("/api/v1/bookings", headers={"as": "cust-2"}).json()["totalItems"] == 0


def test_booking_list_is_paged_newest_first(api, client):
    category = api.add_date()["categories"][0]["id"]
    refs = [api.book(category).json()["reference"] for _ in range(3)]
    page = client.get("/api/v1/bookings?page=1&pageSize=2", headers={"as": "cust-1"}).json()
    assert [b["reference"] for b in page["items"]] == refs[:0:-1]
    assert (page["totalItems"], page["totalPages"]) == (3, 2)


def test_invalid_input_uses_the_common_error_format(api, client):
    category = api.add_date()["categories"][0]["id"]
    r = api.book(category, 11)
    assert (r.status_code, code(r)) == (422, "VALIDATION_ERROR")
    assert r.json()["error"]["details"]["fields"][0]["field"] == "quantity"
    r = client.post("/api/v1/bookings", headers={"as": "cust-1"}, json={"categoryId": category, "quantity": 1})
    assert r.status_code == 422
    assert code(api.book(str(uuid.uuid4()))) == "TICKET_CATEGORY_NOT_FOUND"
