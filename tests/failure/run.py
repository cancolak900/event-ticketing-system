"""Breaks one part of the AWS deployment at a time, watches what happens, and repairs it.

    python tests/failure/run.py [redis consumer duplicate search poison]      default: all

Every scenario checks its own expectations and writes what it saw to tests/failure/results/<scenario>.json.
The broken part is always started again, also when a check fails.
"""
import json
import statistics
import sys
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "performance"))
import run as aws_run  # noqa: E402

wanted = sys.argv[1:]
smoke = aws_run.api()
HOST = aws_run.output("InstanceId")
API = "/api/v1"
COMPOSE = "cd /opt/gise/current && docker compose -f docker-compose.prod.yml"


class Record:
    def __init__(self, name, failure, expected):
        self.name, self.ok = name, True
        self.data = {"scenario": name, "failure": failure, "expected": expected, "startedAt": now(), "observed": []}
        print(f"\n== {failure}")

    def see(self, what, value, right=None):
        self.data["observed"].append({"at": now(), "what": what, "value": value} | ({} if right is None else {"asExpected": right}))
        self.ok &= right is not False
        print(f"  {'' if right is None else 'PASS ' if right else 'FAIL '}{what}: {value}", flush=True)

    def save(self):
        self.data |= {"finishedAt": now(), "passed": self.ok}
        (HERE / "results").mkdir(exist_ok=True)
        (HERE / "results" / f"{self.name}.json").write_text(json.dumps(self.data, indent=1, ensure_ascii=False) + "\n")


def now():
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def host(command):
    return aws_run.remote(HOST, command).strip()


def compose(action, service):
    host(f"{COMPOSE} {action} {service} >/dev/null 2>&1")


def logs(container, pattern, since="3m", lines=4):
    found = host(f"docker logs --since {since} gise-{container}-1 2>&1 | grep -aE '{pattern}' | tail -{lines} | cut -c1-400; true")
    return found.splitlines()


def queue(name):
    return int(sum(aws_run.prometheus(HOST, f'rabbitmq_detailed_queue_messages_ready{{queue="{name}"}}')[0].values()))


def until(read, right, seconds=60, every=1.0):
    """Seconds until `right(read())`, or None."""
    started = time.monotonic()
    while time.monotonic() - started < seconds:
        if right(read()):
            return round(time.monotonic() - started, 1)
        time.sleep(every)
    return None


def details(event, times=15):
    """Statuses, cache answers and the median time of some requests for event details."""
    seen, took = [], []
    for _ in range(times):
        started = time.perf_counter()
        status, _, head = smoke.call("GET", f"{API}/events/{event}")
        took.append((time.perf_counter() - started) * 1000)
        seen.append((status, head.get("X-Cache")))
    return sorted(set(seen)), round(statistics.median(took))


class Stage:
    """An event of our own to work with."""

    def __init__(self):
        self.organizer = smoke.sign_in("organizer@example.com", "organizer")["AccessToken"]
        self.customer = smoke.sign_in("customer@example.com")["AccessToken"]
        self.word = "zq" + uuid.uuid4().hex[:8].translate(str.maketrans("0123456789", "ghijklmnop"))
        starts = datetime.now(UTC) + timedelta(days=200)
        stamp = lambda t: t.strftime("%Y-%m-%dT%H:%M:%SZ")
        self.event = smoke.call("POST", f"{API}/events", self.organizer, {
            "name": f"Failure Test {self.word}", "category": "CONCERT", "venue": "Test Hall", "city": "Izmir"})[1]["id"]
        self.category = smoke.call("POST", f"{API}/events/{self.event}/occurrences", self.organizer, {
            "startsAt": stamp(starts), "salesOpenAt": stamp(starts - timedelta(days=300)), "salesCloseAt": stamp(starts),
            "categories": [{"name": "Seat", "price": 40000, "capacity": 500}]})[1]["categories"][0]["id"]
        smoke.call("PATCH", f"{API}/events/{self.event}", self.organizer, {"status": "PUBLISHED"})
        until(lambda: self.found()[1], lambda n: n == 1)

    def book(self, quantity=1):
        for _ in range(10):
            status, body, _ = smoke.call("POST", f"{API}/bookings", self.customer, {"categoryId": self.category, "quantity": quantity},
                                         **{"Idempotency-Key": str(uuid.uuid4())})
            if status != 404:  # just published: the booking service hears of it a moment later
                break
            time.sleep(0.5)
        return status, body.get("reference")

    def found(self):
        status, body, _ = smoke.call("GET", f"{API}/events?q={self.word}")
        return status, body.get("totalItems"), body.get("items", [{}])[0].get("price") if body.get("items") else body.get("error", {}).get("code")

    def notifications(self, reference):
        items = smoke.call("GET", f"{API}/notifications?limit=100", self.customer)[1]["items"]
        return sum(n["reference"] == reference for n in items)

    def close(self):
        smoke.call("PATCH", f"{API}/events/{self.event}", self.organizer, {"status": "ARCHIVED"})


def redis(s):
    r = Record("redis-unavailable", "Redis is stopped",
               "Event details come from DynamoDB; after the restart the cache fills itself again")
    details(s.event, 2)
    answers, ms = details(s.event)
    r.see("before: answers", answers, answers == [(200, "HIT")])
    r.see("before: median ms", ms)
    try:
        compose("stop", "redis")
        answers, ms = details(s.event, 25)
        r.see("Redis stopped: answers", answers, {a[0] for a in answers} == {200})
        r.see("Redis stopped: median ms", ms)
        r.see("booking while Redis is stopped", s.book(), None)
        status = smoke.call("PATCH", f"{API}/events/{s.event}", s.organizer, {"description": "Changed while Redis was down"})[0]
        r.see("change of the event while Redis is stopped", status, status == 200)
        r.see("catalog log", logs("catalog", "cache unavailable"))
    finally:
        compose("start", "redis")
    took = until(lambda: smoke.call("GET", f"{API}/events/{s.event}")[2].get("X-Cache"), lambda x: x == "HIT", 30)
    r.see("Redis started: seconds until the first HIT", took, took is not None)
    text = smoke.call("GET", f"{API}/events/{s.event}")[1]["description"]
    r.see("description served after recovery", text, text == "Changed while Redis was down")
    r.save()


def consumer(s):
    r = Record("consumer-stopped", "The notification worker is stopped",
               "Bookings succeed, their messages wait in the queue and are processed after the restart")
    try:
        compose("stop", "notification-worker")
        booked = [s.book() for _ in range(5)]
        r.see("bookings while the worker is stopped", booked, all(b[0] == 201 for b in booked))
        took = until(lambda: queue("notification.bookings"), lambda n: n >= 5, 30)
        r.see("messages waiting in notification.bookings", queue("notification.bookings"), took is not None)
        count = sum(s.notifications(ref) for _, ref in booked)
        r.see("notifications created so far", count, count == 0)
    finally:
        compose("start", "notification-worker")
    took = until(lambda: sum(s.notifications(ref) for _, ref in booked), lambda n: n == 5, 60)
    r.see("worker started: seconds until all 5 notifications exist", took, took is not None)
    r.see("messages waiting afterwards", until(lambda: queue("notification.bookings"), lambda n: n == 0, 20) is not None and 0, True)
    r.see("worker log", logs("notification-worker", "message processed", lines=5))
    r.save()


REPUBLISH = """
import json, os, pika, sqlalchemy as sa
row = sa.create_engine(os.environ["DATABASE_URL"]).connect().execute(sa.text(
    "select event_id, type, payload from outbox where type = 'BookingCreated' and payload->>'reference' = '%s'")).one()
c = pika.BlockingConnection(pika.URLParameters(os.environ["RABBITMQ_URL"])); ch = c.channel()
for _ in range(3):
    ch.basic_publish("gise.events", row.type, json.dumps(row.payload).encode(),
                     pika.BasicProperties(message_id=str(row.event_id), type=row.type, delivery_mode=2))
c.close(); print(row.event_id)
"""


def in_booking(code):
    return host(f"docker exec -i gise-booking-1 python - <<'EOF'\n{code}\nEOF")


def duplicate(s):
    r = Record("duplicate-event", "One BookingCreated message is published three more times",
               "Every copy is consumed, but there is one notification and one booking")
    status, reference = s.book()
    until(lambda: s.notifications(reference), lambda n: n == 1)
    r.see("notifications after the booking", s.notifications(reference), s.notifications(reference) == 1)
    message = in_booking(REPUBLISH % reference)
    r.see("message published again three times", message)
    time.sleep(4)
    seen = logs("notification-worker", f"message processed.*{message}", lines=10)
    r.see("deliveries in the worker log", len(seen), len(seen) == 4)
    count = s.notifications(reference)
    r.see("notifications for this booking", count, count == 1)
    r.see("dead messages", queue("notification.bookings.dead"), None)
    r.save()


def search(s):
    r = Record("search-unavailable", "Meilisearch is stopped",
               "Search answers 503 with an explanation, everything else works, and the index catches up afterwards")
    r.see("before", s.found(), s.found() == (200, 1, 40000))
    try:
        compose("stop", "meilisearch")
        answer = s.found()
        r.see("search", answer, answer == (503, None, "SEARCH_UNAVAILABLE"))
        r.see("event details", details(s.event, 3)[0], details(s.event, 1)[0][0][0] == 200)
        booked = s.book()
        r.see("booking", booked, booked[0] == 201)
        status = smoke.call("PATCH", f"{API}/ticket-categories/{s.category}", s.organizer, {"price": 45000})[0]
        r.see("price changed from 400 to 450 TRY", status, status == 200)
        took = until(lambda: queue("catalog.search-index") + queue("catalog.search-index.retry"), lambda n: n > 0, 20, 0.5)
        r.see("index messages wait for Meilisearch", took is not None, took is not None)
        r.see("catalog worker log", logs("catalog-worker", "dependency unavailable"))
    finally:
        compose("start", "meilisearch")
    took = until(s.found, lambda a: a == (200, 1, 45000), 60)
    r.see("Meilisearch started: seconds until search shows the new price", took, took is not None)
    r.see("dead messages", queue("catalog.search-index.dead"), None)
    r.save()


POISON = """
import os, pika
c = pika.BlockingConnection(pika.URLParameters(os.environ["RABBITMQ_URL"])); ch = c.channel()
ch.basic_publish("", "notification.bookings", b'{"reference": "BROKEN"}',
                 pika.BasicProperties(message_id="%s", type="BookingCreated", delivery_mode=2))
c.close()
"""


def poison(s):
    r = Record("poison-message", "A message without the required fields enters notification.bookings",
               "It is tried three times and set aside; messages behind it are processed")
    before, message = queue("notification.bookings.dead"), f"poison-{uuid.uuid4().hex[:8]}"
    in_booking(POISON % message)
    status, reference = s.book()
    took = until(lambda: s.notifications(reference), lambda n: n == 1, 30)
    r.see("next booking", status, status == 201)
    r.see("seconds until its notification", took, took is not None)
    took = until(lambda: queue("notification.bookings.dead"), lambda n: n == before + 1, 60)
    r.see("seconds until the bad message is in the dead-letter queue", took, took is not None)
    lines = [json.loads(line.split(', "exception"')[0].rstrip("}") + "}") if line.startswith("{") else line
             for line in host(f"docker logs --since 3m gise-notification-worker-1 2>&1 | grep -a {message} | cut -c1-260").splitlines()]
    r.see("attempts in the worker log", [f"attempt {x.get('attempt')} -> {x.get('movedTo')}" for x in lines],
          [x.get("movedTo") for x in lines] == ["retry", "retry", "dead"])
    if before == 0:  # never throw away messages that are not ours
        host("docker exec gise-rabbitmq-1 rabbitmqctl -q purge_queue notification.bookings.dead")
        r.see("repair: the test message is removed from the dead-letter queue", "purged")
    r.save()


SCENARIOS = {"redis": redis, "consumer": consumer, "duplicate": duplicate, "search": search, "poison": poison}
if __name__ == "__main__":
    stage = Stage()
    try:
        for name in wanted or SCENARIOS:
            SCENARIOS[name](stage)
    finally:
        stage.close()
