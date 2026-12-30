# Gişe

An event ticketing platform. Organizers publish events, set ticket prices and capacities; customers search for concerts, theatre and sport and book tickets. The stock is guarded in the database, so the same ticket is never sold twice.

> Work in progress. The backend runs on AWS: events, posters, search, reviews, bookings, notifications and reminders. The web app is next.

## How it is built

| Part | Technology | State |
|---|---|---|
| Booking service: dates, stock, prices, bookings | Python, FastAPI, PostgreSQL | working |
| Catalog service: events, posters, search, reviews | FastAPI, DynamoDB, Redis, Meilisearch, S3 | working |
| Notification service: confirmations, date changes, cancellations | FastAPI, DynamoDB | working |
| Events between services, with retries and dead-letter queues | RabbitMQ | working |
| API gateway | Kong | working |
| Sign-in and roles | Amazon Cognito | working |
| Hourly reminders of upcoming events | AWS Lambda, EventBridge Scheduler | working |
| Hosting | EC2 with Docker Compose, CloudFront, S3, CloudWatch Logs | working |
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

## Deploy to AWS

You need the AWS CLI and the SAM CLI, signed in to an account.

1. `scripts/deploy.sh infra` creates the user pool, tables, buckets, CloudFront distribution, EC2 host and reminder function from the templates in [infra](infra).
2. `scripts/deploy.sh app` builds the committed code on the host and starts [docker-compose.prod.yml](docker-compose.prod.yml).
3. `python3 scripts/smoke_gateway.py https://<api address>` checks the result.

Only ports 80 and 443 are open. The host is managed through AWS Session Manager, reads AWS services with its own role, and generates its passwords itself. To use your own domain, point a DNS record at the host and set `API_DOMAIN` when deploying.
