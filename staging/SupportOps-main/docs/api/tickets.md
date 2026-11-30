# Tickets API

Purpose: summarize ticket, workspace, note, draft, and lifecycle contracts.

Audience: frontend and backend engineers.

Related documents: [customer portal](customer-portal.md), [conversations and messages](conversations-and-messages.md).

Ticket endpoints are implemented in `backend/app/api/v1/tickets.py` and `backend/app/api/v1/ticket_lifecycle.py`.

| Area | Paths | Auth |
| --- | --- | --- |
| Ticket CRUD/list | `POST /tickets`, `GET /tickets`, `GET /tickets/by-number/{ticket_number}`, `GET /tickets/customer/{customer_id}`, `GET/PATCH /tickets/{ticket_id}` | Authenticated/staff according to dependency and service checks |
| Internal notes | `GET/POST /tickets/{ticket_id}/internal-notes`, `PATCH /tickets/{ticket_id}/internal-notes/{note_id}` | Staff |
| Workspace | `GET /tickets/{ticket_id}/workspace` | Staff |
| Response drafts | `POST /tickets/{ticket_id}/response-drafts`, `PATCH /tickets/{ticket_id}/response-drafts/{draft_id}`, `POST .../validate`, `POST .../discard`, `POST .../send` | Staff |
| Lifecycle | `GET /tickets/{ticket_id}/lifecycle`, `GET /tickets/{ticket_id}/lifecycle/history`, `POST /triage`, `/start-work`, `/wait-for-customer`, `/wait-for-approval`, `/resolve`, `/close`, `/reopen`, `/transition` | Authenticated/supervisor mixed |

Frontend consumers include staff inbox, ticket detail, and workspace pages under `frontend/src/app/dashboard/tickets`.

Side effects include ticket creation/update, lifecycle event creation, internal-note persistence, response-draft persistence, message creation on send, and notification or summary invalidation where services apply.
