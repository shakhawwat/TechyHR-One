# Backup And Restore

Purpose: document backup responsibilities.

Audience: DevOps engineers.

Related documents: [postgres](../services/postgres.md), [storage](../services/storage.md).

PostgreSQL data lives in Compose volume `supportops_postgres_data`. Redis data lives in `supportops_redis_data`. Attachment bytes are stored outside PostgreSQL by the backend storage service and must be backed up separately.

Recommended backup commands, adapt credentials securely:

```bash
docker compose exec postgres pg_dump -U supportops supportops_db > supportops_db.sql
```

Recommended, not currently implemented: encrypted scheduled backups, restore drills, point-in-time recovery, object-storage snapshots, and retention policies.
