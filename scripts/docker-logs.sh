#!/bin/sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
ENV_FILE="$ROOT/infrastructure/docker/.env.docker"
[ -f "$ENV_FILE" ] || ENV_FILE="$ROOT/infrastructure/docker/.env.docker.example"
docker compose --env-file "$ENV_FILE" -f "$ROOT/infrastructure/docker/compose.dev.yml" logs --tail=200 -f "$@"
