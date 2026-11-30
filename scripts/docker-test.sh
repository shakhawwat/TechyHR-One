#!/bin/sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
ENV_FILE="$ROOT/infrastructure/docker/.env.docker"
[ -f "$ENV_FILE" ] || { echo "Missing private .env.docker" >&2; exit 1; }
COMPOSE="$ROOT/infrastructure/docker/compose.dev.yml"
docker compose --env-file "$ENV_FILE" -f "$COMPOSE" run --rm --user root \
  -v "$ROOT/services/api/tests:/app/tests:ro" api sh -c \
  'python -m pip install --quiet pytest==9.0.1 pytest-asyncio==1.3.0 && pytest -q --asyncio-mode=auto --override-ini asyncio_default_fixture_loop_scope=session --override-ini asyncio_default_test_loop_scope=session'
