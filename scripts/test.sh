#!/usr/bin/env bash
# Runs every test suite in parallel. Integration suites use the containers of docker-compose.yml with
# their own database, tables, bucket, virtual host and Redis database, so development data is not touched.
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a

docker compose up -d --wait postgres redis dynamodb s3 rabbitmq meilisearch >/dev/null 2>&1
docker compose exec -T postgres createdb -U booking booking_test </dev/null 2>/dev/null || true
docker compose exec -T rabbitmq sh -c \
  "rabbitmqctl -q add_vhost test; rabbitmqctl -q set_permissions -p test ticketing '.*' '.*' '.*'" </dev/null >/dev/null 2>&1
for service in booking catalog notification; do
  docker build -q --target test -t "gise-$service-test" "services/$service" >/dev/null & builds+=($!)
done
for build in "${builds[@]}"; do wait "$build"; done

network=(--rm --network event-ticketing_default)
docker run --rm gise-booking-test pytest -q tests/unit & suites+=($!)
docker run --rm gise-catalog-test pytest -q tests/unit & suites+=($!)
docker run --rm gise-notification-test pytest -q tests/unit & suites+=($!)
docker run "${network[@]}" \
  -e DATABASE_URL="postgresql+psycopg://booking:$POSTGRES_PASSWORD@postgres:5432/booking_test" \
  gise-booking-test pytest -q tests/integration & suites+=($!)
docker run "${network[@]}" -e AWS_ACCESS_KEY_ID=test -e AWS_SECRET_ACCESS_KEY=test \
  -e DYNAMODB_ENDPOINT=http://dynamodb:8000 -e CATALOG_TABLE=catalog-test \
  -e S3_ENDPOINT=http://s3:5555 -e MEDIA_BUCKET=media-test \
  -e MEILI_URL=http://meilisearch:7700 -e MEILI_KEY="$MEILI_MASTER_KEY" -e SEARCH_INDEX=tickets-test -e REDIS_URL=redis://redis:6379/15 \
  gise-catalog-test pytest -q tests/integration & suites+=($!)
docker run "${network[@]}" -e AWS_ACCESS_KEY_ID=test -e AWS_SECRET_ACCESS_KEY=test \
  -e DYNAMODB_ENDPOINT=http://dynamodb:8000 -e NOTIFICATION_TABLE=notification-test -e RETRY_DELAY_MS=200 \
  -e RABBITMQ_URL="amqp://ticketing:$RABBITMQ_PASSWORD@rabbitmq:5672/test" \
  gise-notification-test pytest -q tests/integration & suites+=($!)
docker run "${network[@]}" -e AWS_ACCESS_KEY_ID=test -e AWS_SECRET_ACCESS_KEY=test \
  -e DYNAMODB_ENDPOINT=http://dynamodb:8000 -v "$PWD/functions/reminder:/function:ro" -w /function \
  gise-notification-test python -m pytest -q -p no:cacheprovider & suites+=($!)

status=0
for suite in "${suites[@]}"; do wait "$suite" || status=1; done
exit $status
