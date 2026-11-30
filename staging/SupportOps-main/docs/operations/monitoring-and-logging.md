# Monitoring And Logging

Purpose: document available logs and diagnostics.

Audience: DevOps and backend engineers.

Related documents: [incident response](incident-response.md), [troubleshooting](troubleshooting.md).

Implemented:

- Uvicorn request logs during local backend runtime.
- FastAPI `x-request-id` response header from auth diagnostics middleware.
- Optional authenticated-request diagnostics behind `AUTH_DIAGNOSTICS_ENABLED=true` in development/test.
- Docker Compose service logs for PostgreSQL and Redis.

Commands:

```bash
docker compose logs postgres
docker compose logs redis
```

Recommended, not currently implemented: centralized structured log shipping, metrics, tracing, alerting, and dashboards.
