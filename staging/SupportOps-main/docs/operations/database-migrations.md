# Database Migrations

Purpose: document Alembic workflow.

Audience: backend and DevOps engineers.

Related documents: [postgres](../services/postgres.md), [backup and restore](backup-and-restore.md).

Commands:

```bash
cd /home/mithon-hossain/projects/supportops-ai/backend
source .venv/bin/activate
alembic current
alembic upgrade head
```

Create a new migration after model changes:

```bash
alembic revision --autogenerate -m "describe_change"
```

Review generated migrations manually before applying. Recommended, not currently implemented: automated migration drift checks in CI.
