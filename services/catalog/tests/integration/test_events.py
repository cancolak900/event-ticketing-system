import json
from concurrent.futures import ThreadPoolExecutor

from boto3.dynamodb.conditions import Key

from app import store
from app.cache import get_cache
from app.main import app


def code(response):
    return response.json()["error"]["code"]


def messages(event_id):
    table = store._table()
    items = table.query(KeyConditionExpression=Key("pk").eq("OUTBOX"), ConsistentRead=True)["Items"]
    return [p for p in (json.loads(i["payload"]) for i in items) if p.get("id") == event_id]


def test_draft_is_private_until_published(client, create, org):
    event = create(publish=False)
    url = f"/api/v1/events/{event['id']}"
    assert event["status"] == "DRAFT" and event["rating"] is None
    assert client.get(url).status_code == 404
    assert client.get(f"/api/v1/organizer/events/{event['id']}", headers={"as": org}).status_code == 200
    client.patch(url, headers={"as": org}, json={"status": "PUBLISHED"})
    assert client.get(url).json()["name"] == "Blue Hour Trio"


def test_only_the_owner_can_change_or_open_an_event(client, create):
    event = create()
    url = f"/api/v1/events/{event['id']}"
    r = client.patch(url, headers={"as": "org-other"}, json={"name": "Stolen"})
    assert (r.status_code, code(r)) == (403, "NOT_EVENT_OWNER")
    assert client.get(f"/api/v1/organizer/events/{event['id']}", headers={"as": "org-other"}).status_code == 403
    assert client.post(url + "/poster-uploads", headers={"as": "org-other"},
                       json={"contentType": "image/png"}).status_code == 403
    assert client.patch(url, headers={"as": "customer"}, json={"name": "Stolen"}).status_code == 403
    assert client.get(url).json()["name"] == "Blue Hour Trio"


def test_repeated_reads_hit_the_cache_and_a_change_is_visible_at_once(client, create, org, cache):
    event = create()
    url = f"/api/v1/events/{event['id']}"
    cache._redis.delete(cache._key(event["id"]))
    assert [client.get(url).headers["X-Cache"] for _ in range(3)] == ["MISS", "HIT", "HIT"]
    client.patch(url, headers={"as": org}, json={"name": "New name"})
    r = client.get(url)
    assert (r.json()["name"], r.headers["X-Cache"]) == ("New name", "HIT")
    assert 0 < cache._redis.ttl(cache._key(event["id"])) <= 330


def test_late_reader_cannot_put_an_old_copy_back(create, cache):
    old = store.get_event(create()["id"])
    cache.put(old | {"version": old["version"] + 1, "name": "Newer"})
    cache.put(old)
    assert cache.get(old["id"])["name"] == "Newer"


def test_reads_and_changes_work_without_redis(client, create, org, broken_cache):
    event = create()
    url = f"/api/v1/events/{event['id']}"
    app.dependency_overrides[get_cache] = lambda: broken_cache
    r = client.get(url)
    assert (r.status_code, r.headers["X-Cache"]) == (200, "BYPASS")
    assert client.patch(url, headers={"as": org}, json={"name": "Changed"}).status_code == 200
    assert client.get(url).json()["name"] == "Changed"


def test_archived_event_disappears_and_cannot_come_back(client, create, org):
    url = f"/api/v1/events/{create()['id']}"
    assert client.get(url).status_code == 200
    client.patch(url, headers={"as": org}, json={"status": "ARCHIVED"})
    assert client.get(url).status_code == 404
    r = client.patch(url, headers={"as": org}, json={"status": "PUBLISHED"})
    assert (r.status_code, code(r)) == (409, "INVALID_STATUS_CHANGE")


def test_simultaneous_changes_are_all_kept(client, create, org):
    event = create()
    url = f"/api/v1/events/{event['id']}"
    changes = [{"name": "N"}, {"venue": "V"}, {"city": "C"}]
    with ThreadPoolExecutor(3) as pool:
        assert {r.status_code for r in pool.map(lambda c: client.patch(url, headers={"as": org}, json=c), changes)} == {200}
    now = client.get(url).json()
    assert (now["name"], now["venue"], now["city"]) == ("N", "V", "C")


def test_every_change_leaves_a_versioned_message(create):
    event = create()
    assert [(m["version"], m["status"]) for m in messages(event["id"])] == [(1, "DRAFT"), (2, "PUBLISHED")]


def test_organizer_list_is_paged_and_private(client, create, org):
    names = [create(publish=False, name=f"Event {i}")["name"] for i in range(3)]
    first = client.get("/api/v1/organizer/events?limit=2", headers={"as": org}).json()
    second = client.get("/api/v1/organizer/events", headers={"as": org},
                        params={"limit": 2, "cursor": first["nextCursor"]}).json()
    assert [e["name"] for e in first["items"] + second["items"]] == names[::-1]
    assert second["nextCursor"] is None
    stolen = client.get("/api/v1/organizer/events", headers={"as": "org-other"}, params={"cursor": first["nextCursor"]})
    assert not [e for e in stolen.json().get("items", []) if e["name"] in names]
    assert code(client.get("/api/v1/organizer/events?cursor=abc", headers={"as": org})) == "INVALID_CURSOR"


def test_invalid_fields_are_named(client, org):
    r = client.post("/api/v1/events", headers={"as": org}, json={"name": " ", "category": "CIRCUS", "venue": "V"})
    assert (r.status_code, code(r)) == (422, "VALIDATION_ERROR")
    assert {f["field"] for f in r.json()["error"]["details"]["fields"]} == {"name", "category", "city"}


def test_other_services_can_check_ownership(client, create, org):
    event = create(publish=False)
    assert client.get(f"/internal/events/{event['id']}").json() == {
        "id": event["id"], "organizerId": org, "name": "Blue Hour Trio", "status": "DRAFT", "version": 1}
    assert client.get("/internal/events/nope").status_code == 404


def test_outbox_is_emptied_only_after_publishing(create):
    event = create()

    def broken(_):
        raise ConnectionError

    try:
        store.relay_outbox(broken)
    except ConnectionError:
        pass
    assert len(messages(event["id"])) == 2
    sent = []
    while store.relay_outbox(sent.append):
        pass
    assert [m.payload["version"] for m in sent if m.payload.get("id") == event["id"]] == [1, 2]
    assert messages(event["id"]) == []
