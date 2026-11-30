# TechyHR One Voice Service

This package is a provider-neutral voice domain foundation. It contains a tenant-owned
call state machine, authorized orchestration service, sanitized event records,
structured lifecycle logging, transport/STT/AI/TTS/handover interfaces, deterministic
local mocks, and optional durable PostgreSQL persistence. It exposes no HTTP endpoints
and stores no raw audio or transcripts.

## Persistence

`InMemoryCallRepository` remains the lightweight unit-test implementation.
`PostgresVoiceRepository` stores call sessions and append-only lifecycle events using
an existing authorized SQLAlchemy transaction. The caller must first establish trusted
tenant context through the API membership boundary. The repository uses optimistic
versions, atomic session/event writes, idempotent provider event IDs, and database RLS.

Apply migrations from `services/api` using the migration-owner connection:

```text
.venv/bin/alembic upgrade head
```

## Local mock tests

From `services/voice`, run unit tests:

```text
../api/.venv/bin/pytest -q
```

For PostgreSQL integration tests, start the existing development database, provide
the test runtime and migration URLs through local environment configuration, and run:

```text
../api/.venv/bin/pytest -q tests/test_postgres_integration.py
```

The tests simulate call creation, ringing, acceptance, completion, cancellation,
failure, human transfer, English/Bangla speech turns, interruption, cancellation,
timeout, consent, authentication, and cross-tenant denial. They do not place calls.

## Future integrations

WebRTC/browser, LiveKit, SIP/PSTN, STT, TTS, AI response, and human routing adapters
must implement the defined ports. Room tokens and provider callbacks must be bound
to a verified tenant and call. SIP/carrier work requires approved providers, fraud
controls, consent notices, regional telecom review, and tested human fallback.

## Security limitations and next step

Production SSO, customer verification, signed provider webhooks, media encryption,
recording retention, and authorization-policy integration are not present. PostgreSQL
persistence is local-integration tested but is not exposed through an API. The next
step is an authenticated local browser-signaling proof of concept that uses the trusted
membership boundary and mock media transport; no public or carrier integration should
be introduced until that authorization flow is reviewed.
