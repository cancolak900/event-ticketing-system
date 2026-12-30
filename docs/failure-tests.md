# Failure tests

One part of the AWS deployment was broken at a time while real requests went through the public address. [tests/failure/run.py](../tests/failure/run.py) breaks it, checks the expectations and repairs it again. What it saw, with times and log lines, is in [tests/failure/results](../tests/failure/results).

Run on 30 December 2026. All five scenarios behaved as expected.

| Broken | Observed | Recovery |
|---|---|---|
| Redis stopped | Event details still answered 200, marked `X-Cache: BYPASS`. Median time as seen from Istanbul went from 183 to 189 ms. Bookings and event changes worked. | First cache `HIT` 1.4 s after the restart |
| Notification worker stopped | Five bookings succeeded. Five messages waited in `notification.bookings` and no notification existed. | All five notifications within 1.0 s of the restart |
| `BookingCreated` published three extra times | The worker consumed all four copies. The customer has one notification. | Nothing to repair |
| Meilisearch stopped | Search answered `503 SEARCH_UNAVAILABLE`. Event details and bookings worked. Index updates were retried every 5 s. | Search showed the price changed during the outage 1.4 s after the restart |
| Unreadable message in the notification queue | Tried three times, then moved to `notification.bookings.dead` after 12.8 s. The next booking got its notification in 1.4 s. | An operator inspects, fixes and removes or replays the message |

## Redis is unavailable

- **Expected:** the cache is an optimization, so requests fall back to DynamoDB.
- **Why it works:** a failed cache call is caught, and the service skips Redis for five seconds so that a dead server does not add its timeout to every request ([cache.py](../services/catalog/app/cache.py)). The log shows `cache unavailable, using the database: ConnectionError`.
- **Business impact:** none for visitors at normal traffic. DynamoDB gets every read, which costs more and is slower under load; the [performance tests](performance.md) show by how much.
- **Limitation:** if only the connection breaks while an event is changed, Redis keeps the old copy until its five-minute lifetime ends. A restart empties Redis, so that did not happen here.

## The message consumer is stopped

- **Expected:** messages are kept and processed later.
- **Why it works:** queues and messages are durable, and a message is acknowledged only after its notification is stored.
- **Business impact:** customers get their confirmation late. The booking itself is already final and visible under *My tickets*.
- **Limitation:** the reminder record is created by the same worker. After an outage of many hours a reminder could be late.

## The same event arrives more than once

- **Expected:** no second notification or booking.
- **Why it works:** RabbitMQ delivers at least once, so repeats are normal. The notification id is derived from the message, and DynamoDB refuses to write it twice.
- **Business impact:** none.

## Search is unavailable

- **Expected:** a clear error for search only.
- **Why it works:** the index is a copy. Stock and prices are in PostgreSQL and event details in DynamoDB. While Meilisearch is down, its messages go back to the retry queue without a limit on attempts.
- **Business impact:** visitors cannot search. Links to events, bookings and cancellations keep working, and the web app says so.
- **Limitation:** there is no simpler search to fall back to.

## A message that can never be processed

- **Expected:** it is set aside and does not block the queue.
- **Why it works:** a failed message waits five seconds in a retry queue. After the third failure it goes to the dead-letter queue, which Grafana shows.
- **Business impact:** one customer misses one notification.
- **Limitation:** nobody is alerted automatically. An alarm on the dead-letter queues is the first thing to add for production.

## Run it again

`python3 tests/failure/run.py` runs all scenarios, or name some of `redis consumer duplicate search poison`. It needs an AWS login and a deployed system, and works on an event of its own.
