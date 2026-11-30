# Redis

Purpose: document Redis usage.

Audience: DevOps and backend engineers.

Related documents: [../architecture/realtime-and-conversation-flow.md](../architecture/realtime-and-conversation-flow.md).

`docker-compose.yml` defines service `redis` using image `redis:8-alpine`, container `supportops-redis`, port `6379:6379`, append-only persistence, and volume `supportops_redis_data`.

Health check:

```bash
docker compose exec redis redis-cli ping
```

Redis supports realtime/presence state. PostgreSQL remains the durable source for tickets, messages, and attachments metadata.
