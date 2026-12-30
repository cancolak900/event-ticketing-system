#!/usr/bin/env bash
# Runs every test suite in parallel. Integration suites use the containers of docker-compose.yml with
# their own database, table, bucket and Redis database, so development data is not touched.
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a

docker compose up -d --wait postgres redis dynamodb s3 >/dev/null 2>&1
docker compose exec -T postgres createdb -U booking booking_test </dev/null 2>/dev/null || true
for service in booking catalog; do
  docker build -q --target test -t "gise-$service-test" "services/$service" >/dev/null & builds+=($!)
done
for build in "${builds[@]}"; do wait "$build"; done

network=(--rm --network event-ticketing_default)
docker run --rm gise-booking-test pytest -q tests/unit & suites+=($!)
docker run --rm gise-catalog-test pytest -q tests/unit & suites+=($!)
docker run "${network[@]}" \
  -e DATABASE_URL="postgresql+psycopg://booking:$POSTGRES_PASSWORD@postgres:5432/booking_test" \
  gise-booking-test pytest -q tests/integration & suites+=($!)
docker run "${network[@]}" -e AWS_ACCESS_KEY_ID=test -e AWS_SECRET_ACCESS_KEY=test \
  -e DYNAMODB_ENDPOINT=http://dynamodb:8000 -e CATALOG_TABLE=catalog-test \
  -e S3_ENDPOINT=http://s3:5555 -e MEDIA_BUCKET=media-test -e REDIS_URL=redis://redis:6379/15 \
  gise-catalog-test pytest -q tests/integration & suites+=($!)

status=0
for suite in "${suites[@]}"; do wait "$suite" || status=1; done
exit $status
