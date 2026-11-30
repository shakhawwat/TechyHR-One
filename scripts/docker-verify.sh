#!/bin/sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
ENV_FILE="$ROOT/infrastructure/docker/.env.docker"
[ -f "$ENV_FILE" ] || { echo "Missing private .env.docker" >&2; exit 1; }
COMPOSE="$ROOT/infrastructure/docker/compose.dev.yml"
docker compose --env-file "$ENV_FILE" -f "$COMPOSE" ps
curl --fail --silent --show-error http://127.0.0.1:8090/api/v1/health
echo
curl --fail --silent --show-error http://127.0.0.1:8090/api/v1/ready
echo
curl --fail --silent --show-error http://127.0.0.1:8180/realms/techyhr-dev/.well-known/openid-configuration >/dev/null
docker compose --env-file "$ENV_FILE" -f "$COMPOSE" exec -T postgres sh -eu -c 'psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc "SELECT version_num FROM alembic_version; SELECT id FROM tenants WHERE id='"'"'33f45006-6d99-4934-a88c-3f8c11d8a27d'"'"'; SELECT id FROM customer_conversations WHERE id='"'"'5b587a41-2f3c-40a7-aca4-1679b27da8c2'"'"';"'
echo "Core verification passed. Authenticated browser verification: see docs/DOCKER_SETUP.md."
