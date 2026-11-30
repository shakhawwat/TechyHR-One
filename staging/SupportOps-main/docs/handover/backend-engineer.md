# Backend Engineer Handover

Purpose: practical first-day guide for backend engineers.

Audience: backend engineers.

Related documents: [../../backend/README.md](../../backend/README.md), [../api/README.md](../api/README.md), [../operations/database-migrations.md](../operations/database-migrations.md).

## First Day Setup

```bash
cd /home/mithon-hossain/projects/supportops-ai/backend
source .venv/bin/activate
python -m pip install -r requirements.txt
export DEBUG=false
alembic upgrade head
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## Adding An Endpoint

1. Add or update Pydantic schemas in `app/schemas`.
2. Add service logic in `app/services`.
3. Add repository methods in `app/repositories` if persistence is needed.
4. Add or update SQLAlchemy models in `app/models` if schema changes.
5. Add Alembic migration.
6. Add route in `app/api/v1`.
7. Use `AuthenticatedUser`, `StaffUser`, `SupervisorUser`, or `AdministratorUser`.
8. Add tests.
9. Regenerate OpenAPI and frontend types.

Verified example: `POST /support/requests` in `app/api/v1/support.py` validates `SupportRequestCreate`, calls `SupportRequestService`, persists customer/ticket/conversation/message/agent-run data, and returns `SupportRequestRead`.

## Transactions And Errors

Services should keep related mutations in one transaction where required. Map expected domain failures to `ResourceNotFoundError`, `ResourceConflictError`, `BusinessRuleError`, or `DraftValidationError` so route handlers return expected status codes.

## Quality

```bash
python -m compileall app tests
ruff check .
pytest -q tests
```
