# PostgreSQL

Purpose: document the database service.

Audience: DevOps and backend engineers.

Related documents: [../operations/database-migrations.md](../operations/database-migrations.md), [../operations/backup-and-restore.md](../operations/backup-and-restore.md).

`docker-compose.yml` defines service `postgres` using image `pgvector/pgvector:pg17`, container `supportops-postgres`, port `5432:5432`, and volume `supportops_postgres_data`.

Health check:

```bash
docker compose exec postgres pg_isready -U supportops -d supportops_db
```

Do not delete or recreate volumes during handover without explicit approval.
