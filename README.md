# Gişe

An event ticketing platform. Organizers publish events, set ticket prices and capacities; customers search for concerts, theatre and sport and book tickets. The stock is guarded in the database, so the same ticket is never sold twice.

> Work in progress. Events, posters, bookings, notifications and sign-in work end to end behind the API gateway; search, reviews and the web app are next.

## How it is built

| Part | Technology | State |
|---|---|---|
| Booking service: dates, stock, prices, bookings | Python, FastAPI, PostgreSQL | working |
| Catalog service: events and posters | FastAPI, DynamoDB, Redis, S3 | working |
| Search and reviews in the catalog service | Meilisearch | next |
| Notification service: confirmations, date changes, cancellations | FastAPI, DynamoDB | working |
| Events between services, with retries and dead-letter queues | RabbitMQ | working |
| API gateway | Kong | working |
| Sign-in and roles | Amazon Cognito | working |
| Web app | React, TypeScript | [designed](docs/mockups/README.md) |

## Run it locally

You need Docker and an Amazon Cognito user pool.

1. Create the user pool: `aws cloudformation deploy --stack-name gise-auth --template-file infra/auth.yaml`
2. Copy `.env.example` to `.env` and fill it in. The pool and client ids are the outputs of that stack.
3. Start everything: `docker compose up -d --build --wait`

The API is at `http://localhost:8000/api/v1` and the Swagger UIs are at `/api/v1/catalog/docs` and `/api/v1/booking/docs`. Locally, DynamoDB and S3 are replaced by emulators; Cognito is the real service.

## Tests

- `scripts/test.sh` runs the unit and integration tests of all services in parallel. They use a real PostgreSQL and Redis, and cover concurrent requests for the last ticket and reads while Redis is down.
- `python3 scripts/smoke_gateway.py` checks the running stack through the gateway with real Cognito tokens.
