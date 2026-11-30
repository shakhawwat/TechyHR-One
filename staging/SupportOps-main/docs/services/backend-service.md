# Backend Service

Purpose: describe the FastAPI service.

Audience: backend and DevOps engineers.

Related documents: [../../backend/README.md](../../backend/README.md), [../operations/environment-variables.md](../operations/environment-variables.md).

Run locally:

```bash
cd /home/mithon-hossain/projects/supportops-ai/backend
source .venv/bin/activate
export DEBUG=false
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The service reads `.env` through `pydantic-settings`, connects to PostgreSQL through async SQLAlchemy/asyncpg, uses Redis for realtime state, exposes OpenAPI at `/openapi.json`, and registers routers from `app/api/router.py`.

Operational notes:

- Set `JWT_SECRET_KEY`.
- Use Alembic before running migrations-dependent code.
- `AUTH_DIAGNOSTICS_ENABLED=true` is local development/test only.
- Shutdown closes Redis and database connections through lifespan cleanup.
