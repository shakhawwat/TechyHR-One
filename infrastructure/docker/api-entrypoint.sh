#!/bin/sh
set -eu
case "${DATABASE_URL:-}" in
  *"@127.0.0.1:"*|*"@localhost:"*)
    DATABASE_URL=$(printf '%s' "$DATABASE_URL" | sed -E 's/@(127\.0\.0\.1|localhost):[0-9]+/@postgres:5432/')
    export DATABASE_URL ;;
esac
case "${MIGRATION_DATABASE_URL:-}" in
  *"@127.0.0.1:"*|*"@localhost:"*)
    MIGRATION_DATABASE_URL=$(printf '%s' "$MIGRATION_DATABASE_URL" | sed -E 's/@(127\.0\.0\.1|localhost):[0-9]+/@postgres:5432/')
    export MIGRATION_DATABASE_URL ;;
esac
exec "$@"
