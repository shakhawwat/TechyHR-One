# DevOps Engineer Handover

Purpose: operational setup and release guidance.

Audience: DevOps engineers.

Related documents: [../operations/local-development.md](../operations/local-development.md), [../operations/deployment.md](../operations/deployment.md), [../security/secrets-and-production-checklist.md](../security/secrets-and-production-checklist.md).

## Environment Inventory

Implemented Compose services:

- `postgres`: `pgvector/pgvector:pg17`, port `5432`, volume `supportops_postgres_data`.
- `redis`: `redis:8-alpine`, port `6379`, volume `supportops_redis_data`.

Backend and frontend Dockerfiles exist for application image builds.
`docker-compose.yml` remains local data services only. Ollama is not defined
there and is optional local/development infrastructure when
`LLM_PROVIDER=ollama`.

Production LLM generation is configured for GroqCloud with backend-private
environment variables:

- `LLM_PROVIDER`
- `GROQ_API_KEY`
- `GROQ_BASE_URL`
- `GROQ_CHAT_MODEL`
- `GROQ_TIMEOUT_SECONDS`

GroqCloud requires backend outbound HTTPS `443`. Do not expose
`GROQ_API_KEY` to the frontend or commit it to git. Port `11434` is only
needed for local Ollama when explicitly selected.

## Startup

```bash
cd /home/mithon-hossain/projects/supportops-ai
docker compose up -d postgres redis
docker compose exec postgres pg_isready -U supportops -d supportops_db
docker compose exec redis redis-cli ping
```

## Release Checklist

- Confirm current status and blockers in `PROJECT_STATUS.md`.
- Set production secrets outside git.
- Run Alembic migrations.
- Grant SupportOps internal operators platform access only through the
  explicit backend script after the user account exists:

```bash
cd /app
SUPPORTOPS_PLATFORM_ADMIN_EMAIL=operator@example.com \
SUPPORTOPS_PLATFORM_ADMIN_REASON="initial platform operator" \
python scripts/grant_platform_admin.py
```

- Run backend and frontend gates.
- Verify OpenAPI drift.
- Smoke test login, role boundaries, support intake, workspace, attachments,
  E2E conversation, and `/platform` access/denial behavior.
- Back up PostgreSQL and attachment storage before risky changes.

Known unresolved production-hardening work: CI/CD, centralized observability, object storage, secret manager integration, backup automation, production session hardening, and rollback automation are recommended but not currently implemented.
