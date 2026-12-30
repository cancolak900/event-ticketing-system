#!/usr/bin/env bash
# Booking tests. Unit and integration suites run in parallel; integration uses its own database
# (booking_test) in the PostgreSQL container of docker-compose.yml.
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a

docker compose up -d --wait postgres >/dev/null 2>&1
docker compose exec -T postgres createdb -U booking booking_test </dev/null 2>/dev/null || true
docker build -q --target test -t gise-booking-test services/booking >/dev/null

docker run --rm gise-booking-test pytest -q tests/unit & unit=$!
docker run --rm --network event-ticketing_default \
  -e DATABASE_URL="postgresql+psycopg://booking:$POSTGRES_PASSWORD@postgres:5432/booking_test" \
  gise-booking-test pytest -q tests/integration & integration=$!

status=0; wait $unit || status=1; wait $integration || status=1
exit $status
