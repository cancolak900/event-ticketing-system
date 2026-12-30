# Functional tests

These scenarios run through the public address of the AWS deployment with real Cognito accounts. [scripts/smoke_gateway.py](../scripts/smoke_gateway.py) creates its own event and checks 33 results. The output of 30 December 2026, 33 of 33 passed, is in [evidence/gateway-checks.txt](evidence/gateway-checks.txt).

| Scenario | Input | Expected | Actual |
|---|---|---|---|
| Authorized and unauthorized changes | The organizer creates, changes and publishes an event. A customer, a visitor without a token and a token with a changed signature try the same. | Only the organizer succeeds | `201` and `PUBLISHED` for the organizer, `403` for the customer, `401` for the others. Another organizer gets `403 NOT_EVENT_OWNER` (integration tests and the web app). |
| Search and a later change | Search for a new event, sell its last tickets, cancel two | Found with its price, gone when sold out, found again | Found with ₺450 and ₺382.50 for members, then no result, then found again |
| Cached request and a change | Read an event twice, then change it | Second read is a hit, the change shows at once | `X-Cache: HIT`. The new description is served after a change ([failure tests](failure-tests.md), integration tests). |
| Booking and cancellation | Two tickets at ₺450, then cancel | ₺765 with 15% off; the stock goes down and back up | `201` with `total` 76500 kurus, `CANCELLED`, two tickets available again |
| No tickets left; repeated request | Book when sold out; send one booking twice with the same `Idempotency-Key` | Refused; the second answer is the first booking | `409`; `200` with the same reference and no second booking |
| Many requests for the last tickets | 20 at once for the last 3 tickets; 50 users for 500 tickets | Never more sold than exist | 3 bookings and 17 refusals; exactly 500 sold in PostgreSQL ([performance tests](performance.md#many-users-few-tickets)) |
| Event and notification | Book and cancel | Both notifications appear without the booking waiting for them | `BookingCreated` and `BookingCancelled` notifications arrive within seconds |
| Scheduled operation | A booking for an event that starts within 24 hours | The next hourly run sends one reminder | `due: 1, sent: 1`, and none in the following run ([log](evidence/reminder-log.txt)) |
| Poster upload and reading | Signed form, upload to S3, read through CloudFront | Stored; readable only through CloudFront | Upload `204`, the same bytes come back through CloudFront; a direct S3 address gives `403` |

## Unit and integration tests

`scripts/test.sh` runs them in parallel, and [CI](../.github/workflows/ci.yml) runs them for every pull request.

| Part | Unit | Integration | What they cover |
|---|---:|---:|---|
| Booking | 31 | 34 | Prices, dates, concurrent sales, idempotency, ownership, outbox |
| Catalog | 23 | 34 (2 skipped) | Cache, search, reviews, posters, tokens |
| Notification | 14 | 11 | Repeated and late messages, retries, dead letters |
| Reminder function | 4 | | One reminder per booking and date |
| Web app | 12 | | Prices, typed amounts, Istanbul dates |

Two of the catalog tests need a real S3 bucket and are skipped by default, so 77 of the 79 integration tests run.
