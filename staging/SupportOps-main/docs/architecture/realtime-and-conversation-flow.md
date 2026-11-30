# Realtime And Conversation Flow

Purpose: document chat, presence, typing, receipts, and SSE behavior.

Audience: frontend and backend engineers.

Related documents: [../api/customer-portal.md](../api/customer-portal.md), [../api/conversations-and-messages.md](../api/conversations-and-messages.md).

Customer realtime endpoints are under `/customer/tickets/{ticket_id}`. Staff realtime endpoints are under `/staff/tickets/{ticket_id}`. The frontend hook `src/hooks/use-ticket-events.ts` opens an SSE stream with bearer authentication and sends heartbeat presence updates.

```mermaid
sequenceDiagram
  participant Customer
  participant Frontend
  participant API
  participant Redis
  participant DB
  Customer->>Frontend: Open ticket chat
  Frontend->>API: GET /customer/tickets/{id}/events
  API->>Redis: Subscribe/state
  Frontend->>API: POST /customer/tickets/{id}/presence
  Customer->>Frontend: Send message
  Frontend->>API: POST /customer/tickets/{id}/messages
  API->>DB: Persist message and attachments
  API->>Redis: Publish message.committed
  API-->>Frontend: SSE event
```

Terminal `401`, `403`, and `404` responses stop staff SSE/heartbeat loops. Customer auth failure clears customer session state and redirects to claim flow where configured.
