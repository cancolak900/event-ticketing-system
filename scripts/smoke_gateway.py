#!/usr/bin/env python3
"""End-to-end check through the local gateway with real Cognito tokens.

Needs AWS credentials and the running Compose stack. Creates two demo users on first use; their
password is DEMO_PASSWORD in .env. The event itself is inserted directly into Booking's database.
"""
import json
import subprocess
import sys
import urllib.error
import urllib.request
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV = dict(l.split("=", 1) for l in (ROOT / ".env").read_text().splitlines() if "=" in l and l[0] != "#")
GATEWAY = "http://localhost:8000"
POOL, CLIENT, PASSWORD = ENV["COGNITO_USER_POOL_ID"], ENV["COGNITO_CLIENT_ID"], ENV["DEMO_PASSWORD"]
EVENT = "smoke-event"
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


def check(name, actual, expected):
    global failures
    ok = actual == expected
    failures += not ok
    print(f"{'PASS' if ok else 'FAIL'}  {name}: {actual}" + ("" if ok else f" (expected {expected})"))


def main():
    with ThreadPoolExecutor(2) as pool:
        organizer_login = pool.submit(sign_in, "organizer@example.com", "organizer")
        customer_login = pool.submit(sign_in, "customer@example.com")
        organizer_tokens, customer_tokens = organizer_login.result(), customer_login.result()
    organizer, customer = organizer_tokens["AccessToken"], customer_tokens["AccessToken"]

    import base64
    part = organizer.split(".")[1]
    sub = str(uuid.UUID(json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))["sub"]))
    sql = (f"INSERT INTO event_refs VALUES ('{EVENT}', '{sub}', 'Smoke Test Night', 'PUBLISHED', 1) "
           "ON CONFLICT (event_id) DO UPDATE SET organizer_id = excluded.organizer_id")
    subprocess.run(["docker", "compose", "exec", "-T", "postgres", "psql", "-qU", "booking", "-c", sql],
                   cwd=ROOT, check=True, stdin=subprocess.DEVNULL)

    now = datetime.now(UTC)
    date = {"startsAt": (now + timedelta(days=30)).isoformat(), "salesOpenAt": (now - timedelta(hours=1)).isoformat(),
            "salesCloseAt": (now + timedelta(days=29)).isoformat(),
            "categories": [{"name": "General admission", "price": 45000, "capacity": 5}]}
    dates = f"/api/v1/events/{EVENT}/occurrences"
    key = lambda: {"Idempotency-Key": str(uuid.uuid4())}

    check("no token is stopped at the gateway", call("GET", "/api/v1/bookings")[0], 401)
    status, body, _ = call("GET", "/api/v1/bookings", customer[:-8] + "AAAAAAAA")
    check("changed signature is refused", status, 401)
    check("ID token is refused by the service", call("GET", "/api/v1/bookings", customer_tokens["IdToken"])[0], 401)
    check("customer cannot add a date", call("POST", dates, customer, date)[0], 403)
    status, created, _ = call("POST", dates, organizer, date)
    check("organizer adds a date", status, 201)
    category = created["categories"][0]["id"]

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

    left = lambda: [c["available"] for o in call("GET", f"/api/v1/events/{EVENT}/availability")[1]
                    for c in o["categories"] if c["id"] == category]
    check("public availability shows none left", left(), [0])
    check("cancel", call("POST", f"/api/v1/bookings/{booking['reference']}/cancel", customer)[1]["status"], "CANCELLED")
    check("cancelled tickets are back on sale", left(), [2])
    check("Swagger UI is reachable", call("GET", "/api/v1/booking/docs")[0], 200)
    check("health is not exposed", call("GET", "/health")[0], 404)
    sys.exit(f"{failures} checks failed" if failures else 0)


if __name__ == "__main__":
    main()
