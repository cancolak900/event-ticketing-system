#!/usr/bin/env bash
# Runs on the EC2 host as root, started by scripts/deploy.sh from inside an unpacked release.
set -euo pipefail
cd "$(dirname "$0")/.."
secrets=/opt/gise/secrets.env

# Passwords are generated here once and never leave the host.
(umask 077; touch "$secrets"; for name in POSTGRES_PASSWORD RABBITMQ_PASSWORD MEILI_MASTER_KEY GRAFANA_PASSWORD; do
  grep -q "^$name=" "$secrets" || echo "$name=$(openssl rand -hex 24)" >> "$secrets"
done)
(umask 077; cat "$secrets" settings.env > .env)

export COMPOSE_FILE=docker-compose.prod.yml COMPOSE_PARALLEL_LIMIT=2 COMPOSE_PROGRESS=quiet
report() {
  docker compose ps -a --format 'table {{.Service}}\t{{.Status}}'
  docker compose logs --no-log-prefix --tail 15 $(docker compose ps -a --status exited --status restarting --services)
}
docker compose build --quiet
docker compose up -d --remove-orphans --wait --wait-timeout 300 || { report; exit 1; }
# A new template or new Cognito keys only take effect when Kong starts again.
if ! docker compose exec -T gateway sh -c 'cat /config/kong.yml' </dev/null | sha256sum | cmp -s - /opt/gise/kong.sha; then
  docker compose restart gateway
  docker compose exec -T gateway sh -c 'cat /config/kong.yml' </dev/null | sha256sum > /opt/gise/kong.sha
fi
# These read their files only when they start.
docker compose restart prometheus grafana

# Healthy containers are not enough: every service must answer through the gateway.
for path in catalog booking notification; do
  for attempt in $(seq 30); do
    code=$(docker compose exec -T caddy wget -q -O /dev/null "http://gateway:8000/api/v1/$path/openapi.json" </dev/null 2>/dev/null && echo ok || echo failed)
    [ "$code" = ok ] && break
    sleep 2
  done
  echo "$path through the gateway: $code"
  [ "$code" = ok ] || { report; exit 1; }
done

docker image prune -f >/dev/null
docker compose ps --format 'table {{.Service}}\t{{.Status}}'
free -m | head -3
