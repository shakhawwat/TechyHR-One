#!/bin/sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT/services/voice"

export PYTHONPATH="$ROOT/services/voice:$ROOT/services/api:$ROOT/services/api/.venv/lib/python3.12/site-packages:${PYTHONPATH:-}"
export DATABASE_URL="${DATABASE_URL:-postgresql+asyncpg://techyhr_runtime:local-runtime-step02@127.0.0.1:55432/techyhr}"
export GROQ_API_KEY="${GROQ_API_KEY:?Set GROQ_API_KEY before starting the gateway}"
export SIP_HOST="${SIP_HOST:-127.0.0.1}"
export SIP_PORT="${SIP_PORT:-5062}"
export SIP_ADVERTISED_HOST="${SIP_ADVERTISED_HOST:-127.0.0.1}"
export RTP_PORT_START="${RTP_PORT_START:-10000}"
export RTP_PORT_END="${RTP_PORT_END:-10050}"
export BRILLIANT_BUSINESS_NUMBER="${BRILLIANT_BUSINESS_NUMBER:-09658634099}"
export DEFAULT_TENANT_ID="${DEFAULT_TENANT_ID:-33f45006-6d99-4934-a88c-3f8c11d8a27d}"

exec "$ROOT/services/voice/.venv/bin/python" -m voice_service.gateway.runner "$@"
