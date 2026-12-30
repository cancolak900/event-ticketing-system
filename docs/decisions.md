# Assumptions and design decisions

Where the business did not give a rule, one was chosen. This page lists each rule with its reason, its place in the code and its limits.

## Business rules

| Topic | Rule | Why | Where | Limit |
|---|---|---|---|---|
| Events and dates | An event can have many dates. Each date has its own sale period and ticket categories with their own price and capacity. | The same play runs on several evenings, and each evening sells out by itself. | `occurrences`, `ticket_categories` | No seat numbers: a ticket is a place in a category |
| Discount | 15% for every signed-in customer, rounded for each ticket | The total is always the shown price times the quantity | [rules.py](../services/booking/app/rules.py) | One rate for everybody, not set by the organizer |
| Price at booking | The price is read in the same transaction that takes the ticket and is saved on the booking. If the total differs from the one the customer saw, the booking is refused with `PRICE_CHANGED`. | Nobody pays a price they did not see | [bookings.py](../services/booking/app/bookings.py) | |
| Quantity | 1 to 10 tickets for each booking | Slows down bulk buying | [rules.py](../services/booking/app/rules.py) | A customer can book more than once |
| Cancellation | The whole booking, with a full refund, until 24 hours before the start | Leaves time to sell the ticket again | [rules.py](../services/booking/app/rules.py) | No partial cancellation |
| Payment | Simulated: confirming the booking counts as paid | No real money in this version | | A real payment needs a reservation that expires |
| Reviews | One for each customer and event, after a date they booked and did not cancel has started | Only people who could have been there | [reviews.py](../services/catalog/app/reviews.py) | A review cannot be edited; whether somebody really came is not checked |
| Roles | Everybody who registers is a customer. An administrator adds organizers to the Cognito group `organizer`. | Nobody can make themselves an organizer | [auth.yaml](../infra/auth.yaml) | There is no screen for administrators |
| Organizers | See and change only their own events, and cannot buy tickets | Keeps the two roles and their tests clear | Services check role and owner | An organizer needs a second account to buy |
| Capacity | Cannot go below the tickets already sold | Sold tickets stay valid | [offers.py](../services/booking/app/offers.py) | |
| Changed date | Bookings stay valid and customers get a message | The customer can still cancel | `BookingRescheduled` | No extra right to cancel within 24 hours |
| Taking an event off sale | It leaves search and cannot be booked. Bookings stay. | Archiving is not a cancellation | `ARCHIVED` | No mass refund |
| Reminder | Every hour, for confirmed bookings that start within 24 hours, once for each date | Useful, simple to verify, and must run without a user | [app.py](../functions/reminder/app.py) | Up to one hour of difference in the time of sending |
| Notifications | Stored, logged and shown in the web app | Sending e-mail or SMS needs a provider and consent | [worker.py](../services/notification/app/worker.py) | No e-mail or SMS |

## Technical decisions

**Three services instead of two or six.** Splitting further, for example reviews from the catalog, would add another deployment and more copied data without separating anything that needs to scale or fail alone.

**The stock lives in PostgreSQL and is changed by one statement.** `UPDATE … SET available = available - 2 WHERE id = … AND available >= 2` takes the row lock, checks and changes in one step. Reading first and writing afterwards would let two customers buy the last ticket. A lock in Redis would be a second system that can fail between the check and the booking.

**The client must send an `Idempotency-Key`.** If the connection breaks after "Confirm", the web app repeats the request with the same key and gets the first booking back. The same key with a different selection is refused.

**Outbox tables instead of publishing directly.** Saving a booking and sending a message are two systems. If the service stops in between, one of them would be missing. The message is therefore saved with the booking and published by the worker, possibly twice, never zero times.

**One active consumer for each queue.** It keeps the changes of an event in order without extra logic. Other workers take over if it stops. The price is that a queue is as fast as one worker, see the [100 times question](../README.md#2-what-if-there-are-100-times-more-searches-and-bookings).

**Search documents for each category and date.** Explained under [cache and search](architecture.md#cache-and-search).

**A cache for single events only.** Search answers have too many combinations to be hit often, and stock must never be old. Event details are the same for everybody and rarely change.

**Kong and Caddy instead of Amazon API Gateway.** The same gateway runs on a laptop and in the cloud, and adds no service to pay for. The gateway is a single container here. In production two copies would run behind a load balancer.

**Lambda for the reminders.** The job runs for a moment each hour and works on DynamoDB, so it does not need the host. Reminders keep going out even while the host is down.

**Own web app hosting on CloudFront.** The pages stay reachable and fast without using the small host. API calls go directly to the gateway.
