# TechyHR One — Complete System Architecture
**Status:** Proposed technical blueprint · **Version:** 1.0 · **Scope:** HCM + external CX + platform operations

## 1. Architectural objectives and bounded contexts
TechyHR One is a single product comprising a full human capital management (HCM) suite, an external-customer service/contact-center (CX) suite, and a governed AI platform. Every subscribing enterprise owns a logically or physically isolated data plane. The platform operator runs an independent control plane for tenant provisioning, licensing and deployment fleet management.

**Hard invariants:** tenant isolation; audited high-impact actions; deterministic financial calculations; no autonomous adverse employment decisions; idempotent workflows; stable domain contracts; strict HR-versus-CX data sharing; safe operation when AI is offline.

### Logical component diagram
```mermaid
flowchart TB
    U[Employees / HR / Managers / Support Agents / External Customers]
    E[React Enterprise Portal / Flutter App / Customer Portal / Chat Widget]
    EDGE[CDN WAF TLS API Gateway]
    ID[Identity / Tenant Resolver / Authorization]
    HC[HCM Domain Modules]
    CX[CX Domain Modules]
    WF[Workflow & Approvals - Temporal]
    AI[AI Gateway / Agents / RAG / Tools]
    RT[WebSocket Messaging]
    MED[WebRTC / LiveKit / SIP Carrier]
    EV[Outbox / NATS JetStream]
    DB[(PostgreSQL - tenant-isolated)]
    CACHE[(Redis)]
    OBJ[(Encrypted Object Storage)]
    VEC[(pgvector)]
    ANA[(Analytics Read Models / Warehouse)]
    CTRL[Control Plane - Tenants / Billing / Provisioning]
    OBS[Security Audit / Telemetry / Alerts]
    U --> E --> EDGE --> ID
    ID --> HC & CX & RT & MED & AI
    HC --> WF & DB & EV
    CX --> WF & DB & EV & RT & MED
    AI --> ID
    AI --> HC & CX & WF & VEC
    RT --> DB & CACHE
    MED --> OBJ & CX
    EV --> ANA
    HC & CX --> OBJ
    CTRL -.metadata and provisioning.-> ID
    HC & CX & AI & RT & MED --> OBS
```
The diagram depicts *logical responsibilities*, not a mandate to deploy every box as an independent microservice. The control plane must not receive payroll rows or unredacted customer conversations.

## 2. Deployment units (initial)
1. **web** — enterprise UI, role-aware navigation, reporting screens, AI chat and live support console.
2. **employee-mobile** — Flutter employee self-service, messages and in-app calling.
3. **customer-portal/widget** — external customer case status, knowledge and support channels.
4. **business-api** — FastAPI modular application with separately owned HCM and CX domain boundaries.
5. **realtime-gateway** — authenticated WebSockets, ordered messaging, delivery acknowledgment, presence fanout.
6. **media-service** — LiveKit/SIP controls, session/token issuance and media lifecycle callbacks; media itself stays in purpose-built infrastructure.
7. **ai-workers** — agent sessions, tenant-scoped RAG, prompt/template registry, model gateway and evaluations.
8. **workflow-workers** — Temporal workers, domain-specific activities, timers, escalation and recovery.
9. **event-workers** — reliable outbox to NATS, subscriptions, read models and external integrations.
10. **control-plane** — commercial tenant registry, entitlements, deployment automation; separate database and access controls.

### Module ownership inside business-api
HCM: organization, people/employment, recruiting, onboarding, time, scheduling, absence, compensation, payroll interface, benefits, talent/performance, employee relations.
CX: customer accounts, contacts, cases, conversations, knowledge, agent skill/queue, routing, SLAs, quality, service analytics.
Platform: membership, policy enforcement, workflow definition registry, notifications, integration registry and audit.

## 3. Application user journeys
| Persona | Main workspace | Representative tasks |
|---|---|---|
| Employee | Mobile / self-service web | Clock-in, leave, shifts, payslip, HR request |
| HR administrator | HCM portal | Hire, amend contracts, approve transactions |
| Payroll officer | Restricted HCM | Prepare/validate payroll, reconcile exceptions |
| Recruiter | Talent portal | Requisitions, candidates, interviews |
| Customer | External portal / widget / phone | Create case, call, check status |
| Support agent | CX console | Omnichannel inbox, softphone, case handling |
| Supervisor | CX console | Routing, SLA, staffing, quality review |
| Tenant administrator | Enterprise settings | SSO, roles, policies, tenant services |
| Platform operator | Control plane | Tenant provisioning, billing, service health |

## 4. Synchronous and asynchronous interactions
- **Synchronous API** for authorization, authoritative state reads and strongly consistent edits.
- **Database transactions** for multi-record changes within a domain boundary.
- **Transactional outbox** writes event envelope in the same transaction as business state. Relay publishes to NATS JetStream; consumers use idempotency key + inbox/deduplication.
- **Temporal** controls long-lived processes, approvals, reminders and compensating actions; the business database maintains authoritative transaction and approval records.
- **WebSocket** delivers message events and presence; durable message history is persisted before server acknowledges acceptance. Ordering is scoped per conversation.
- **AI tool invocation** occurs via ordinary business APIs with short-lived delegated actor identity; never ad hoc unrestricted SQL.

### Canonical event envelope
`event_id, schema_version, tenant_id, aggregate_type, aggregate_id, event_type, occurred_at, trace_id, actor_id, producer, payload_minimal`; classify fields and avoid leaking sensitive values. Events are at-least-once, so consumers must be idempotent. Standardize retry, poison-message quarantine and replay.

## 5. Integration between HR and CX
A `SupportAgent` references a tenant worker by immutable worker ID, but CX cannot directly query HCM private tables. Approved domain events expose **employment eligibility**, **approved absence window**, **authorized routing skills** and **schedule capacity** where appropriate. Do not expose absence reason, disciplinary status or salary. Deactivation propagates to the contact center and revokes queue/routing permissions.

### Example cross-domain flow
```mermaid
sequenceDiagram
    actor Employee
    participant H as HCM Absence API
    participant W as Workflow Engine
    participant E as Event Relay
    participant S as CX Scheduling
    participant Q as CX Queue Router
    Employee->>H: Submit leave
    H->>W: Request approval
    W-->>H: Approved by human manager
    H->>H: Commit effective-dated absence and outbox
    H->>E: Publish approved-absence event
    E->>S: Deliver tenant-scoped event
    S->>S: Recompute availability
    S->>Q: Adjust eligibility for affected shifts
```

## 6. Business workflow engine
Workflow definitions are versioned and tenant-scoped. Steps can be validation, automatic action, human approval, timeout, notification, conditional branch or external integration. Keep a clear distinction between workflow state in Temporal and authoritative business state in HCM/CX.

**Required semantics:** approval delegation and expiry; four-eyes review for pay/bank details; policy re-evaluation at execution time; retries with idempotency; cancellation/amendment; SLAs and escalations; compensation/rollback where safe; immutable action audit trail.

## 7. API design
- Public APIs use versioned schemas and pagination, limit/filter controls, opaque identifiers and explicit scopes.
- External customer identities live in CX identity context, not employee HR membership.
- Every request resolves a trusted tenant; never authorize using a caller-provided tenant ID alone.
- Separate regular API, integration API and privileged administration surfaces.
- Webhooks signed and replay-protected; outbound targets and SSRF controlled.
- Define error taxonomy, data-redaction rules, quotas, circuit breakers and idempotency headers.
- Permit migration to GraphQL or richer query interfaces only after authorization model is independently evaluated.

## 8. Analytics design
Operational dashboards use read replicas/materialized aggregates where appropriate. A tenant-scoped analytics pipeline consumes curated domain events, respects deletion/retention and maintains consistent metric definitions. Separate sensitive pay analytics from customer handling metrics. No automated HR employment decisions from contact-center KPIs.

## 9. Failure behavior and degradation
| Failure | Expected behavior |
|---|---|
| LLM or retrieval provider unavailable | Manual HR and human CX workflows continue |
| WebSocket connection lost | Client reconnects with cursor and retrieves persisted messages |
| SIP/carrier outage | Fallback carrier or alternate support channel; clear notice |
| Redis down | Presence degrades; core durable transactions remain intact |
| Event bus unavailable | Outbox queues safely; relay retries; alert backlog |
| Temporal unavailable | New/ongoing durable workflows pause/recover without losing business record |
| Regional data cell outage | Runbook, restoration, approved failover/residency policy |
| Central control plane unavailable | Dedicated data plane continues operations on cached signed entitlements |

## 10. Architecture decision log (initial)
| ID | Decision | Rationale | Validation |
|---|---|---|---|
| ADR-001 | Hybrid shared/dedicated deployment | Enterprise isolation choices | Provision 2 deployment profiles |
| ADR-002 | PostgreSQL system of record | ACID and effective dating | Transaction + load tests |
| ADR-003 | Modular core with separate media/AI/workers | Avoid premature microservice complexity | POC performance |
| ADR-004 | Temporal for long-lived workflow | Durable approvals and retries | Replay/recovery tests |
| ADR-005 | NATS JetStream + outbox | Reliable event delivery | Duplicate/outage tests |
| ADR-006 | LiveKit + SIP integration | WebRTC and carrier interoperability | End-to-end call quality POC |
| ADR-007 | Independent agent authorization gateway | Prevent AI privilege escalation | Adversarial evaluation |

## 11. Open decisions and exit criteria
Choose first payroll jurisdiction/provider; first cloud region and carrier markets; tenant encryption/key policy; identity provider; reporting warehouse strategy; RPO/RTO budgets; regulatory counsel; and enterprise support SLAs.

**Release acceptance:** complete worker-to-support-agent journey, verified tenant isolation across *all* surfaces, human-reviewed sensitive actions, voice-to-human escalation and tested backup/restore, not merely successful CRUD screens.
