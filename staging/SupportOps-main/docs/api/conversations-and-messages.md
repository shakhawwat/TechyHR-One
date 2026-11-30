# Conversations And Messages API

Purpose: document generic conversation and message endpoints.

Audience: backend and frontend engineers.

Related documents: [tickets](tickets.md), [customer portal](customer-portal.md).

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| POST | `/conversations` | Supervisor | Create conversation. |
| GET | `/conversations/ticket/{ticket_id}` | Authenticated | List conversations for a ticket. |
| GET | `/conversations/{conversation_id}` | Authenticated | Read a conversation. |
| PATCH | `/conversations/{conversation_id}` | Authenticated | Update conversation status/fields. |
| POST | `/messages` | Authenticated | Create a message. |
| GET | `/messages/conversation/{conversation_id}` | Authenticated | List conversation messages. |
| GET | `/messages/{message_id}` | Authenticated | Read a message. |

Customer chat usually uses customer portal endpoints instead of generic message endpoints. Staff workspace response sends use ticket response-draft endpoints.
