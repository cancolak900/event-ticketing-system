# Architecture

- [System overview](#system-overview)
- [Services](#services)
- [Events between services](#events-between-services)
- [Cache and search](#cache-and-search)
- [Deployment](#deployment)
- [API conventions](#api-conventions)

## System overview

![System architecture](diagrams/architecture.svg)

Kong checks the token before a protected request reaches a service. The services check it again, together with the role and the owner, because a mistake in one gateway route must not open an endpoint.

## Services

| Service | Responsible for | Owns | Never does |
|---|---|---|---|
| **Catalog** | Events, posters, search, reviews and ratings | Events and reviews in DynamoDB, the search index, the cache | Decide whether a ticket can be sold |
| **Booking** | Dates, ticket categories, prices, stock, bookings, cancellations | Everything in PostgreSQL | Change event details |
| **Notification** | Messages to customers, reminders | Notifications and reminder records in its own DynamoDB table | Call the other services |

The borders follow one question: *which data must change together?* Price, stock and booking do, so they are in one service and one transaction. Event details are read far more often than they change and have nothing to do with a sale. Notifications may arrive a little late, so they must not be able to slow down or break a booking.

Each service is a separate image with its own database, tests and API document. API and worker are two containers of the same image, so they can be scaled and stopped separately. No service has credentials for another one's database. Catalog and Notification use the role of the host, which could reach both tables: a limit of running on one machine.

Data of another service is only used as a copy, and each copy is updated by events:

| Copy | Kept by | Owner | Used for |
|---|---|---|---|
| Event name, status, organizer | Booking (`event_refs`) | Catalog | Ownership check, name on the booking |
| Price and tickets left | Catalog (`OFFER#…`, search index) | Booking | Search only |
| Who has booked which date | Catalog (`ATTENDEE#…`) | Booking | Who may write a review |

## Events between services

All events go through the topic exchange `gise.events`.

| Event | Published by | Consumed by | Effect |
|---|---|---|---|
| `EventUpdated` | Catalog | Booking worker | Updates the copy in `event_refs` |
| | | Catalog worker | Rebuilds the search documents of the event |
| `TicketAvailabilityChanged` | Booking | Catalog worker | Updates price and stock in the search index |
| `BookingCreated` | Booking | Notification worker | Confirmation, reminder record |
| | | Catalog worker | Remembers who may review |
| `BookingRescheduled` | Booking | Notification worker | Tells the customer the new date, moves the reminder |
| | | Catalog worker | Remembers the new date |
| `BookingCancelled` | Booking | Notification worker | Refund message, removes the reminder |
| | | Catalog worker | Takes the right to review back |
| `ReviewSubmitted` | Catalog | Catalog worker | Adds the rating to the event |

### Payloads

The message properties carry `message_id` (a UUID) and `type`. The body is JSON:

```jsonc
// BookingCreated, BookingRescheduled, BookingCancelled
{ "occurredAt": "2026-12-30T10:15:02.114+00:00", "reference": "GS-7K4M9QXA", "userId": "…",
  "eventId": "…", "eventName": "Blue Hour Trio", "occurrenceId": "…", "startsAt": "2027-02-19T17:30:00+00:00",
  "categoryName": "Standing", "quantity": 2, "total": 76500 }

// TicketAvailabilityChanged
{ "categoryId": "…", "occurrenceId": "…", "eventId": "…", "categoryName": "Standing",
  "price": 45000, "memberPrice": 38250, "capacity": 120, "available": 37,
  "startsAt": "…", "salesOpenAt": "…", "salesCloseAt": "…", "version": 84 }

// EventUpdated
{ "id": "…", "organizerId": "…", "name": "Blue Hour Trio", "category": "CONCERT", "venue": "…", "city": "Istanbul",
  "description": "…", "status": "PUBLISHED", "posterKey": "posters/…", "ratingSum": 14, "reviewCount": 3, "version": 9 }

// ReviewSubmitted
{ "eventId": "…", "reviewId": "…", "rating": 5 }
```

`EventUpdated` and `TicketAvailabilityChanged` carry the full new state and a version, not only the difference. A late or repeated message therefore changes nothing, and the newest one is always enough.

### From a booking to a notification

```mermaid
sequenceDiagram
    actor C as Customer
    participant K as Kong
    participant B as Booking API
    participant P as PostgreSQL
    participant W as Booking worker
    participant R as RabbitMQ
    participant N as Notification worker
    participant D as DynamoDB

    C->>K: POST /bookings, Idempotency-Key
    K->>B: token is valid
    B->>P: one transaction: stock, booking, outbox
    P-->>B: committed
    B-->>C: 201 with the reference
    Note over C,B: The customer waits only until here
    W->>P: read new outbox rows
    W->>R: BookingCreated
    R-->>W: confirmed
    W->>P: mark as published
    R->>N: BookingCreated
    N->>D: store the notification, unless it exists
    N-->>R: acknowledged
```

### What happens when something goes wrong

| Problem | Answer |
|---|---|
| The service stops after saving but before publishing | The event is in the outbox table, saved in the same transaction as the change. The worker publishes it later. |
| The same message arrives twice | The notification id comes from the message id, and DynamoDB refuses a second write. Copies compare a version or time. Ratings store a marker for each counted message. |
| Messages arrive in the wrong order | An older version never replaces a newer one. One consumer at a time is active for each queue. |
| Processing fails | The message waits five seconds in `<queue>.retry`. After three failures it moves to `<queue>.dead`. |
| A database or Meilisearch is down | The message is fine, so it is retried without a limit until the system is back. |
| RabbitMQ is down | Bookings go on. Events collect in the outbox tables. |

Messages are used for work that the customer does not need to wait for and that must not fail the booking. With direct calls, a booking would need Notification, Catalog, Meilisearch and Redis all to be up, and would take as long as all of them together. The price is that search and notifications are a moment behind.

## Cache and search

**Redis** holds the details of single events, which are read often and changed rarely.

- *Filling:* a miss reads DynamoDB and stores the event. A change by the organizer or a new rating replaces the cached copy at once.
- *Lifetime:* five minutes plus a random part of up to 30 seconds, so that entries do not expire together.
- *Old data:* each entry has the version of the event, and a small Lua script refuses to replace a newer entry with an older one. If Redis cannot be reached during a change, the old copy lives until its lifetime ends.
- *Never cached:* prices and tickets left. The event page reads them from PostgreSQL through the Booking API.
- The `X-Cache` header of the answer says `HIT`, `MISS` or `BYPASS`.

**Meilisearch** holds one document for each ticket category of each date, not one for each event. "Two tickets under ₺500 on Friday" must be true for one category. With one document per event, the price of the balcony could match together with the free places of the ground floor. Results are reduced to one per event.

The worker rebuilds the documents of an event from DynamoDB after each change. The index can be lost and rebuilt with `python -m app.worker reindex` in the catalog worker. Search may show an event whose last ticket was sold a second ago; the event page, the price request and the booking always ask PostgreSQL.

## Deployment

![Deployment](diagrams/deployment.svg)

- **Network:** only Caddy publishes ports. PostgreSQL, Redis, RabbitMQ and Meilisearch are reachable only inside the Docker network. Prometheus and Grafana listen on the host itself, and an administrator reaches them through Session Manager. There is no SSH port.
- **Files:** both buckets are private. CloudFront is the only reader, and uploads need a form that the Catalog service signs for five minutes, one file type and at most 5 MB.
- **Permissions:** the host and the function have IAM roles limited to the tables, folders and log groups they use. There are no AWS keys on the host.
- **Passwords** of PostgreSQL, RabbitMQ, Meilisearch and Grafana are generated on the host at the first deployment and never leave it.
- **Infrastructure as code:** five CloudFormation stacks in [infra](../infra). [scripts/deploy.sh](../scripts/deploy.sh) creates and updates them.

This is a low-cost setup. A production setup, with its price, is in [costs.md](costs.md#production).

## API conventions

- **Versions:** the version is in the path (`/api/v1/…`), because it is easy to see, to route and to test. New optional fields do not change the version. A breaking change would get `/api/v2` on a new Kong route, next to the old one.
- **Errors** always look the same, for example `{"error": {"code": "NOT_ENOUGH_TICKETS", "message": "…", "details": {"requested": 2, "available": 1}}}`. Programs use `code`, people read `message`.
- **Status codes:** `401` without a valid token, `403` without the right, `404` for unknown and unpublished events, `409` when a rule forbids it, `422` for wrong input, `429` above the rate limit, `503` when search is down.
- **Lists:** search and bookings use `page` and `pageSize`. DynamoDB lists (reviews, notifications, my events) use a `cursor`, because DynamoDB cannot jump to a page.
- **Documents:** [catalog](openapi/catalog.v1.json), [booking](openapi/booking.v1.json) and [notification](openapi/notification.v1.json) as OpenAPI files, exported with [scripts/export_openapi.py](../scripts/export_openapi.py). The Swagger pages are linked in the [README](../README.md).
