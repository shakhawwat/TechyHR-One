# System Overview

Purpose: explain the implemented system shape.

Audience: all engineers.

Related documents: [request lifecycle](request-lifecycle.md), [data model](data-model.md), [../services/backend-service.md](../services/backend-service.md).

```mermaid
flowchart TD
  Browser[Customer or staff browser] --> Next[Next.js App Router frontend]
  Next --> API[FastAPI backend]
  API --> Auth[JWT/Firebase identity and RBAC dependencies]
  API --> Platform[Platform control plane]
  API --> Services[Domain services]
  Services --> Repos[Repositories]
  Repos --> DB[(PostgreSQL pgvector)]
  API --> Redis[(Redis realtime state)]
  API --> Files[Local attachment storage]
  Services --> Agent[Agent workflow and AI suggestions]
  Agent --> LLM[GroqCloud or Ollama when enabled]
```

The frontend owns route rendering, API calls, role-gated query mounting, shared chat UI, and local browser token storage. The backend owns all authoritative authorization, persistence, workflow mutations, AI suggestion generation, storage authorization, and OpenAPI generation.

Implemented backend route groups include health, authentication, platform,
users, customers, customer portal, orders, support intake, tickets, lifecycle,
conversations, messages, memory, agent runs, approvals, AI operations,
analytics, traces, evaluations, knowledge, simulations, realtime,
assignments, notifications, and storage.

## Control Plane vs Tenant Plane

SupportOps now has two deliberately separate application planes:

- Control plane: `/platform` and `/api/v1/platform/*`. This is for internal
  SupportOps operators and is authorized through explicit PostgreSQL
  `PlatformAccess`.
- Tenant plane: `/dashboard` and normal tenant-scoped APIs. This is for
  customer-company administrators, supervisors, and support agents and is
  authorized through `TenantMembership`.

`platform_admin` is not equivalent to tenant
`TenantMembership.role=administrator`. Tenant administrators manage only their
own company and cannot access `/platform` or platform APIs unless they also
have explicit active `PlatformAccess`.

CP1 platform endpoints are read-only and expose platform-safe tenant metadata
and aggregate counts only. They do not expose raw ticket messages,
conversation content, attachment metadata, customer secrets, tokens, or
credentials.

Current limitation: `docker-compose.yml` starts PostgreSQL and Redis only.
Ollama is optional local/development infrastructure when explicitly selected.
GroqCloud, when selected, is reached by the backend over outbound HTTPS.
