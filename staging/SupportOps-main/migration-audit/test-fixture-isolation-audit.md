# Test Fixture Isolation Audit

Date: July 18, 2026
Project root: `/home/mithon-hossain/projects/supportops-ai`
Mode: backend baseline recovery only

## Fixture Map

Fixture:
`anonymous_client`

- Scope: `function` (implicit)
- Resource: `fastapi.testclient.TestClient(app)`
- Creates: fresh synchronous test client with full app lifespan
- Cleanup timing: context manager exit after each test
- Mutable global state touched: app startup/shutdown side effects through lifespan
- Observed cleanup gap: does not explicitly clear `app.dependency_overrides`

Fixture:
`client`

- Scope: `function` (implicit)
- Depends on: `anonymous_client`
- Resource: authenticated `TestClient`
- Creates:
  - admin user
  - login session token
  - mutates `anonymous_client.headers`
- Cleanup timing: fixture yield ends with underlying `TestClient`
- Mutable global state touched:
  - request headers on shared `anonymous_client` instance for that test
- Observed cleanup gap:
  - headers are not restored after yield
  - no explicit `app.dependency_overrides.clear()`

Fixture:
`async_anonymous_client`

- Scope: `function`
- Resource: `httpx.AsyncClient` with `ASGITransport`
- Creates: app lifespan context, async test client
- Cleanup timing:
  - `yield`
  - finally: `app.dependency_overrides.clear()`
  - async client close
  - lifespan exit
- Mutable global state touched:
  - `app.dependency_overrides`
- Observed cleanup strength:
  - explicit dependency override cleanup exists here

Fixture:
`async_client`

- Scope: `function`
- Depends on: `async_anonymous_client`
- Resource: authenticated `AsyncClient`
- Creates:
  - admin user
  - login token
  - mutates async client headers
- Cleanup timing: inherited from `async_anonymous_client`
- Mutable global state touched:
  - async client headers for that test

## Environment Mutations At Import Time

- `EMBEDDING_PROVIDER=deterministic`
- `EMBEDDING_MODEL=deterministic-hash-v1`
- `EMBEDDING_DIMENSION=384`
- `LLM_DRAFT_ENABLED=false`
- `LLM_PROVIDER=ollama`
- `ENVIRONMENT=test`

Notes:
- These values are set at module import time in `tests/conftest.py`
- They are process-global for the whole test run
- No restoration occurs per test, which is acceptable only if all tests rely on the same baseline

## Current Isolation Risks

- Synchronous fixtures do not clear `app.dependency_overrides`
- Synchronous authenticated client mutates headers in place and does not restore them
- No database cleanup fixture is defined here; tests rely on unique data rather than per-test database reset
- Shared process-global environment is established once at import time
