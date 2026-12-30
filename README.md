# Gişe

An event ticketing platform. Organizers publish events, set ticket prices and capacities; customers search for concerts, theatre and sport and book tickets. The stock is guarded in the database, so the same ticket is never sold twice.

**Live:** [web app](https://tickets.cancolak.dev) · API docs: [catalog](https://tickets-api.cancolak.dev/api/v1/catalog/docs), [booking](https://tickets-api.cancolak.dev/api/v1/booking/docs), [notification](https://tickets-api.cancolak.dev/api/v1/notification/docs)

![Home page](docs/screenshots/home.png)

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
| Metrics and dashboards | Prometheus, Grafana, CloudWatch | working |
| Hosting | EC2 with Docker Compose, CloudFront, S3, CloudWatch Logs | working |
| Web app ([mockups](docs/mockups/README.md)) | React, TypeScript, Tailwind CSS | working |

## Run it locally

You need Docker and an Amazon Cognito user pool.

1. Create the user pool: `aws cloudformation deploy --stack-name gise-auth --template-file infra/auth.yaml`
2. Copy `.env.example` to `.env` and fill it in. The pool and client ids are the outputs of that stack.
3. Start everything: `docker compose up -d --build --wait`

The API is at `http://localhost:8000/api/v1` and the Swagger UIs are at `/api/v1/catalog/docs` and `/api/v1/booking/docs`. Locally, DynamoDB and S3 are replaced by emulators; Cognito is the real service.

For the web app, copy `web/.env.example` to `web/.env.local`, fill in the pool and client ids, then run `npm ci && npm run dev` in [web](web). It opens at `http://localhost:5173`.

`python3 scripts/seed_demo.py` fills the system with twelve sample events, their posters, bookings and reviews. The events and their [posters](seed/posters) are made up.

## Tests

- `scripts/test.sh` runs the unit and integration tests of all services in parallel. They use a real PostgreSQL and Redis, and cover concurrent requests for the last ticket and reads while Redis is down.
- `npm test` in [web](web) runs the unit tests of the web app.
- `python3 scripts/smoke_gateway.py` checks the running stack through the gateway with real Cognito tokens.

| Results | |
|---|---|
| [Functional tests](docs/functional-tests.md) | Nine scenarios with inputs, results and evidence |
| [Failure tests](docs/failure-tests.md) | Redis, a consumer and search are stopped, a message is repeated, a message is broken |
| [Performance tests](docs/performance.md) | 10 to 100 users, and event details with and without the cache |

## Monitoring

Every request, message and error is logged as JSON in CloudWatch (`/gise/containers`, `/gise/reminder`), with the request id that the gateway returns as `X-Request-ID`. Prometheus collects request times, cache results, DynamoDB calls, queue lengths and the load of the host.

![Grafana during a load test](docs/screenshots/grafana-load-test.png)

Grafana is not public. Open it through Session Manager, which needs its plugin for the AWS CLI:

```
aws ssm start-session --target <instance id> --document-name AWS-StartPortForwardingSession \
  --parameters '{"portNumber":["3000"],"localPortNumber":["3000"]}'
```

Then go to `http://localhost:3000` and sign in as `admin` with `GRAFANA_PASSWORD` from `/opt/gise/secrets.env` on the host.

## Deploy to AWS

You need the AWS CLI and the SAM CLI, signed in to an account.

1. `scripts/deploy.sh infra` creates the user pool, tables, buckets, CloudFront distribution, EC2 host and reminder function from the templates in [infra](infra).
2. `scripts/deploy.sh app` builds the committed code on the host and starts [docker-compose.prod.yml](docker-compose.prod.yml).
3. `scripts/deploy.sh web` builds the web app and publishes it on CloudFront.
4. `python3 scripts/smoke_gateway.py https://<api address>` checks the result.

Only ports 80 and 443 are open. The host is managed through AWS Session Manager, reads AWS services with its own role, and generates its passwords itself. To use your own domain, see `API_DOMAIN`, `WEB_DOMAIN` and `WEB_CERTIFICATE` in [.env.example](.env.example).
