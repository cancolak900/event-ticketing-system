from datetime import UTC, datetime, timedelta

from tests.integration.conftest import EVENT


def patch(client, path, user="org-1", **body):
    return client.patch(f"/api/v1/{path}", headers={"as": user}, json=body)


def code(response):
    return response.json()["error"]["code"]


def test_availability_is_public_and_shows_both_prices(api, client):
    api.add_date()
    [date] = client.get(f"/api/v1/events/{EVENT}/availability").json()
    assert date["onSale"] is True
    assert (date["categories"][0]["price"], date["categories"][0]["memberPrice"]) == (45000, 38250)


def test_only_the_owner_may_change_an_event(api, client):
    date = api.add_date()
    category = date["categories"][0]["id"]
    assert code(patch(client, f"ticket-categories/{category}", user="org-2", price=1)) == "NOT_EVENT_OWNER"
    assert code(patch(client, f"occurrences/{date['id']}", user="org-2")) == "NOT_EVENT_OWNER"
    assert client.get(f"/api/v1/organizer/events/{EVENT}/bookings", headers={"as": "org-2"}).status_code == 403
    assert code(patch(client, f"ticket-categories/{category}", user="cust-1", price=1)) == "ORGANIZER_ROLE_REQUIRED"


def test_organizers_cannot_book(api):
    assert code(api.book(api.add_date()["categories"][0]["id"], user="org-1")) == "CUSTOMER_ROLE_REQUIRED"


def test_capacity_cannot_drop_below_tickets_sold(api, client):
    category = api.add_date(capacity=10)["categories"][0]["id"]
    api.book(category, 4)
    r = patch(client, f"ticket-categories/{category}", capacity=3)
    assert (r.status_code, code(r), r.json()["error"]["details"]) == (409, "CAPACITY_BELOW_SOLD", {"sold": 4})
    assert patch(client, f"ticket-categories/{category}", capacity=6).json()["available"] == 2


def test_each_change_raises_the_version_consumers_order_by(api, client):
    date = api.add_date()
    patch(client, f"ticket-categories/{date['categories'][0]['id']}", price=50000)
    patch(client, f"occurrences/{date['id']}", startsAt=(datetime.now(UTC) + timedelta(days=60)).isoformat())
    assert [(e["version"], e["price"]) for e in api.outbox("TicketAvailabilityChanged")] == [
        (1, 45000), (2, 50000), (3, 50000)]


def test_duplicate_category_name_is_refused(api, client):
    date = api.add_date()
    r = client.post(f"/api/v1/occurrences/{date['id']}/ticket-categories", headers={"as": "org-1"},
                    json={"name": "General admission", "price": 1, "capacity": 1})
    assert (r.status_code, code(r)) == (409, "CATEGORY_NAME_TAKEN")


def test_invalid_sale_period_is_refused(api, client):
    date = api.add_date()
    r = patch(client, f"occurrences/{date['id']}", salesOpenAt=date["startsAt"])
    assert (r.status_code, code(r)) == (422, "INVALID_SCHEDULE")


def test_event_not_received_yet_is_checked_with_the_catalog(api, client, catalog):
    now = datetime.now(UTC)
    body = {"startsAt": (now + timedelta(days=9)).isoformat(), "salesOpenAt": now.isoformat(),
            "salesCloseAt": (now + timedelta(days=8)).isoformat()}
    url = "/api/v1/events/evt-new/occurrences"
    assert code(client.post(url, headers={"as": "org-1"}, json=body)) == "EVENT_NOT_FOUND"
    catalog.events["evt-new"] = {"id": "evt-new", "organizerId": "org-1", "name": "New", "status": "DRAFT", "version": 1}
    assert code(client.post(url, headers={"as": "org-2"}, json=body)) == "NOT_EVENT_OWNER"
    assert client.post(url, headers={"as": "org-1"}, json=body).status_code == 201


def test_organizer_sees_bookings_of_the_event(api, client):
    category = api.add_date()["categories"][0]["id"]
    ref = api.book(category).json()["reference"]
    page = client.get(f"/api/v1/organizer/events/{EVENT}/bookings", headers={"as": "org-1"}).json()
    assert [b["reference"] for b in page["items"]] == [ref]
