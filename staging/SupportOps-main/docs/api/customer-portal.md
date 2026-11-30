# Customer Portal API

Purpose: document customer-facing ticket access.

Audience: frontend and backend engineers.

Related documents: [realtime and conversation flow](../architecture/realtime-and-conversation-flow.md), [attachments](attachments-and-storage.md).

Implemented in `backend/app/api/v1/customer_portal.py`.

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/customer/portal/claims/exchange` | Exchange a claim token for a customer bearer session. |
| GET | `/customer/tickets` | List customer-visible tickets. |
| GET | `/customer/tickets/{ticket_id}` | Read one customer-visible ticket. |
| GET | `/customer/tickets/{ticket_id}/messages` | Read customer-visible conversation history. |
| POST | `/customer/tickets/{ticket_id}/messages` | Send customer follow-up. |
| GET | `/customer/tickets/{ticket_id}/events` | SSE stream. |
| POST | `/customer/tickets/{ticket_id}/presence` | Update presence. |
| POST | `/customer/tickets/{ticket_id}/typing` | Update typing state. |
| POST | `/customer/tickets/{ticket_id}/messages/{message_id}/delivered` | Delivery receipt. |
| POST | `/customer/tickets/{ticket_id}/messages/{message_id}/read` | Read receipt. |
| POST | `/customer/tickets/{ticket_id}/feedback` | Submit feedback. |

Frontend consumers live in `frontend/src/app/support` and `frontend/src/lib/api/client.ts`.

Customer tokens are separate from staff tokens.
