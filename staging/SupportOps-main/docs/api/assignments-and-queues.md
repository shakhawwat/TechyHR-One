# Assignments And Queues API

Purpose: document support queue and assignment operations.

Audience: backend, frontend, and operations engineers.

Related documents: [tickets](tickets.md), [../security/authorization-boundaries.md](../security/authorization-boundaries.md).

Implemented in `backend/app/api/v1/assignments.py`.

| Area | Paths | Roles |
| --- | --- | --- |
| Queues | `GET/POST /assignments/queues`, `GET/PATCH /assignments/queues/{queue_id}` | Staff read, supervisor mutations |
| Agent profiles | `GET/POST /assignments/agents`, `GET/PATCH /assignments/agents/{agent_profile_id}` | Staff read, supervisor mutations |
| Memberships | `POST /assignments/agents/{agent_profile_id}/queues`, `DELETE /assignments/agents/{agent_profile_id}/queues/{queue_id}` | Supervisor |
| Ticket assignment | `GET /assignments/tickets/{ticket_id}`, `POST /preview`, `/auto-assign`, `/manual-assign`, `/reassign`, `/unassign`, `GET /history` | Staff read, supervisor mutation |
| Workload | `GET /assignments/queues/{queue_id}/workload`, `GET /assignments/agents/{agent_profile_id}/workload` | Supervisor |

Support-agent workspace must not mount supervisor-only agent directory calls.
