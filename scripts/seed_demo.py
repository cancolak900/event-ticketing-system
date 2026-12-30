"""Fills a running system with the sample events, posters, bookings and reviews, through the public API only.

    python scripts/seed_demo.py [https://api.example.com]

Needs an AWS login that may manage users in the Cognito pool; the password of all sample accounts is DEMO_PASSWORD in
.env. Takes about four minutes: an event can only be reviewed after it has taken place, so every reviewed event first
gets a date that starts three minutes from now.

Run it again later to keep a demonstration alive: existing events that have no date in more than 45 days get their later
dates, and the sample customer gets the bookings that are missing.
"""
import random
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

from smoke_gateway import POOL, ROOT, call, cognito, sign_in, upload

API = "/api/v1"
ORGANIZER, CUSTOMER = "demo.organizer@example.com", "demo.customer@example.com"
GUESTS = {"elif.k@example.com": "Elif K.", "mert.t@example.com": "Mert T.", "deniz.a@example.com": "Deniz A.",
          "zeynep.o@example.com": "Zeynep Ö."}

# name, category, venue, city, [(days from today, hour in Istanbul)], [(ticket, TRY, capacity)], description, [(rating, comment)]
EVENTS = [
    ("Blue Hour Trio", "CONCERT", "Yeldeğirmeni Sahnesi", "Istanbul", [(9, 20), (16, 20), (47, 20), (74, 20), (102, 20)],
     [("Standing", 450, 120), ("Balcony seat", 620, 40)],
     "Piano, double bass and drums in a former church in Kadıköy. The trio plays its new album from start to finish, "
     "then takes requests.\n\nDoors open one hour before the concert. Cloakroom is free.",
     [(5, "The slow piece at the end had the whole room silent. Sit on the balcony if you can."),
      (4, "Wonderful sound, a little warm inside."), (5, "They really do take requests. Go.")]),
    ("Night Ferry Live", "CONCERT", "Beşiktaş Pier", "Istanbul", [(12, 21), (26, 21), (45, 21), (73, 21), (108, 21)],
     [("Lower deck", 520, 200), ("Upper deck", 780, 80)],
     "Three hours on the Bosphorus with a live band on the lower deck and the city on both sides. The ferry leaves on "
     "time and does not come back for latecomers.",
     [(5, "Passing under the bridge while the band played was worth the ticket alone."), (3, "Great band, long queue for tea.")]),
    ("Brass on the Hill", "CONCERT", "Çamlıca Amphitheatre", "Istanbul", [(20, 19), (52, 19), (81, 19), (116, 19)],
     [("Bench", 600, 400), ("Front bench", 900, 60)],
     "Fourteen players, no microphones and a view over the whole city. Bring a cushion and a jacket.",
     [(5, "Loud, joyful, unforgettable."), (5, "My daughter wants a trombone now.")]),
    ("Low Tide Sessions", "CONCERT", "Moda Sea Club", "Istanbul", [(23, 20), (24, 20), (44, 20), (72, 20), (100, 20)],
     [("General admission", 680, 150)],
     "Ambient guitar and field recordings of the Marmara Sea, played on the pier at low tide.",
     [(4, "Calm and beautiful. Dress warmly.")]),
    ("The Cherry Stone", "THEATRE", "Kızılay Stage", "Ankara", [(8, 20), (15, 20), (22, 20), (43, 20), (71, 20), (99, 20)],
     [("Stalls", 380, 180), ("Balcony", 260, 90), ("Box for one", 750, 8)],
     "Two sisters return to sell the orchard they grew up in. By the second act neither remembers why.\n\n"
     "120 minutes with one interval. In Turkish with English surtitles.",
     [(5, "Sharp, funny and then suddenly not funny at all."), (4, "The surtitles are easy to read from the balcony."),
      (4, "Strong second act.")]),
    ("Last Letter from the Lighthouse", "THEATRE", "Kordon Playhouse", "Izmir", [(11, 20), (18, 20), (46, 20), (67, 20), (95, 20)],
     [("Stalls", 340, 140), ("Student", 170, 60)],
     "A keeper writes to the ship that never answered. A play for one actor, one lamp and a storm.",
     [(5, "One person on stage and I forgot to breathe."), (4, "The storm scene!")]),
    ("Twelve Angry Cats", "THEATRE", "Bahariye Stage", "Istanbul", [(6, 15), (13, 15), (13, 20), (48, 15), (76, 15), (104, 15)],
     [("Adult", 320, 160), ("Child", 180, 100)],
     "Who opened the tuna? Eleven cats are certain, one is asleep. A courtroom comedy for ages 7 and up.",
     [(5, "The sleeping cat steals the show."), (5, "Children and grandparents laughed at different jokes."), (4, "Too short!")]),
    ("Two Chairs", "THEATRE", "Black Box Çankaya", "Ankara", [(14, 20), (50, 20), (78, 20), (106, 20)],
     [("Seat", 290, 50)],
     "Two people meet every Thursday and never talk about the obvious thing. 70 minutes, no interval.",
     [(3, "Slow start, but the ending stays with you.")]),
    ("Bridge to Bridge 10K", "SPORT", "Karaköy start line", "Istanbul", [(38, 9), (66, 9), (101, 9)],
     [("Runner", 400, 3000), ("Grandstand", 150, 500)],
     "Ten kilometres along the Golden Horn on closed roads. Runners collect their number at the start from 07:30.", []),
    ("Northside v Harbour", "SPORT", "Harbour Arena", "Izmir", [(10, 19), (53, 19), (80, 19), (109, 19)],
     [("Upper ring", 220, 1200), ("Lower ring", 420, 600), ("Courtside", 1500, 2)],
     "The derby. Last season it went to overtime twice. Doors open 90 minutes before the tip-off.",
     [(5, "What a finish."), (4, "Upper ring has the best view for the price.")]),
    ("Indoor Open", "SPORT", "Kültürpark Courts", "Izmir", [(17, 11), (18, 11), (19, 14), (59, 11), (87, 11), (115, 11)],
     [("Day ticket", 350, 300), ("Centre court", 850, 80)],
     "Three days of indoor tennis. Qualifiers on the first two days, both finals on the last.",
     [(4, "You sit so close that you hear the strings.")]),
    ("Sprint Night", "SPORT", "Konya Velodrome", "Konya", [(28, 18), (56, 18), (84, 18), (112, 18)],
     [("Stand", 250, 700), ("Inner track", 550, 120)],
     "Keirin, sprint and madison finals in one evening, with the lights down and the crowd inside the track.",
     [(5, "Stand inside the track once in your life.")]),
]

# What the sample customer has: events to review, and bookings for the second-last date that can still be cancelled.
ATTENDED = {"Two Chairs", "Blue Hour Trio", "The Cherry Stone"}
PLANNED = {"Night Ferry Live", "Twelve Angry Cats"}


def need(result, *statuses):
    status, body, _ = result
    if status not in statuses:
        sys.exit(f"Unexpected answer {status}: {body}")
    return body


def iso(moment):
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def slug(name):
    return name.lower().replace(" ", "-")


def main():
    people = [CUSTOMER, *GUESTS]
    with ThreadPoolExecutor(3) as pool:
        tokens = dict(zip(people, pool.map(lambda e: sign_in(e)["AccessToken"], people)))
    organizer = sign_in(ORGANIZER, "organizer")["AccessToken"]
    for email, name in ((ORGANIZER, "Demo Organizer"), (CUSTOMER, "Demo Customer")):
        cognito("admin-update-user-attributes", "--user-pool-id", POOL, "--username", email,
                "--user-attributes", f"Name=name,Value={name}")

    existing, cursor = {}, ""
    while cursor is not None:
        page = need(call("GET", f"{API}/organizer/events?limit=100{cursor and '&cursor=' + cursor}", organizer), 200)
        existing |= {e["name"]: e["id"] for e in page["items"] if e["status"] == "PUBLISHED"}
        cursor = page["nextCursor"]
    booked = need(call("GET", f"{API}/bookings?pageSize=100", tokens[CUSTOMER]), 200)["items"]
    booked = [b for b in booked if b["status"] == "CONFIRMED"]

    now = datetime.now(UTC).replace(microsecond=0)
    midnight = (now + timedelta(hours=3)).replace(hour=0, minute=0, second=0) - timedelta(hours=3)  # Istanbul
    started = now + timedelta(minutes=3)
    guests = random.Random(7)

    def book(token, category, quantity):
        body = {"categoryId": category["id"], "quantity": quantity}
        key = str(uuid.uuid4())
        for _ in range(20):  # the booking service hears that the event is published a moment later
            answer = call("POST", f"{API}/bookings", token, body, **{"Idempotency-Key": key})
            if answer[0] != 404:
                break
            time.sleep(0.5)
        return need(answer, 200, 201)

    def add_date(event_id, tickets, starts, closes):
        return need(call("POST", f"{API}/events/{event_id}/occurrences", organizer, {
            "startsAt": iso(starts), "salesOpenAt": iso(now - timedelta(days=1)), "salesCloseAt": iso(closes),
            "categories": [{"name": n, "price": p * 100, "capacity": c} for n, p, c in tickets]}), 201)

    def add_upcoming(event_id, tickets, dates):
        return [add_date(event_id, tickets, at := midnight + timedelta(days=d, hours=h), at - timedelta(hours=1))
                for d, h in dates]

    def extend(entry):
        """Returns whether a new date has to begin before the script may end."""
        name, tickets, dates, event_id = entry[0], entry[5], entry[4], existing[entry[0]]
        starts = [datetime.fromisoformat(o["startsAt"]) for o in
                  need(call("GET", f"{API}/organizer/events/{event_id}/occurrences", organizer), 200)]
        latest, upcoming = max(starts, default=now), []
        if latest < now + timedelta(days=45):
            upcoming = add_upcoming(event_id, tickets, [(d, h) for d, h in dates if midnight + timedelta(days=d) > latest])
        mine = [datetime.fromisoformat(b["startsAt"]) for b in booked if b["eventId"] == event_id]
        attend = name in ATTENDED and not any(s < now for s in mine)
        if attend:
            night = add_date(event_id, tickets, started, started - timedelta(seconds=10))
            book(tokens[CUSTOMER], night["categories"][0], 2)
        plan = name in PLANNED and len(upcoming) > 1 and not any(s > now + timedelta(days=45) for s in mine)
        if plan:
            book(tokens[CUSTOMER], upcoming[-2]["categories"][0], 2)
        print(f"{name}: {len(upcoming)} new dates{', customer attends' * attend}{', customer books' * plan}", flush=True)
        return attend

    def create(entry):
        name, category, venue, city, dates, tickets, description, reviews = entry
        event = need(call("POST", f"{API}/events", organizer, {"name": name, "category": category, "venue": venue,
                                                                "city": city, "description": description}), 201)
        path = f"{API}/events/{event['id']}"
        form = need(call("POST", f"{path}/poster-uploads", organizer, {"contentType": "image/jpeg"}), 201)
        if upload(form, (ROOT / "seed/posters" / f"{slug(name)}.jpg").read_bytes()) != 204:
            sys.exit(f"The poster of {name} was not stored.")
        need(call("PUT", f"{path}/poster", organizer, {"uploadId": form["uploadId"]}), 200)

        upcoming = add_upcoming(event["id"], tickets, dates)
        first_night = add_date(event["id"], tickets, started, started - timedelta(seconds=10)) if reviews else None
        need(call("PATCH", path, organizer, {"status": "PUBLISHED"}), 200)
        for guest in list(GUESTS)[:len(reviews)]:
            book(tokens[guest], first_night["categories"][0], 1)
        for guest in guests.sample(list(GUESTS), 2):
            chosen = guests.choice(upcoming)["categories"][0]
            book(tokens[guest], chosen, guests.randint(2, 6))
        if name in ATTENDED:
            book(tokens[CUSTOMER], first_night["categories"][0], 2)
        if name in PLANNED:
            book(tokens[CUSTOMER], upcoming[-2]["categories"][0], 2)
        if name == "Northside v Harbour":  # its courtside seats show the sold-out state
            book(tokens["elif.k@example.com"], upcoming[0]["categories"][2], 2)
        print(f"{name}: {len(upcoming)} dates", flush=True)
        return event["id"], reviews

    # Three at a time keeps the requests under the rate limit of the gateway.
    with ThreadPoolExecutor(3) as pool:
        created = list(pool.map(create, [e for e in EVENTS if e[0] not in existing]))
        begins = list(pool.map(extend, [e for e in EVENTS if e[0] in existing]))
    if not created and not any(begins):
        return print("Done")
    wait = (started - datetime.now(UTC)).total_seconds() + 5
    print(f"Waiting {wait:.0f} s for the first nights to begin", flush=True)
    time.sleep(max(0, wait))
    for event_id, reviews in created:
        for (email, author), (rating, comment) in zip(GUESTS.items(), reviews):
            need(call("POST", f"{API}/events/{event_id}/reviews", tokens[email],
                      {"author": author, "rating": rating, "comment": comment}), 201, 409)
    print("Done")


if __name__ == "__main__":
    main()
