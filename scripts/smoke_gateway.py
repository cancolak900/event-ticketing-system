#!/usr/bin/env python3
"""End-to-end check through the gateway with real Cognito tokens.

    scripts/smoke_gateway.py                          the local Compose stack
    scripts/smoke_gateway.py https://api.example.com  a deployed stack

Needs AWS credentials. Creates two demo users on first use; their
password is DEMO_PASSWORD in .env. Every run creates its own event.
"""
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV = dict(l.split("=", 1) for l in (ROOT / ".env").read_text().splitlines() if "=" in l and l[0] != "#")
GATEWAY = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://localhost:8000"
POOL, CLIENT, PASSWORD = ENV["COGNITO_USER_POOL_ID"], ENV["COGNITO_CLIENT_ID"], ENV["DEMO_PASSWORD"]
failures = 0


def cognito(*args, ok_errors=()):
    r = subprocess.run(["aws", "cognito-idp", *args, "--region", ENV["COGNITO_REGION"], "--output", "json"],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if r.returncode and not any(e in r.stderr for e in ok_errors):
        sys.exit(r.stderr.strip())
    return json.loads(r.stdout) if r.stdout.strip() else {}


def sign_in(email, group=None):
    pool = ("--user-pool-id", POOL, "--username", email)
    cognito("admin-create-user", *pool, "--message-action", "SUPPRESS", "--user-attributes",
            f"Name=email,Value={email}", "Name=email_verified,Value=true", ok_errors=["UsernameExistsException"])
    cognito("admin-set-user-password", *pool, "--password", PASSWORD, "--permanent")
    if group:
        cognito("admin-add-user-to-group", *pool, "--group-name", group)
    return cognito("admin-initiate-auth", "--user-pool-id", POOL, "--client-id", CLIENT, "--auth-flow",
                   "ADMIN_USER_PASSWORD_AUTH", "--auth-parameters",
                   json.dumps({"USERNAME": email, "PASSWORD": PASSWORD}))["AuthenticationResult"]


def call(method, path, token=None, body=None, **headers):
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(GATEWAY + path, method=method, headers=headers | {"Content-Type": "application/json"},
                                     data=json.dumps(body).encode() if body is not None else None)
    try:
        with urllib.request.urlopen(request, timeout=20) as r:
            raw, status, head = r.read(), r.status, r.headers
    except urllib.error.HTTPError as e:
        raw, status, head = e.read(), e.code, e.headers
    try:
        return status, json.loads(raw), head
    except ValueError:
        return status, raw.decode(errors="replace"), head


def upload(form, content):
    """Multipart form POST, as a browser would send it."""
    boundary = uuid.uuid4().hex
    parts = [f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
             for k, v in form["fields"].items()]
    parts += [f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="p"\r\n\r\n'.encode(),
              content, f"\r\n--{boundary}--\r\n".encode()]
    request = urllib.request.Request(form["url"], data=b"".join(parts),
                                     headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        with urllib.request.urlopen(request, timeout=20) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return f"{e.code} {e.read()[:300]}"


def download(url):
    with urllib.request.urlopen(url, timeout=20) as r:
        return r.read()


def check(name, actual, expected):
    global failures
    ok = actual == expected
    failures += not ok
    print(f"{'PASS' if ok else 'FAIL'}  {name}: {actual}" + ("" if ok else f" (expected {expected})"))


def eventually(read, expected, seconds=10):
    """Asynchronous results: ask until the answer is right or time is up."""
    deadline = time.monotonic() + seconds
    while (value := read()) != expected and time.monotonic() < deadline:
        time.sleep(0.3)
    return value


def main():
    with ThreadPoolExecutor(2) as pool:
        organizer_login = pool.submit(sign_in, "organizer@example.com", "organizer")
        customer_login = pool.submit(sign_in, "customer@example.com")
        organizer_tokens, customer_tokens = organizer_login.result(), customer_login.result()
    organizer, customer = organizer_tokens["AccessToken"], customer_tokens["AccessToken"]

    word = "zq" + "".join(chr(97 + int(c, 16)) for c in uuid.uuid4().hex[:10])
    details = {"name": f"Smoke Test {word}", "category": "CONCERT", "venue": "Test Hall", "city": "Izmir"}
    check("customer cannot create an event", call("POST", "/api/v1/events", customer, details)[0], 403)
    status, event, _ = call("POST", "/api/v1/events", organizer, details)
    check("organizer creates a draft", (status, event.get("status")), (201, "DRAFT"))
    event_url = f"/api/v1/events/{event['id']}"
    check("draft is hidden from the public", call("GET", event_url)[0], 404)
    check("changing without a token is refused", call("PATCH", event_url, None, {"name": "x"})[0], 401)
    check("publish", call("PATCH", event_url, organizer, {"status": "PUBLISHED"})[1]["status"], "PUBLISHED")
    check("second read comes from the cache", [call("GET", event_url)[2].get("X-Cache") for _ in range(2)][1], "HIT")
    status, form, _ = call("POST", event_url + "/poster-uploads", organizer, {"contentType": "image/png"})
    check("signed upload form", (status, form.get("maxBytes")), (201, 5 * 1024 * 1024))
    image = b"\x89PNG\r\n\x1a\n" + uuid.uuid4().bytes
    check("upload to object storage", upload(form, image), 204)
    status, shown, _ = call("PUT", event_url + "/poster", organizer, {"uploadId": form["uploadId"]})
    check("poster is served", (status, download(shown["posterUrl"]) == image), (200, True))
    check("internal API is not exposed", call("GET", f"/internal/events/{event['id']}")[0], 404)

    now = datetime.now(UTC)
    date = {"startsAt": (now + timedelta(days=30)).isoformat(), "salesOpenAt": (now - timedelta(hours=1)).isoformat(),
            "salesCloseAt": (now + timedelta(days=29)).isoformat(),
            "categories": [{"name": "General admission", "price": 45000, "capacity": 5}]}
    dates = event_url + "/occurrences"
    key = lambda: {"Idempotency-Key": str(uuid.uuid4())}

    status, body, _ = call("GET", "/api/v1/bookings")
    check("no token is stopped at the gateway", (status, body["error"]["code"]), (401, "UNAUTHENTICATED"))
    status, body, _ = call("GET", "/api/v1/bookings", customer[:-8] + "AAAAAAAA")
    check("changed signature is refused", status, 401)
    check("ID token is refused by the service", call("GET", "/api/v1/bookings", customer_tokens["IdToken"])[0], 401)
    check("customer cannot add a date", call("POST", dates, customer, date)[0], 403)
    status, created, _ = call("POST", dates, organizer, date)
    check("organizer adds a date", status, 201)
    category = created["categories"][0]["id"]

    find = lambda: [(e["price"], e["memberPrice"]) for e in call("GET", f"/api/v1/events?q={word}&quantity=2")[1]["items"]]
    check("event becomes searchable", eventually(find, [(45000, 38250)]), [(45000, 38250)])

    body = {"categoryId": category, "quantity": 2, "expectedTotal": 76500}
    same = key()
    status, booking, head = call("POST", "/api/v1/bookings", customer, body, **same)
    check("booking with 15% discount", (status, booking.get("total")), (201, 76500))
    check("request id is returned", bool(head.get("X-Request-ID")), True)
    status, again, _ = call("POST", "/api/v1/bookings", customer, body, **same)
    check("repeated request gives the same booking", (status, again["reference"] == booking["reference"]), (200, True))
    check("organizer cannot book", call("POST", "/api/v1/bookings", organizer, body, **key())[0], 403)

    one = {"categoryId": category, "quantity": 1}
    with ThreadPoolExecutor(20) as pool:
        results = list(pool.map(lambda _: call("POST", "/api/v1/bookings", customer, one, **key())[0], range(20)))
    check("20 requests for the last 3 tickets", dict(Counter(results)), {201: 3, 409: 17})

    left = lambda: [c["available"] for o in call("GET", event_url + "/availability")[1]
                    for c in o["categories"] if c["id"] == category]
    check("public availability shows none left", left(), [0])
    check("sold out event leaves the search results", eventually(find, []), [])
    review = {"author": "Smoke T.", "rating": 5, "comment": "Not there yet"}
    status, refused, _ = call("POST", event_url + "/reviews", customer, review)
    check("review before the event is refused", (status, refused["error"]["code"]), (403, "NOT_ATTENDED"))
    check("reviews are public", call("GET", event_url + "/reviews")[0], 200)
    check("cancel", call("POST", f"/api/v1/bookings/{booking['reference']}/cancel", customer)[1]["status"], "CANCELLED")
    check("cancelled tickets are back on sale", left(), [2])
    check("cancelled tickets are searchable again", eventually(find, [(45000, 38250)]), [(45000, 38250)])
    mine = lambda: sorted(n["kind"] for n in call("GET", "/api/v1/notifications?limit=100", customer)[1]["items"]
                          if n["reference"] == booking["reference"])
    check("confirmation and cancellation notifications arrive", eventually(mine, ["BookingCancelled", "BookingCreated"]),
          ["BookingCancelled", "BookingCreated"])
    call("PATCH", event_url, organizer, {"status": "ARCHIVED"})
    check("booking service learns that the event is archived", eventually(lambda: call("GET", event_url + "/availability")[1], []), [])
    status, page, _ = call("GET", f"/api/v1/organizer/events/{event['id']}/bookings", organizer)
    check("organizer sees the bookings", (status, page["totalItems"]), (200, 4))
    check("Swagger UIs are reachable", [call("GET", f"/api/v1/{s}/docs")[0] for s in ("booking", "catalog", "notification")],
          [200] * 3)
    check("health is not exposed", call("GET", "/health")[0], 404)
    sys.exit(f"{failures} checks failed" if failures else 0)


if __name__ == "__main__":
    main()
