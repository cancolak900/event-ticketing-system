from collections import Counter
from concurrent.futures import ThreadPoolExecutor


def together(n, call):
    with ThreadPoolExecutor(n) as pool:
        return list(pool.map(call, range(n)))


def test_last_ticket_is_sold_exactly_once(api):
    category = api.add_date(capacity=1)["categories"][0]["id"]
    codes = Counter(r.status_code for r in together(20, lambda i: api.book(category, user=f"cust-{i}")))
    assert codes == {201: 1, 409: 19}
    assert api.available(category) == 0


def test_mixed_quantities_never_oversell(api):
    category = api.add_date(capacity=25)["categories"][0]["id"]
    results = together(30, lambda i: api.book(category, i % 3 + 1, user=f"cust-{i}"))
    sold = sum(r.json()["quantity"] for r in results if r.status_code == 201)
    assert {r.status_code for r in results} == {201, 409}
    assert sold + api.available(category) == 25


def test_simultaneous_repeats_create_one_booking(api):
    category = api.add_date(capacity=1)["categories"][0]["id"]
    results = together(12, lambda _: api.book(category, key="double-click"))
    assert Counter(r.status_code for r in results) == {201: 1, 200: 11}
    assert len({r.json()["reference"] for r in results}) == 1


def test_simultaneous_cancellations_return_tickets_once(api):
    category = api.add_date(capacity=5)["categories"][0]["id"]
    ref = api.book(category, 2).json()["reference"]
    assert {r.status_code for r in together(10, lambda _: api.cancel(ref))} == {200}
    assert api.available(category) == 5


def test_moving_the_date_while_booking_does_not_deadlock(api, client):
    date = api.add_date(capacity=40)
    category = date["categories"][0]["id"]

    def step(i):
        if i % 4 == 0:
            return client.patch(f"/api/v1/occurrences/{date['id']}", headers={"as": "org-1"},
                                json={"salesCloseAt": date["salesCloseAt"]})
        return api.book(category, user=f"cust-{i}")

    assert {r.status_code for r in together(24, step)} == {200, 201}
    assert api.available(category) == 40 - 18
