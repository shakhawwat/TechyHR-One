# API Contract Audit

Purpose: record endpoint coverage, OpenAPI drift status, and frontend consumers.

Audience: API owners, frontend engineers, and release reviewers.

Related documents: [README](README.md), [../operations/testing.md](../operations/testing.md).

## Counts

Generated from `app.main:app` on 2026-08-01:

| Source | Paths | Operations | Matches current generated backend schema |
| --- | ---: | ---: | --- |
| Current app OpenAPI | 148 | 164 | Source |
| `backend/openapi.json` | 148 | 164 | Yes |
| `frontend/openapi.json` | 148 | 164 | Yes |

Command used:

```bash
cd /home/mithon-hossain/projects/supportops-ai/backend
source .venv/bin/activate
export DEBUG=false
python - <<'PY'
import json
from pathlib import Path
from app.main import app
schema = app.openapi()
print(len(schema["paths"]))
print(sum(1 for methods in schema["paths"].values() for method in methods if method in {"get","post","put","patch","delete"}))
PY
```

## Complete Endpoint Inventory By Group

| Group | Operations | Representative paths |
| --- | ---: | --- |
| Health | 2 | `/health/live`, `/health/ready` |
| Authentication | 3 | `/auth/login`, `/auth/me`, `/auth/permissions` |
| Assignments | 21 | `/assignments/queues`, `/assignments/agents`, `/assignments/tickets/{ticket_id}/preview`, `/assignments/tickets/{ticket_id}/manual-assign`, `/assignments/tickets/{ticket_id}/history` |
| Notifications | 9 | `/notifications`, `/notifications/unread-count`, `/notifications/sla/scan`, `/notifications/{notification_recipient_id}/read` |
| Users | 2 | `/users`, `/users/{user_id}` |
| Customers | 4 | `/customers`, `/customers/by-user/{user_id}`, `/customers/{customer_id}` |
| Customer Portal | 11 | `/customer/portal/claims/exchange`, `/customer/tickets`, `/customer/tickets/{ticket_id}/messages`, `/customer/tickets/{ticket_id}/events`, `/customer/tickets/{ticket_id}/feedback` |
| Orders | 6 | `/orders`, `/orders/verify/public`, `/orders/by-number/{order_number}`, `/orders/{order_id}` |
| Support Intake | 1 | `/support/requests` |
| Tickets and Lifecycle | 23 | `/tickets`, `/tickets/{ticket_id}/workspace`, `/tickets/{ticket_id}/internal-notes`, `/tickets/{ticket_id}/response-drafts/{draft_id}/send`, `/tickets/{ticket_id}/resolve` |
| Conversations | 4 | `/conversations`, `/conversations/ticket/{ticket_id}`, `/conversations/{conversation_id}` |
| Messages | 3 | `/messages`, `/messages/conversation/{conversation_id}`, `/messages/{message_id}` |
| Memory | 13 | `/memory/tickets/{ticket_id}/context`, `/memory/conversations/{conversation_id}/summary`, `/memory/customers/{customer_id}`, `/memory/tickets/{ticket_id}/related` |
| Agent Runs | 1 | `/agent-runs` |
| Approvals | 1 | `/approvals` |
| AI Operations | 10 | `/ai/tickets/{ticket_id}/process`, `/ai/runs/{agent_run_id}`, `/ai/approvals/{approval_request_id}/approve` |
| Analytics | 9 | `/analytics/overview`, `/analytics/tickets`, `/analytics/queues`, `/analytics/memory` |
| Traces | 3 | `/traces/agent-runs/{agent_run_id}`, `/traces/tickets/{ticket_id}` |
| Evaluations | 13 | `/evaluations/agent-runs/{agent_run_id}`, `/evaluations/datasets`, `/evaluations/executions` |
| Knowledge Base | 9 | `/knowledge/documents`, `/knowledge/search`, `/knowledge/embeddings/backfill` |
| Simulations | 7 | `/simulations`, `/simulations/{simulation_run_id}/execute`, `/simulations/{simulation_run_id}/report` |
| Realtime | 5 | `/staff/tickets/{ticket_id}/events`, `/staff/tickets/{ticket_id}/presence`, `/staff/tickets/{ticket_id}/messages/{message_id}/read` |
| Storage | 2 | `/storage/upload`, `/storage/download/{storage_key}` |

Exact request bodies, query parameters, response schemas, and documented status codes are in OpenAPI. Do not hand-edit generated schema files.

## Frontend Consumers Discovered

Frontend calls were found in `frontend/src/lib/api/client.ts`, `frontend/src/hooks`, `frontend/src/app/dashboard`, `frontend/src/app/support`, `frontend/src/components`, and `frontend/src/features/evaluations`.

Primary consumed endpoint groups:

- Authentication
- Support intake
- Customer portal
- Tickets/workspace/lifecycle/internal notes/response drafts
- Assignments and queues
- Analytics
- Approvals and AI review
- Agent runs and traces
- Evaluations
- Storage
- Realtime

Endpoint groups with limited or no direct frontend consumer coverage in the current dashboard include low-level users/customers/order management, notification inbox actions, knowledge administration breadth, memory mutation breadth, and simulations.

Frontend calls without matching backend route: none found in the current OpenAPI snapshot during this audit.

## Drift Policy

Regenerate OpenAPI and frontend types whenever backend routes, schemas, status codes, or auth requirements change. CI recommendation, not currently implemented: compare generated backend OpenAPI to committed `backend/openapi.json` and `frontend/openapi.json`, then run `npm run api:types` and fail on diff.
