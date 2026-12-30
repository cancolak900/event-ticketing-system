# Gişe

An event ticketing platform. Organizers publish events, set ticket prices and capacities; customers search for concerts, theatre and sport and book tickets. The stock is guarded in the database, so the same ticket is never sold twice.

**Live:** [web app](https://tickets.cancolak.dev) · API: `https://tickets-api.cancolak.dev/api/v1` · Swagger: [catalog](https://tickets-api.cancolak.dev/api/v1/catalog/docs), [booking](https://tickets-api.cancolak.dev/api/v1/booking/docs), [notification](https://tickets-api.cancolak.dev/api/v1/notification/docs)

Anybody can sign up as a customer. Demo accounts for a customer and an organizer are shared privately and are not in this repository.

![Home page](docs/screenshots/home.png)

**Contents:** [How it is built](#how-it-is-built) · [Data](#data) · [Rules](#rules) · [Run it locally](#run-it-locally) · [Tests and results](#tests-and-results) · [Deploy to AWS](#deploy-to-aws) · [Monitoring](#monitoring) · [Costs](#costs) · [Architecture questions](#architecture-questions) · [Problems along the way](#problems-along-the-way) · [Known limits](#known-limits)

## How it is built

![System architecture](docs/diagrams/architecture.svg)

[docs/architecture.md](docs/architecture.md) has the [deployment diagram](docs/architecture.md#deployment), all events with their payloads, and the behaviour of cache, search and messages.

| Service | Responsible for | Database |
|---|---|---|
| [Catalog](services/catalog) | Events, posters, search, reviews | DynamoDB |
| [Booking](services/booking) | Dates, prices, stock, bookings, cancellations | PostgreSQL |
| [Notification](services/notification) and its [reminder function](functions/reminder) | Messages to customers, hourly reminders | DynamoDB |

| Part | Technology | Why |
|---|---|---|
| Services | Python, FastAPI | The OpenAPI documents come from the code and cannot get out of date |
| Gateway | Kong behind Caddy | One entry point for tokens, rate limits and routes; the same on a laptop and in the cloud |
| Sign-in and roles | Amazon Cognito | No passwords in this system |
| Cache | Redis | Shared by all copies of a service, with a lifetime for each entry |
| Search | Meilisearch | Forgives typing mistakes, filters and sorts, needs little memory |
| Messages | RabbitMQ | Retry queues and dead-letter queues without extra code |
| Reminders | AWS Lambda, EventBridge Scheduler | Runs a moment each hour, without the host |
| Posters and web files | S3, CloudFront | Private storage, delivered from the edge |
| Web app ([mockups](docs/mockups/README.md)) | React, TypeScript, Tailwind CSS | Static files, so the pages need no server. Types catch mistakes in API data early. |
| Hosting | EC2 with Docker Compose, CloudFormation | The cheapest way to run all parts for real |
| Monitoring | Prometheus, Grafana, CloudWatch Logs | Metrics show what is slow, and logs show why. The logs stay available if the host stops. |

## Data

Each service owns its database, and no other service reads it. [docs/data-model.md](docs/data-model.md) shows the tables, keys, indexes and the reasons for each database.

- **PostgreSQL:** dates, ticket categories with the real stock, bookings, and an outbox table for messages that wait to be published.
- **DynamoDB:** events, reviews and copies of ticket offers in one table; notifications and reminder records in another.
- **Sample data:** `python3 scripts/seed_demo.py` fills the system with twelve events, their posters, bookings and reviews. The events and their [posters](seed/posters) are made up.

## Rules

- Signed-in customers pay 15% less.
- A booking has 1 to 10 tickets and keeps its price, whatever happens to the price later.
- Cancelling is free until 24 hours before the start and returns the tickets to sale.
- Only customers whose booked date has passed can review an event, once.
- Organizers manage only their own events. An administrator makes somebody an organizer.
- Payment, e-mail and SMS are simulated.

[docs/decisions.md](docs/decisions.md) explains these and the other assumptions, with their reasons and limits.

## Run it locally

You need Docker and an Amazon Cognito user pool.

1. Create the user pool: `aws cloudformation deploy --stack-name gise-auth --template-file infra/auth.yaml`
2. Copy `.env.example` to `.env` and fill it in. The pool and client ids are the outputs of that stack.
3. Start everything: `docker compose up -d --build --wait`

The API is at `http://localhost:8000/api/v1`, with the Swagger pages at `/catalog/docs`, `/booking/docs` and `/notification/docs` below it. Locally, DynamoDB and S3 are replaced by emulators; Cognito is the real service.

For the web app, copy `web/.env.example` to `web/.env.local`, fill in the pool and client ids, then run `npm ci && npm run dev` in [web](web). It opens at `http://localhost:5173`.

## Tests and results

- `scripts/test.sh` runs the unit and integration tests of all services in parallel, with a real PostgreSQL and Redis.
- `npm test` in [web](web) runs the unit tests of the web app.
- `python3 scripts/smoke_gateway.py [URL]` checks a running system through the gateway with real Cognito tokens.

| | Result |
|---|---|
| Unit and integration tests | 72 unit tests and 77 integration tests of the services and the function, 12 unit tests of the web app, all passed. Two more need a real S3 bucket and are skipped by default. |
| [Functional tests](docs/functional-tests.md) | Nine scenarios on AWS, 33 of 33 checks passed |
| [Failure tests](docs/failure-tests.md) | Redis, a consumer and search were stopped, a message was repeated and one was broken. Bookings worked in every case, and nothing was lost. |
| [Load tests](docs/performance.md) | At 10, 50 and 100 users: about 170 searches and 40 bookings a second, with 0 failed requests. In the later runs with faster search, 1 of 27,312 requests failed. 50 users competing for 500 tickets bought exactly 500. |
| [Cache test](docs/performance.md#experiment-b-with-and-without-redis) | With Redis, event details went from 299 to 533 requests a second and from 166 to 93 ms, without reading DynamoDB |

## Deploy to AWS

You need the AWS CLI and the SAM CLI, signed in to an account.

1. `scripts/deploy.sh infra` creates the user pool, tables, buckets, CloudFront distribution, EC2 host and reminder function from the templates in [infra](infra).
2. `scripts/deploy.sh app` builds the committed code on the host and starts [docker-compose.prod.yml](docker-compose.prod.yml).
3. `scripts/deploy.sh web` builds the web app and publishes it on CloudFront.
4. `python3 scripts/smoke_gateway.py https://<api address>` checks the result.

Only ports 80 and 443 are open. The host is managed through AWS Session Manager, reads AWS services with its own role, and generates its passwords itself. To use your own domain, see `API_DOMAIN`, `WEB_DOMAIN` and `WEB_CERTIFICATE` in [.env.example](.env.example).

To make a registered user an organizer:

```
aws cognito-idp admin-add-user-to-group --user-pool-id <pool id> --username <e-mail> --group-name organizer
```

## Monitoring

Every request, message and error is logged as JSON in CloudWatch (`/gise/containers`, `/gise/reminder`), with the request id that the gateway returns as `X-Request-ID`. Prometheus collects request times, cache results, DynamoDB calls, queue lengths and the load of the host.

![Grafana during a load test](docs/screenshots/grafana-load-test.png)

Grafana is not public. Open it through Session Manager, which needs its plugin for the AWS CLI:

```
aws ssm start-session --target <instance id> --document-name AWS-StartPortForwardingSession \
  --parameters '{"portNumber":["3000"],"localPortNumber":["3000"]}'
```

Then go to `http://localhost:3000` and sign in as `admin` with `GRAFANA_PASSWORD` from `/opt/gise/secrets.env` on the host.

## Costs

The running system costs about **$23 a month**, almost all of it for one small machine. A production setup for 20,000 active customers, with every part in two data centres, would cost about **$1,040**, or $547 with a cheaper broker, sign-in plan and network. [docs/costs.md](docs/costs.md) has the configuration, prices and sources.

## Architecture questions

### 1. How were the services divided, and why two kinds of database?

By asking which data must change together. Price, stock and booking must, so they are one service with one transaction. Event details and reviews are read far more than they change and are not part of a sale. Notifications may be late, so they are separate and cannot slow down or break a booking.

Booking uses PostgreSQL because it needs transactions, row locks and rules in the database, such as "never fewer than zero tickets". Catalog and Notification use DynamoDB because they read single items and short lists by key, often, and need no joins. It also lets the Lambda function write a reminder without reaching into the host.

The cost of dividing is that services keep copies of each other's data, and that these copies can be a moment old. They are therefore used only for search, reviews and ownership checks, never for a price or a sale.

### 2. What if there are 100 times more searches and bookings?

The production estimate has 1 million searches and 50,000 bookings a month. A hundred times that is about 38 searches and 2 bookings a second on average. If a busy hour is ten times the average, that is 380 searches and 19 bookings a second. The [measured limits](docs/performance.md) of the single test machine were 226 and about 40. Sales of a popular event would exceed both.

| What would reach its limit | Evidence | What to do |
|---|---|---|
| Meilisearch, first | Search stayed at about 170 a second with 10 or 100 users, and a second copy of the API did not help | More Meilisearch nodes behind the API, or OpenSearch. Halving the queries for each search already gave 31% more. |
| CPU shared by APIs, workers and databases | 96 to 98% busy during bookings, and 1,730 messages waited | Separate machines for APIs, workers and databases. The services keep no state, so more copies can run behind a load balancer. |
| One consumer for each queue | It keeps messages in order | Divide queues by event id: order is needed only within an event |
| One row for a popular ticket category | All its buyers wait for the same lock. At 40 bookings a second the CPU was the limit before the lock. | Short transactions, as now. Then a waiting room before the sale, or the stock of one category divided over several rows. |
| PostgreSQL connections | Each copy of the service opens its own pool | A connection pooler such as RDS Proxy, and a read replica for lists |

DynamoDB, S3, CloudFront, Cognito and Lambda grow by themselves; there only the bill changes. The outbox of the catalog is one DynamoDB partition and would also be divided.

### 3. How are overselling, double bookings and inconsistent data prevented?

- **Overselling:** taking tickets is one `UPDATE` that also checks the stock. PostgreSQL locks the row, so the next buyer sees the new number. A `CHECK` in the table is the second protection. 50 users competing for 500 tickets bought exactly 500.
- **Double bookings:** each attempt has an `Idempotency-Key`. A repeated request returns the first booking, and a unique constraint makes a second one impossible.
- **Lost messages:** the message is saved in the same transaction as the change and published afterwards.
- **Repeated or late messages:** consumers compare versions, or refuse an id they have already stored.
- **Cache:** a change replaces the cached event at once, an older version cannot replace a newer one, and everything expires after about five minutes. Stock and prices are never cached.
- **Search:** follows through events, usually within two seconds. It can show an event that has just sold out. The event page and the booking ask PostgreSQL.

What remains: there is no transaction across services. For a moment after a change, search, reviews and the name on a new booking can show the previous state.

### 4. What is synchronous, what is asynchronous, and what happens when a part fails?

Synchronous is everything a person waits for: search, event details, prices, booking and cancelling. Asynchronous is everything that follows: notifications, the search index, ratings, the right to review, copies between services, and reminders. One synchronous call exists between services: Booking asks Catalog who owns an event if the message about a new event has not arrived yet.

These answers were [tested on the running system](docs/failure-tests.md):

| Stopped or broken | What customers noticed | Recovery |
|---|---|---|
| Notification worker | Nothing at first. Five bookings succeeded, and five messages waited in the queue. | All five notifications within a second of the restart |
| Redis | Nothing. Event details came from DynamoDB. | The cache filled itself after 1.4 s |
| Nothing: `BookingCreated` was sent three extra times | Nothing. There is one notification, not four. | Nothing to repair |
| Meilisearch | No search, with a clear message. Event pages and bookings worked. | Changes made in between appeared after 1.4 s |
| A message that cannot be processed | One missing notification. The queue went on. | Moved aside after three attempts, for a person to look at |

If RabbitMQ stops, bookings continue and messages collect in the outbox. If PostgreSQL stops, nothing can be booked and the API answers `503`, while search and event details work. These two follow from the design and were not part of the failure tests.

### 5. What are the limits of this deployment, and what would high availability cost?

Everything except the managed AWS services runs on one machine. If it stops, the whole API stops, and an update interrupts it for some seconds. The database is on the disk of that machine, without automatic backups. APIs, workers and databases compete for the same two CPUs.

High availability means that no part exists only once: containers in two data centres behind a load balancer, PostgreSQL with a standby that takes over, two cache and search nodes, a broker with three nodes, and automatic backups. That raises the cost from $23 to about $1,040 a month. The broker alone is $359 of it, more than all containers together, so SQS would be the first change. [docs/costs.md](docs/costs.md#what-the-difference-buys) compares both setups.

## Problems along the way

| Problem | Cause | Solution |
|---|---|---|
| Search was slower than expected | We first blamed the single Python process, but a second copy changed nothing. Each request made two searches in Meilisearch, which was the real limit. | One query does both jobs: 31% more searches a second |
| Results were not in the order of their dates | Showing the cheapest date of an event also changed its place in the list | The order is now part of the ranking rules |
| A customer could miss the message about a changed date | A booking made during the change was not yet visible to it | A booking holds a shared lock on its date until it is saved |
| Kong answered with errors after a deployment | It remembered container addresses for ten minutes | Shorter DNS lifetimes |
| The host could have been replaced, with its data, by an unrelated update | The template asked for the "current" Ubuntu image | A fixed image version |
| Errors of the gateway looked different from those of the services | Kong has its own error format | A small plugin gives both the same body |
| The load test reported wrong rejections | It used the same idempotency keys in each run | Keys now contain the run. The wrong results were deleted and the test repeated. |

## Known limits

- One machine: no automatic failover and no automatic backup. See [question 5](#5-what-are-the-limits-of-this-deployment-and-what-would-high-availability-cost).
- No real payments, e-mail or SMS, no seat numbers, no partial cancellation.
- Taking an event off sale does not cancel its bookings.
- Organizers are added by an administrator on the command line.
- Nobody is alerted when a message lands in a dead-letter queue. Grafana shows it.
- If Cognito replaces its signing keys, the gateway needs a new deployment to learn them.
- Rate limits are counted in each gateway, so they would need Redis with more than one.
- Search was tested with about 500 events, not with tens of thousands.
