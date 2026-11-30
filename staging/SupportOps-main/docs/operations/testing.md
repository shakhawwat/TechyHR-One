# Testing

Purpose: document exact verification commands.

Audience: all engineers.

Related documents: [../api/api-contract-audit.md](../api/api-contract-audit.md), [troubleshooting](troubleshooting.md).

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

Do not run frontend typecheck and build concurrently. DB-backed backend tests require healthy PostgreSQL/Redis.

Current verified counts must be taken from [../../PROJECT_STATUS.md](../../PROJECT_STATUS.md), not guessed.
