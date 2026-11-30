# Full Repository Inventory: SupportOps AI

## 1. Directory & File System Tree

```text
/home/mithon-hossain/projects/supportops-ai
├── PROJECT_STATUS.md
├── docker-compose.yml
├── audits/
│   ├── full-repo-inventory.md
│   ├── backend-endpoint-inventory.md
│   ├── frontend-backend-contract-matrix.md
│   ├── seeded-user-audit.md
│   ├── seeded-customer-order-audit.md
│   ├── full-repo-issue-inventory.md
│   └── screenshots/
├── backend/
│   ├── alembic/
│   ├── app/
│   │   ├── api/
│   │   │   ├── router.py
│   │   │   └── v1/ (agent_runs, ai, analytics, approvals, assignments, auth, conversations, customer_portal, customers, evaluations, health, knowledge, memory, messages, notifications, orders, realtime, simulations, storage, support, ticket_lifecycle, tickets, traces, users)
│   │   ├── core/ (authorization, config, database, redis, security)
│   │   ├── models/ (agent_queue_membership, customer, customer_feedback, knowledge_chunk, knowledge_document, message, message_attachment, order, order_item, support_agent, support_queue, ticket, ticket_assignment, ticket_internal_note, user)
│   │   ├── repositories/
│   │   ├── schemas/
│   │   ├── services/
│   │   └── simulation/ (runner, scenarios, seed)
│   └── tests/
└── frontend/
    ├── openapi.json
    ├── src/
    │   ├── app/
    │   │   ├── dashboard/ (overview, agent-runs, approvals, employees, evaluations, memory, queues, safety, sla, tickets, workforce)
    │   │   ├── forbidden/
    │   │   ├── login/
    │   │   └── support/ (intake chatbot, claim, tickets/[ticketId])
    │   ├── components/ (chat, layout, shell, ui, workspace)
    │   ├── hooks/ (use-agents.ts, use-analytics.ts, use-ticket-events.ts)
    │   ├── lib/ (api/auth.ts, api/client.ts, api/errors.ts, presentation, workforce)
    │   ├── providers/ (auth-provider.tsx)
    │   └── types/ (api.generated.ts, domain.ts)
    ├── tests/
    └── e2e/ (customer-agent-conversation.spec.ts, agent-runs.spec.ts, agent-workspace.spec.ts)
```

## 2. Authentication Providers & Session Keys
- **Staff Session Key**: `supportops.staff.session` (LocalStorage key for staff Bearer token).
- **Customer Session Key**: `supportops.customer.session` (LocalStorage key for customer portal token).
- **Auth Provider**: `AuthProvider` (`frontend/src/providers/auth-provider.tsx`), queries `/auth/me` with `staleTime: 5 * 60_000`.
- **Token Stores**: `staffTokenStore` & `customerTokenStore` (`frontend/src/lib/api/auth.ts`).

## 3. Realtime Infrastructure
- **Transport**: Server-Sent Events (SSE) via `useTicketEvents` (`frontend/src/hooks/use-ticket-events.ts`).
- **Endpoints**:
  - Customer: `GET /customer/tickets/{ticket_id}/events`
  - Staff: `GET /staff/tickets/{ticket_id}/events`
- **Redis Pub/Sub Channel**: `supportops:realtime:ticket:{ticket_id}`.
- **Presence Keys**: `supportops:presence:ticket:{ticket_id}:customer`, `supportops:presence:ticket:{ticket_id}:support` (TTL 45s).
- **Typing Keys**: `supportops:typing:ticket:{ticket_id}:{actor_role}` (TTL 8s).

## 4. Role Definitions & Permissions
- **Administrator** (`administrator`): Full access to overview, workforce capacity, employees, queues, SLA, approvals, analytics, system settings.
- **Supervisor** (`supervisor`): Access to team inbox, live conversations, approvals, employees, queues & specialties, SLA, analytics, knowledge.
- **Support Agent** (`support_agent`): Access to my inbox, live conversations, waiting for customer, due soon, resolved tickets, ticket workspace, knowledge base. Restricted from analytics, workforce capacity, agent list configuration.
- **Customer** (`customer`): Access to support intake (`/support`), claim token exchange, customer live chat ticket view (`/support/tickets/[ticketId]`). Restricted from all staff dashboards.
