# Analytics API

Purpose: document supervisor analytics endpoints.

Audience: frontend and backend engineers.

Related documents: [../handover/frontend-engineer.md](../handover/frontend-engineer.md).

All analytics endpoints are in `backend/app/api/v1/analytics.py` and require `SupervisorUser`.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/analytics/overview` | Overview metrics. |
| GET | `/analytics/tickets` | Ticket metrics. |
| GET | `/analytics/agent-runs` | Agent-run metrics. |
| GET | `/analytics/approvals` | Approval metrics. |
| GET | `/analytics/sla` | SLA metrics. |
| GET | `/analytics/queues` | Queue metrics. |
| GET | `/analytics/agents` | Agent metrics. |
| GET | `/analytics/safety` | Safety metrics. |
| GET | `/analytics/memory` | Memory metrics. |

Frontend hooks are in `frontend/src/hooks/use-analytics.ts`. Support-agent routes must not mount these hooks.
