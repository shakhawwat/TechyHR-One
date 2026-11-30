# Deployment

Purpose: record deployable-service facts and release checklist.

Audience: DevOps and technical owners.

Related documents: [environment variables](environment-variables.md), [secrets checklist](../security/secrets-and-production-checklist.md).

Implemented infrastructure is local Compose for PostgreSQL and Redis only.
Application container definitions now exist for the FastAPI backend and Next.js
frontend, but this repository still does not provision production networking,
compute, database, cache, object storage, secrets, or observability
infrastructure.

Container contract:

- Backend image build context: `backend/`.
- Backend Dockerfile: `backend/Dockerfile`.
- Backend container port: `8000`.
- Backend command: `uvicorn app.main:app --host 0.0.0.0 --port 8000`.
- Backend healthcheck path: `GET /health/live`.
- Backend readiness path for orchestrators: `GET /health/ready`, which checks
  PostgreSQL and Redis.
- Frontend image build context: `frontend/`.
- Frontend Dockerfile: `frontend/Dockerfile`.
- Frontend container port: `3000`.
- Frontend command: `npm run start -- -H 0.0.0.0 -p 3000`.
- Frontend build argument/runtime variable: `NEXT_PUBLIC_API_BASE_URL`.

Migration contract:

Run Alembic as an explicit release step, not as a side effect of starting the
backend container:

```bash
alembic upgrade head
```

The backend container includes `alembic.ini` and migration files so the same
image can be used for a one-off migration job with production environment
variables injected by the deployment platform.

Storage contract:

- Default development/test provider: local filesystem storage.
- Default local path: `/tmp/supportops_storage`.
- Production-capable provider: private S3-compatible object storage selected
  with `STORAGE_PROVIDER=object` or `STORAGE_PROVIDER=s3`.
- Object storage must be private; the backend performs tenant/resource
  authorization before reading stored objects or creating signed URLs.
- Production deployments that keep local storage must mount a durable writable
  volume at `LOCAL_STORAGE_DIR`.

External dependencies:

- PostgreSQL with pgvector.
- Redis.
- GroqCloud outbound HTTPS when `LLM_PROVIDER=groq`.
- Optional Ollama-compatible LLM endpoint only when `LLM_PROVIDER=ollama`.
- Optional Firebase Admin identity verification when Firebase settings are
  configured.
- Optional private S3-compatible object storage for production attachments.

Dependency contract:

- Default backend requirements are in `backend/requirements.txt` and are used
  by the production FastAPI Dockerfile.
- Optional local semantic embedding dependencies are isolated in
  `backend/requirements-ml.txt`.
- The default production backend image intentionally excludes
  `sentence-transformers`, torch, CUDA, cuDNN, and NVIDIA runtime packages.
- Install `backend/requirements-ml.txt` only in environments that explicitly
  select `EMBEDDING_PROVIDER=local` or
  `EMBEDDING_PROVIDER=sentence-transformers`.

Development release flow:

1. Confirm `PROJECT_STATUS.md` has no blocking gates for the target release.
2. Start PostgreSQL and Redis.
3. Run backend migrations.
4. Run backend tests.
5. Refresh OpenAPI/types if contracts changed.
6. Run frontend lint, typecheck, tests, build, and E2E.
7. Run live smoke tests for login, support intake, ticket workspace, attachments, and role isolation.

Recommended, not currently implemented: staging environment, CI/CD pipeline,
automated backups, centralized logs, metrics, uptime checks, blue/green
deploys, rollback automation, production network topology, and cloud resource
provisioning.
