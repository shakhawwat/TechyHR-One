# API Documentation

Purpose: index the backend API contract and summarize endpoint groups.

Audience: frontend, backend, QA, and DevOps engineers.

Related documents: [api contract audit](api-contract-audit.md), [../architecture/authentication-and-rbac.md](../architecture/authentication-and-rbac.md).

## Source Of Truth

The executable source of truth is the FastAPI app in `backend/app/main.py` and routers in `backend/app/api/v1/`. The generated OpenAPI snapshots are:

- `backend/openapi.json`
- `frontend/openapi.json`

Fresh generation on 2026-08-01 using `backend/.venv` found `148` paths and `164` operations. Both existing snapshots matched the generated backend schema.

Generate OpenAPI:

```bash
cd /home/mithon-hossain/projects/supportops-ai/backend
source .venv/bin/activate
export DEBUG=false
python - <<'PY'
import json
from app.main import app
print(json.dumps(app.openapi(), indent=2))
PY
```

Refresh frontend types after intentionally refreshing `frontend/openapi.json`:

```bash
cd /home/mithon-hossain/projects/supportops-ai/frontend
curl --fail --silent --show-error http://127.0.0.1:8000/openapi.json -o openapi.json
npm run api:types
git diff -- openapi.json src/types/api.generated.ts
```

The backend must be running before the `curl` command. Review the diff and commit both `openapi.json` and `src/types/api.generated.ts` when the contract changed.

## Endpoint Groups

| Group | Router file | Purpose | Auth pattern |
| --- | --- | --- | --- |
| Health | `backend/app/api/v1/health.py` | Liveness and readiness | Public |
| Authentication | `auth.py` | Login, current user, permissions | Login public; current user authenticated |
| Assignments | `assignments.py` | Queues, agents, memberships, ticket assignment | Staff/supervisor mixed |
| Notifications | `notifications.py` | Notification inbox, SLA scan, ticket notification history | Authenticated/supervisor mixed |
| Users | `users.py` | User creation and lookup | Administrator/create, authenticated read |
| Customers | `customers.py` | Customer records | Administrator mutations; authenticated reads |
| Customer portal | `customer_portal.py` | Claim exchange, customer tickets, chat, SSE, feedback | Public claim; customer-authenticated ticket access |
| Orders | `orders.py` | Orders and public verification | Public verification; administrator mutations; authenticated reads |
| Support intake | `support.py` | Public support-request workflow | Public with idempotency key |
| Tickets | `tickets.py`, `ticket_lifecycle.py` | Ticket CRUD, workspace, notes, response drafts, lifecycle | Authenticated/staff/supervisor mixed |
| Conversations and messages | `conversations.py`, `messages.py` | Conversation/message primitives | Authenticated/supervisor mixed |
| Memory | `memory.py` | Ticket context, summaries, customer memories | Staff/supervisor mixed |
| Agent runs and AI | `agent_runs.py`, `ai.py` | Runs, process ticket, approval review/decision | Staff/supervisor mixed |
| Approvals | `approvals.py` | Approval inbox | Staff |
| Analytics | `analytics.py` | Overview, ticket, run, approval, SLA, queue, agent, safety, memory metrics | Supervisor |
| Traces | `traces.py` | Agent traces and ticket timeline | Staff |
| Evaluations | `evaluations.py` | Agent-run evaluations, datasets, executions | Authenticated/supervisor backend; frontend admin-gated |
| Knowledge | `knowledge.py` | Knowledge documents, ingestion, search, embedding backfill | Staff read/search; administrator mutations |
| Simulations | `simulations.py` | Simulation runs, execution, reports | Supervisor/administrator mixed |
| Realtime | `realtime.py` | Staff SSE, presence, typing, receipts | Staff with ticket access checks |
| Storage | `storage.py` | Upload and download attachments | Authenticated with participant authorization |

See the group-specific files in this directory for implemented flows, auth notes, frontend consumers, and [verified placeholder examples](examples.md).
