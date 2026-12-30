# Gişe

An event ticketing platform. Organizers publish events, set ticket prices and capacities; customers search for concerts, theatre and sport and book tickets. The stock is guarded in the database, so the same ticket is never sold twice.

> Work in progress. The booking service, sign-in and API gateway work end to end; the catalog, search, notifications and web app are next.

## How it is built

| Part | Technology | State |
|---|---|---|
| Booking service: dates, stock, prices, bookings | Python, FastAPI, PostgreSQL | working |
| Catalog service: events, posters, reviews, search | FastAPI, DynamoDB, Redis, Meilisearch, S3 | next |
| Notification service | FastAPI, RabbitMQ, DynamoDB | planned |
| API gateway | Kong | working |
| Sign-in and roles | Amazon Cognito | working |
| Web app | React, TypeScript | [designed](docs/mockups/README.md) |

## Run it locally

You need Docker and an Amazon Cognito user pool.

1. Create the user pool: `aws cloudformation deploy --stack-name gise-auth --template-file infra/auth.yaml`
2. Copy `.env.example` to `.env` and fill it in. The pool and client ids are the outputs of that stack.
3. Start everything: `docker compose up -d --build --wait`

The API is at `http://localhost:8000/api/v1` and its Swagger UI at `http://localhost:8000/api/v1/booking/docs`.

## Tests

- `scripts/test-booking.sh` runs the unit and integration tests, including concurrent requests for the last ticket, against a real PostgreSQL.
- `python3 scripts/smoke_gateway.py` checks the running stack through the gateway with real Cognito tokens.
