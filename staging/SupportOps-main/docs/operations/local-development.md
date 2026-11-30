# Local Development

Purpose: provide exact local startup commands.

Audience: all engineers.

Related documents: [environment variables](environment-variables.md), [testing](testing.md).

Start services:

```bash
cd /home/mithon-hossain/projects/supportops-ai
docker compose up -d postgres redis
docker compose exec postgres pg_isready -U supportops -d supportops_db
docker compose exec redis redis-cli ping
```

Backend:

```bash
cd /home/mithon-hossain/projects/supportops-ai/backend
source .venv/bin/activate
export DEBUG=false
export ENVIRONMENT=development
export LLM_DRAFT_ENABLED=false
alembic upgrade head
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Frontend:

```bash
cd /home/mithon-hossain/projects/supportops-ai/frontend
npm ci
printf 'NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000\n' > .env.local
npm run dev
```

Known local issue from audits: Snap VS Code shells can set Podman variables that point to a stale static directory. Use the documented safe Compose environment workaround from `PROJECT_STATUS.md` if `docker compose ps` reports a Podman static-directory mismatch.
