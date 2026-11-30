#!/bin/sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
ENV_FILE="$ROOT/infrastructure/docker/.env.docker"
[ -f "$ENV_FILE" ] || { echo "Missing private .env.docker" >&2; exit 1; }
COMPOSE="$ROOT/infrastructure/docker/compose.dev.yml"
echo "Current database revision:"
docker compose --env-file "$ENV_FILE" -f "$COMPOSE" exec api alembic current
echo "Code migration heads:"
docker compose --env-file "$ENV_FILE" -f "$COMPOSE" exec api alembic heads
echo "No migration was applied. Confirm a fresh backup, then rerun with --apply." 
[ "${1:-}" = "--apply" ] || exit 0
docker compose --env-file "$ENV_FILE" -f "$COMPOSE" exec api alembic upgrade head
