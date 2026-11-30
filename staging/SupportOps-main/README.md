# SupportOps AI

Purpose: production handover documentation for engineers taking over the SupportOps AI codebase.

Audience: frontend, backend, DevOps, and AI/ML engineers.

Related documents: [docs/README.md](docs/README.md), [backend/README.md](backend/README.md), [frontend/README.md](frontend/README.md), [PROJECT_STATUS.md](PROJECT_STATUS.md).

SupportOps AI is a full-stack customer-support operations prototype with a FastAPI backend, PostgreSQL/pgvector persistence, Redis-backed realtime state, a Next.js internal dashboard, and a customer support portal. The current implementation supports public support intake, customer ticket access, staff ticket workspaces, assignments, lifecycle transitions, internal notes, response drafts, AI suggestions, approvals, analytics, evaluations, knowledge documents, notifications, simulations, file attachments, and server-sent realtime conversation events.

## Current Status

The newest authoritative status is in [PROJECT_STATUS.md](PROJECT_STATUS.md). As of the latest entry, role-isolation and session-replacement code paths were improved, but live role-switching, multi-tab probes, dedicated Playwright role-isolation journeys, full backend regression, full frontend regression, build, and E2E gates remain open. Do not describe the application as production-ready until those gates pass and the technical owner accepts the handover.

## Architecture

```mermaid
flowchart LR
  Customer[Customer browser] --> Next[Next.js frontend]
  Staff[Staff browser] --> Next
  Next -->|Bearer token HTTP| API[FastAPI app]
  Next -->|SSE fetch streams| API
  API --> PG[(PostgreSQL + pgvector)]
  API --> Redis[(Redis)]
  API --> Storage[Local upload storage]
  API --> Ollama[Ollama API when LLM drafting is enabled]
  API --> Services[Domain services]
  Services --> Repositories[Repositories]
  Repositories --> PG
```

## Repository Structure

| Path | Purpose |
| --- | --- |
| `backend/` | FastAPI application, SQLAlchemy models, Alembic migrations, services, repositories, tests, and backend OpenAPI snapshot. |
| `frontend/` | Next.js App Router application, customer portal, staff dashboard, React Query hooks, shared chat UI, API client, tests, and frontend OpenAPI snapshot. |
| `docs/` | Production handover documentation generated from repository inspection. |
| `audits/` | Runtime, contract, verification, and issue audit artifacts from prior recovery passes. |
| `migration-audit/` | Historical migration and regression notes. |
| `scripts/` | Repository-level helper scripts currently present in the checkout. |
| `docker-compose.yml` | Local PostgreSQL and Redis service definitions. |

## Technology Stack

| Layer | Verified implementation |
| --- | --- |
| Backend | FastAPI, Pydantic, SQLAlchemy async ORM, asyncpg, Alembic, Redis async client, PyJWT, Argon2 password hashing, LangGraph/LangChain libraries, pgvector. |
| Frontend | Next.js 16 App Router, React 19, TypeScript, React Query, Zod, Recharts, Playwright, Vitest, MSW, Tailwind CSS v4 tooling. |
| Services | PostgreSQL with pgvector image, Redis 8 Alpine. |
| AI | Deterministic fallback plus optional Ollama chat provider. |

## Roles

| Role | Summary |
| --- | --- |
| `customer` | Uses customer portal routes and customer ticket endpoints; denied from the internal dashboard. |
| `support_agent` | Uses ticket inbox and assigned-ticket workspace operations; prohibited from supervisor analytics and administrator operations. |
| `supervisor` | Can use supervisor operations such as assignment management, analytics, approvals, simulations, and lifecycle supervisor actions. |
| `administrator` | Has administrator-only management capabilities such as user/order/customer creation, knowledge administration, and evaluation administration. |

See [docs/architecture/authentication-and-rbac.md](docs/architecture/authentication-and-rbac.md) and [docs/security/authorization-boundaries.md](docs/security/authorization-boundaries.md).

## Local Services

Start PostgreSQL and Redis:

```bash
cd /home/mithon-hossain/projects/supportops-ai
docker compose up -d postgres redis
docker compose ps
docker compose exec postgres pg_isready -U supportops -d supportops_db
docker compose exec redis redis-cli ping
```

`docker-compose.yml` exposes PostgreSQL on `5432` and Redis on `6379`. It does not define backend, frontend, or Ollama containers.

## Backend Quick Start

Always use the repository virtual environment:

```bash
cd /home/mithon-hossain/projects/supportops-ai/backend
source .venv/bin/activate
cp .env.example .env
alembic upgrade head
python -m app.simulation.seed
export DEBUG=false
export ENVIRONMENT=development
export LLM_DRAFT_ENABLED=false
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Do not use system Python for backend commands.

## Frontend Quick Start

```bash
cd /home/mithon-hossain/projects/supportops-ai/frontend
npm ci
printf 'NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000\n' > .env.local
npm run dev
```

Open the URL printed by Next.js, usually `http://localhost:3000`.

## Migrations and Seeding

```bash
cd /home/mithon-hossain/projects/supportops-ai/backend
source .venv/bin/activate
alembic current
alembic upgrade head
python -m app.simulation.seed
```

Preserve database volumes and seeded data unless a technical owner explicitly approves a reset.

## Test Commands

Backend:

```bash
cd /home/mithon-hossain/projects/supportops-ai/backend
source .venv/bin/activate
python -m compileall app tests
ruff check .
pytest -q tests
```

Frontend:

```bash
cd /home/mithon-hossain/projects/supportops-ai/frontend
npm run api:types
npm run lint
npm run typecheck
npm run test
npm run build
npm run test:e2e
```

Do not run frontend typecheck and build concurrently.

## API Documentation

The backend exposes `/openapi.json`. Current generated evidence found `148` OpenAPI paths and `164` operations, with `backend/openapi.json` and `frontend/openapi.json` matching the generated backend schema.

See [docs/api/README.md](docs/api/README.md) and [docs/api/api-contract-audit.md](docs/api/api-contract-audit.md).

## Known Limitations

- Production-readiness is not established by this documentation pass.
- Compose does not currently run backend, frontend, or Ollama.
- Local attachment storage must be backed up separately from PostgreSQL.
- Same-browser and multi-tab role-switching still require live verification after the latest session-isolation changes.
- LLM model quality acceptance remains separate from deterministic fallback tests.
- Recommendations in the DevOps and security docs are labeled as not currently implemented where applicable.

## Contribution Workflow

1. Read [PROJECT_STATUS.md](PROJECT_STATUS.md) and relevant docs before changing code.
2. Keep backend commands inside `backend/.venv`.
3. Preserve existing database volumes and seeded data unless approved.
4. Update OpenAPI and frontend API types after backend contract changes.
5. Add or update focused tests with each behavior change.
6. Run relevant backend and frontend gates.
7. Update docs and audits when operational behavior changes.

Production handover documentation candidate only; technical owner review is required before operational handover.
