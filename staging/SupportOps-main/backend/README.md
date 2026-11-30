# Backend README

Purpose: onboard backend engineers to the FastAPI service.

Audience: backend engineers and DevOps engineers.

Related documents: [../docs/README.md](../docs/README.md), [../docs/services/backend-service.md](../docs/services/backend-service.md), [../docs/api/README.md](../docs/api/README.md), [../docs/operations/local-development.md](../docs/operations/local-development.md).

## Structure

| Path | Purpose |
| --- | --- |
| `app/main.py` | Creates the FastAPI application, CORS middleware, exception handlers, auth diagnostics middleware, lifespan cleanup, and router registration. |
| `app/api/router.py` | Registers all API routers. |
| `app/api/v1/` | Route modules grouped by domain. |
| `app/core/` | Settings, database, Redis, security, dependencies, permissions, authorization, exceptions. |
| `app/models/` | SQLAlchemy ORM models. |
| `app/schemas/` | Pydantic request and response schemas. |
| `app/repositories/` | Database access helpers. |
| `app/services/` | Business logic, orchestration, validation, analytics, AI, storage, and workflow services. |
| `app/agents/` | Agent workflow state and node orchestration. |
| `app/simulation/` | Seed data and simulation runner support. |
| `alembic/` | Database migrations. |
| `tests/` | Unit and integration tests. |

## Boot Sequence

`app.main:create_application()` creates the app, installs CORS, installs exception handlers, includes `api_router`, and returns `app`. `app/api/router.py` includes health, auth, assignments, notifications, users, customers, customer portal, orders, support intake, tickets, lifecycle, conversations, messages, memory, agent runs, approvals, AI, analytics, traces, evaluations, knowledge, simulations, realtime, and storage routers.

## Request Flow

Typical route path:

```text
HTTP route -> auth dependency -> Pydantic schema -> service -> repository/model -> response schema
```

Concrete example: `POST /support/requests` is implemented in `app/api/v1/support.py`. It accepts `SupportRequestCreate`, reads `Idempotency-Key`, calls `SupportRequestService.submit_request()`, creates or finds customer/order/ticket/conversation/message workflow records, runs the agent workflow path, and returns `SupportRequestRead`.

## Configuration

Configuration is read through `app/core/config.py` using Pydantic Settings and `.env`. `JWT_SECRET_KEY` has no default and must be set. Backend commands must use:

```bash
cd /home/mithon-hossain/projects/supportops-ai/backend
source .venv/bin/activate
```

See [../docs/operations/environment-variables.md](../docs/operations/environment-variables.md).

## Authentication and Authorization

Authentication uses `/auth/login` with OAuth2 password form data and JWT bearer tokens. `app/core/dependencies.py` decodes tokens and loads users. `app/core/authorization.py` defines role dependencies:

- `AuthenticatedUser`
- `StaffUser`
- `SupervisorUser`
- `AdministratorUser`

Frontend gating is not a security boundary; backend dependencies and service checks are authoritative.

## Database Sessions

`app/core/database.py` provides async SQLAlchemy engine/session wiring. Routes generally inject `AsyncSession` through `get_db_session`. Repository methods use that session; service methods own transaction decisions where implemented.

## Models and Schemas

Models cover users, customers, orders, tickets, conversations, messages, attachments, assignments, queues, agent runs, agent steps, approvals, lifecycle events, internal notes, customer feedback, notifications, memory, knowledge, simulations, evaluations, and response drafts. Pydantic schemas in `app/schemas/` define external request/response contracts.

## Migrations

Alembic configuration is in `alembic.ini`; migrations live in `alembic/versions/`.

```bash
cd /home/mithon-hossain/projects/supportops-ai/backend
source .venv/bin/activate
alembic current
alembic upgrade head
```

## AI Drafting

`SupportDraftingService` and `app/services/llm.py` provide deterministic fallback and optional Ollama integration. `LLM_DRAFT_ENABLED=false` uses deterministic fallback. `LLM_DRAFT_ENABLED=true` uses the configured provider, currently Ollama.

## Attachments

`app/api/v1/storage.py` exposes `POST /storage/upload` and `GET /storage/download/{storage_key}`. `StorageService` stores files locally and enforces authorization on download.

## Testing

```bash
cd /home/mithon-hossain/projects/supportops-ai/backend
source .venv/bin/activate
python -m compileall app tests
ruff check .
pytest -q tests
```

Database-backed tests require PostgreSQL and Redis local services.

## Common Failure Cases

- `DEBUG=release` fails settings parsing; use `DEBUG=false` or `DEBUG=true`.
- Missing `JWT_SECRET_KEY` prevents app startup.
- PostgreSQL/Redis unavailable breaks DB-backed tests and runtime flows.
- Lazy ORM relationship access in async response serialization can cause `MissingGreenlet`; use eager loading or DTO construction inside the session.
- Role-restricted endpoints return `403` when frontend hooks mount for the wrong role.
