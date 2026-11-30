# Incident Response

Purpose: provide first-response steps for local/runtime incidents.

Audience: DevOps, backend, and frontend engineers.

Related documents: [monitoring and logging](monitoring-and-logging.md), [troubleshooting](troubleshooting.md).

Initial triage:

1. Check [../../PROJECT_STATUS.md](../../PROJECT_STATUS.md) for known blockers.
2. Confirm PostgreSQL and Redis health.
3. Check backend logs for `401`, `403`, `404`, `409`, `422`, and `500`.
4. Confirm frontend `NEXT_PUBLIC_API_BASE_URL` has no `/api/v1` suffix.
5. Reproduce with a single role and record token fingerprint only if `AUTH_DIAGNOSTICS_ENABLED=true`.
6. Preserve data and logs; do not prune volumes.

Recommended, not currently implemented: on-call rota, severity policy, incident templates, and post-incident review workflow.
