#!/bin/sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
COMPOSE="$ROOT/infrastructure/docker/compose.dev.yml"
ENV_FILE="$ROOT/infrastructure/docker/.env.docker"

[ -f "$ENV_FILE" ] || { echo "Missing $ENV_FILE; copy .env.docker.example and use the existing database credentials." >&2; exit 1; }
for legacy in docker-postgres-1 docker-keycloak-1; do
  if docker inspect "$legacy" >/dev/null 2>&1; then
    echo "Recovery approval required: legacy container $legacy still exists; refusing automatic replacement." >&2
    exit 2
  fi
done
docker volume inspect docker_techyhr_postgres_data docker_techyhr_keycloak_data >/dev/null
docker compose --env-file "$ENV_FILE" -f "$COMPOSE" up -d --build
