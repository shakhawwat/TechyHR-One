## Support Request Live Verification

Verification date: Friday, July 17, 2026

### Health check

- `GET http://127.0.0.1:8000/health/live`
- Status: `200 OK`
- Response: `{"status":"ok","service":"supportops-ai-backend","environment":"production"}`

### Live request

- Idempotency key: `support-demo-refund-2aaee5fc-9184-4543-b24b-af32e5e7082c`
- Customer name: `Amina Rahman`
- Subject: `Damaged headphones refund request`
- Category: `refund`
- Channel: `web`

Request payload:

```json
{
  "customer_email": "amina.workflow.66f249a8-6b02-4129-9097-8c0d028e57f9@example.com",
  "customer_name": "Amina Rahman",
  "order_number": "ORD-LIVE-a5f15b03-6940-4f43-87a3-0fac51256389",
  "subject": "Damaged headphones refund request",
  "category": "refund",
  "message": "My headphones arrived damaged and I want a refund.",
  "channel": "web"
}
```

First response:

```json
{
  "customer_id": "d6af4663-7363-4812-acb5-b0bdffc3d108",
  "order_id": "94a13324-bf47-4455-90e6-ccc81a08a086",
  "conversation_id": "113dcbf5-c833-4517-8f2a-52b790e53ffe",
  "message_id": "d0f8a7ec-01b8-456d-afdd-e59a17fd02c7",
  "ticket_id": "05eb5456-95cb-4e69-a89b-dfb53fbd7f13",
  "ticket_number": "TKT-7825C2B6AB",
  "agent_run_id": "1328615e-cbce-4452-93b7-9d1cfb699efa",
  "ticket_status": "waiting_for_approval",
  "workflow_status": "waiting_for_approval"
}
```

Second response with the same idempotency key:

```json
{
  "customer_id": "d6af4663-7363-4812-acb5-b0bdffc3d108",
  "order_id": null,
  "conversation_id": "113dcbf5-c833-4517-8f2a-52b790e53ffe",
  "message_id": "d0f8a7ec-01b8-456d-afdd-e59a17fd02c7",
  "ticket_id": "05eb5456-95cb-4e69-a89b-dfb53fbd7f13",
  "ticket_number": "TKT-7825C2B6AB",
  "agent_run_id": "1328615e-cbce-4452-93b7-9d1cfb699efa",
  "ticket_status": "waiting_for_approval",
  "workflow_status": "waiting_for_approval"
}
```

Observed idempotency behavior:

- Same `ticket_id`: yes
- Same `ticket_number`: yes
- Same `conversation_id`: yes
- Same `message_id`: yes
- Same `agent_run_id`: yes
- Same `order_id`: no

Note:

- The replay path returns `order_id: null` because `SupportRequestService._get_existing_response()` reconstructs the response from the saved message, conversation, ticket, and latest agent run, but does not restore the original order identifier.

### Foreign-order rejection

Request used customer A with customer B's order.

Response:

```json
{
  "detail": "The order does not belong to the specified customer."
}
```

- Status: `422`
- No duplicate ticket, conversation, message, agent run, approval, lifecycle event, or notification was created for the rejected request.

### Database deltas for the successful live request

```json
{
  "customers": 0,
  "conversations": 1,
  "messages": 1,
  "tickets": 1,
  "ticket_lifecycle_events": 1,
  "agent_runs": 1,
  "agent_steps": 11,
  "approvals": 1,
  "notifications": 2
}
```

### Linked persisted records

- Customer: `d6af4663-7363-4812-acb5-b0bdffc3d108`
- Order: `94a13324-bf47-4455-90e6-ccc81a08a086`
- Ticket: `05eb5456-95cb-4e69-a89b-dfb53fbd7f13`
- Ticket number: `TKT-7825C2B6AB`
- Conversation: `113dcbf5-c833-4517-8f2a-52b790e53ffe`
- Message: `d0f8a7ec-01b8-456d-afdd-e59a17fd02c7`
- Agent run: `1328615e-cbce-4452-93b7-9d1cfb699efa`
- Approval: `a329f229-d3ae-40ed-a53d-6aea98ae81ec`

Relationship checks:

- `ticket.customer_id == customer.id`
- `conversation.ticket_id == ticket.id`
- `message.conversation_id == conversation.id`
- `agent_run.ticket_id == ticket.id`
- `agent_run.conversation_id == conversation.id`
- `agent_run.triggering_message_id == message.id`
- Message metadata stored the idempotency key

Workflow state:

- Ticket status: `waiting_for_approval`
- Agent run status: `waiting_for_approval`
- Agent run intent: `return_replacement_request`
- Agent run risk level: `high`
- Agent step count: `11`
- Lifecycle events: `waiting_for_approval`
- Notifications:
  - `ticket_waiting_for_approval`
  - `supervisor_review_required`
- Approval status: `pending`

### Endpoint verification

- `GET /tickets/05eb5456-95cb-4e69-a89b-dfb53fbd7f13`: `200`
- `GET /traces/tickets/05eb5456-95cb-4e69-a89b-dfb53fbd7f13`: `200`
- `GET /memory/tickets/05eb5456-95cb-4e69-a89b-dfb53fbd7f13/context`: `200`
- `GET /traces/agent-runs/1328615e-cbce-4452-93b7-9d1cfb699efa`: `200`
- `GET /ai/approvals/a329f229-d3ae-40ed-a53d-6aea98ae81ec`: `200`

Observed route gap:

- `GET /agent-runs/1328615e-cbce-4452-93b7-9d1cfb699efa` returned `404`
- Current backend only exposes `GET /agent-runs` for listing and `GET /traces/agent-runs/{agent_run_id}` for per-run trace detail
