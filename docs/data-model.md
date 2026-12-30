# Data models

Each service owns its data, and no other service reads its database. Money is a whole number of kurus (45000 is ₺450.00). Times are stored in UTC and shown in Istanbul time.

| Database | Owner | Why this kind |
|---|---|---|
| PostgreSQL | Booking | Stock, booking and outgoing message must change together, and the database itself must refuse impossible states (`CHECK`, `UNIQUE`). A transaction with row locks does exactly that. |
| DynamoDB | Catalog | Event details are read by id, many times for each change. Reads by key stay fast at any size. Searching is the job of Meilisearch, so no joins or free queries are needed. |
| DynamoDB | Notification | A list for each customer, written once and read newest first. The Lambda function can write to it without a connection to the host. |

## PostgreSQL: Booking

```mermaid
erDiagram
    event_refs ||--o{ occurrences : "takes place on"
    occurrences ||--o{ ticket_categories : "offers"
    occurrences ||--o{ bookings : "is for"
    ticket_categories ||--o{ bookings : "is sold in"

    event_refs {
        varchar event_id PK "id from Catalog"
        varchar organizer_id "Cognito user id"
        varchar name
        varchar status "DRAFT, PUBLISHED, ARCHIVED"
        int version "newest seen"
    }
    occurrences {
        uuid id PK
        varchar event_id FK
        timestamptz starts_at
        timestamptz sales_open_at
        timestamptz sales_close_at
        timestamptz created_at
    }
    ticket_categories {
        uuid id PK
        uuid occurrence_id FK
        varchar name "unique for the date"
        int price "kurus"
        int capacity
        int available "the real stock"
        int version "grows with each change"
    }
    bookings {
        uuid id PK
        varchar reference UK "GS- and 8 characters"
        varchar user_id "Cognito user id"
        varchar event_id
        uuid occurrence_id FK
        uuid category_id FK
        varchar event_name "copied when booked"
        varchar category_name "copied when booked"
        int quantity
        int unit_price "copied when booked"
        int discount
        int total
        varchar status "CONFIRMED, CANCELLED"
        varchar idempotency_key "unique for the user"
        timestamptz created_at
        timestamptz cancelled_at
    }
    outbox {
        int sequence PK
        uuid event_id UK "id of the message"
        varchar type
        jsonb payload
        timestamptz created_at
        timestamptz published_at "null while waiting"
    }
```

`outbox.event_id` is the id of the message itself, not of an event on sale. The id of that event is inside `payload`.

A date without ticket categories can exist while the organizer is still preparing it.

| Rule in the database | Protects against |
|---|---|
| `0 <= available <= capacity` | Selling more than exists, returning more than was sold |
| `UNIQUE (user_id, idempotency_key)` | A second booking from a repeated request |
| `UNIQUE (reference)` | Two bookings with the same reference |
| `sales_open_at < sales_close_at <= starts_at` | Impossible sale periods |
| `UNIQUE (occurrence_id, name)` | Two categories with the same name on one date |

| Index | Used for |
|---|---|
| `bookings (user_id, created_at DESC)` | My tickets |
| `bookings (event_id, created_at DESC)` | The bookings of an event, for its organizer |
| `bookings (category_id)`, `occurrences (event_id)`, `occurrences (starts_at)` | Joins, dates of an event |
| `outbox (sequence) WHERE published_at IS NULL` | Finding waiting messages without reading the published ones |

Names and prices are copied into the booking. If the organizer changes a price later, old bookings keep theirs.

The schema is created by the [migrations](../services/booking/alembic/versions).

## DynamoDB: Catalog

One table with the keys `pk` and `sk`, and one index, `gsi1`. Everything about an event shares its partition key.

| Item | `pk` | `sk` | `gsi1pk` / `gsi1sk` | Contents |
|---|---|---|---|---|
| Event | `EVENT#<id>` | `META` | `ORG#<organizer>` / `<createdAt>#<id>` | Name, category, venue, city, description, status, `posterKey`, `ratingSum`, `reviewCount`, `version` |
| Review | `EVENT#<id>` | `REVIEW#<user>` | `REVIEWS#<event>` / `<createdAt>#<id>` | Author, rating, comment |
| Copy of a ticket category | `EVENT#<id>` | `OFFER#<category>` | | Price, tickets left, dates, `version` |
| Copy of a booking | `EVENT#<id>` | `ATTENDEE#<user>#<reference>` | | Start time, active or cancelled |
| Counted rating | `DONE#<message>` | `DONE` | | Deleted by DynamoDB after 14 days |
| Waiting message | `OUTBOX` | `<time>#<message>` | | Type and payload. Removed once published. |

| Question | How it is answered |
|---|---|
| Show an event | Read by key |
| List my events | `gsi1`, partition of the organizer |
| Show reviews, newest first | `gsi1`, partition of the reviews of the event |
| May this customer review? | Query `ATTENDEE#<user>#` in the partition of the event |
| Has this customer reviewed before? | The key itself: a second write with the same key is refused |

Two organizers' tabs cannot overwrite each other: a change is written only if `version` is still the one that was read. Otherwise it is read and applied again.

Posters are files in S3. The event stores only the key, for example `posters/<event>/<upload>`.

## DynamoDB: Notification

| Item | `pk` | `sk` | `gsi1pk` / `gsi1sk` | Contents |
|---|---|---|---|---|
| Notification | `USER#<id>` | `<time>#<message>` | | Kind, title, text, booking reference |
| Latest state of a booking | `BOOKING#<reference>` | `STATE` | `REMINDER#<UTC day>` / `<startsAt>#<reference>` | Event, start time, status, `remindedAt` |

The index holds only confirmed bookings that have not been reminded yet. The reminder function reads two of its partitions, today and tomorrow, however many bookings exist in total. Sending a reminder removes the booking from the index in the same transaction.

## Consistency between the services

There is no transaction across services. Each service is correct by itself, and copies follow through events, normally within a second or two. The functions that depend on a copy are chosen so that a short delay does no harm: search, reviews and notifications. Everything that costs money reads the original in PostgreSQL. [architecture.md](architecture.md#events-between-services) describes what happens to late and repeated messages.
