# SupportOps AI Documentation

Purpose: index the production handover documentation.

Audience: all engineers joining or operating the project.

Related documents: [../README.md](../README.md), [../PROJECT_STATUS.md](../PROJECT_STATUS.md).

## Documentation Map

Architecture:

- [System overview](architecture/system-overview.md)
- [Request lifecycle](architecture/request-lifecycle.md)
- [Authentication and RBAC](architecture/authentication-and-rbac.md)
- [Data model](architecture/data-model.md)
- [Realtime and conversation flow](architecture/realtime-and-conversation-flow.md)
- [Internal workflows](architecture/internal-workflows.md)

API:

- [API overview](api/README.md)
- [API contract audit](api/api-contract-audit.md)
- [Authentication](api/authentication.md)
- [Tickets](api/tickets.md)
- [Customer portal](api/customer-portal.md)
- [Conversations and messages](api/conversations-and-messages.md)
- [Attachments and storage](api/attachments-and-storage.md)
- [Assignments and queues](api/assignments-and-queues.md)
- [Approvals](api/approvals.md)
- [Analytics](api/analytics.md)
- [Evaluations](api/evaluations.md)
- [AI assistance](api/ai-assistance.md)
- [Error handling](api/error-handling.md)
- [Verified placeholder API examples](api/examples.md)

Services:

- [Backend service](services/backend-service.md)
- [Frontend service](services/frontend-service.md)
- [Postgres](services/postgres.md)
- [Redis](services/redis.md)
- [Ollama and LLM](services/ollama-and-llm.md)
- [Storage](services/storage.md)

Operations:

- [Local development](operations/local-development.md)
- [Environment variables](operations/environment-variables.md)
- [Database migrations](operations/database-migrations.md)
- [Seeding](operations/seeding.md)
- [Testing](operations/testing.md)
- [Deployment](operations/deployment.md)
- [Monitoring and logging](operations/monitoring-and-logging.md)
- [Backup and restore](operations/backup-and-restore.md)
- [Incident response](operations/incident-response.md)
- [Troubleshooting](operations/troubleshooting.md)

Security:

- [Authorization boundaries](security/authorization-boundaries.md)
- [Attachment security](security/attachment-security.md)
- [AI safety boundaries](security/ai-safety-boundaries.md)
- [Secrets and production checklist](security/secrets-and-production-checklist.md)

Role handovers:

- [Frontend engineer](handover/frontend-engineer.md)
- [Backend engineer](handover/backend-engineer.md)
- [DevOps engineer](handover/devops-engineer.md)
- [AI/ML engineer](handover/ai-ml-engineer.md)
- [Technical owner review](handover/technical-owner-review.md)

## Omitted Documents

No requested document is intentionally omitted. Some recommendations are explicitly labeled "Recommended, not currently implemented" where the repository has no matching implementation.

## Verification Sources

Facts in this documentation were grounded in `backend/app`, `frontend/src`, `docker-compose.yml`, `backend/.env.example`, `frontend/package.json`, OpenAPI generation from `app.main:app`, `PROJECT_STATUS.md`, and `audits/`.
