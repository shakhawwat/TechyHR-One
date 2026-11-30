# Secrets And Production Checklist

Purpose: list production security requirements and non-implemented recommendations.

Audience: DevOps, security, and technical owners.

Related documents: [../operations/environment-variables.md](../operations/environment-variables.md), [authorization boundaries](authorization-boundaries.md).

Never commit:

- Real `JWT_SECRET_KEY`
- Production database password
- Production connection strings
- API keys
- Raw bearer tokens
- Customer claim tokens
- Private keys

Production checklist:

- Replace all placeholder secrets.
- Use a secret manager. Recommended, not currently implemented.
- Use TLS termination. Recommended, not currently implemented in repo.
- Move staff/customer sessions to a hardened production session design. Current frontend uses localStorage bearer tokens.
- Configure CORS for production origins only.
- Configure persistent object storage for attachments.
- Configure database backups and restore drills.
- Configure centralized logs and monitoring.
- Run full backend, frontend, build, E2E, and live role-isolation gates.
- Confirm OpenAPI snapshots and generated frontend types are current.

This checklist does not assert production readiness.
