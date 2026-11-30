# SupportOps AI Architecture

This directory documents the architecture of **SupportOps AI**, a multi-tenant, AI-assisted customer-support operations platform.

The goal of this README is to provide a single visual entry point for engineers, reviewers, and product stakeholders. It intentionally separates the system into smaller diagrams instead of one large component graph.

> **Architecture principle:** SupportOps is not designed as `customer -> LLM -> response`. The system is designed around a controlled operational loop: **conversation -> context -> decision -> approval -> action -> outcome -> evaluation**.

## Architecture documents

| Document | Purpose |
| --- | --- |
| [system-overview.md](system-overview.md) | Implemented system shape and runtime boundaries |
| [authentication-and-rbac.md](authentication-and-rbac.md) | Identity, roles, and authorization boundaries |
| [request-lifecycle.md](request-lifecycle.md) | Backend and frontend request flow |
| [data-model.md](data-model.md) | Persisted entity groups and relationships |
| [internal-workflows.md](internal-workflows.md) | End-to-end product workflows mapped to implementation |
| [realtime-and-conversation-flow.md](realtime-and-conversation-flow.md) | SSE, presence, typing, receipts, and conversation flow |

---

# 1. System at a glance

The easiest way to understand SupportOps is as six architectural layers:

1. **Users and channels**
2. **Role-specific frontend experiences**
3. **Identity, tenant context, and authorization**
4. **Backend operational and intelligence services**
5. **Persistence and realtime infrastructure**
6. **External business systems**

```mermaid
flowchart TB
    subgraph USERS[1. Users]
        C[Customer]
        AG[Support Agent]
        SU[Supervisor]
        AD[Administrator]
    end

    subgraph FE[2. Next.js Frontend]
        CP[Customer Portal<br/>Request support / chat / status]
        AW[Agent Workspace<br/>Inbox / conversation / drafts / notes]
        SC[Supervisor Command Center<br/>Approvals / SLA / queue health]
        AC[Admin Control Center<br/>People / knowledge / evaluations]
    end

    C --> CP
    AG --> AW
    SU --> SC
    AD --> AC

    subgraph ACCESS[3. Identity and Access]
        ID[Identity Verification]
        USER[SupportOps User]
        TENANT[Tenant Membership]
        ROLE[Tenant-local Role + Permissions]
    end

    CP --> ID
    AW --> ID
    SC --> ID
    AC --> ID
    ID --> USER --> TENANT --> ROLE

    subgraph API[4. FastAPI Backend]
        OPS[Operations Core<br/>Tickets / Conversations / Routing / SLA]
        DEC[Decision Intelligence<br/>Knowledge / AI / policy-aware reasoning]
        GOV[Governance<br/>Approvals / authorization / audit]
        IQ[Intelligence<br/>Analytics / evaluations / traces]
    end

    ROLE --> OPS
    ROLE --> DEC
    ROLE --> GOV
    ROLE --> IQ

    OPS --> DEC
    DEC --> GOV
    OPS --> IQ
    GOV --> IQ

    subgraph DATA[5. Data and Infrastructure]
        PG[(PostgreSQL)]
        VEC[(pgvector)]
        REDIS[(Redis)]
        FILES[(Attachment Storage)]
    end

    OPS --> PG
    DEC --> PG
    GOV --> PG
    IQ --> PG
    DEC --> VEC
    OPS --> REDIS
    OPS --> FILES

    subgraph EXT[6. External Systems]
        LLM[Optional Ollama LLM]
        FUTURE[Future commerce / CRM / billing integrations]
    end

    DEC --> LLM
    GOV -. target architecture .-> FUTURE
```

### Reading the diagram

- The **frontend does not decide authorization**. It controls presentation and route UX.
- The **backend is authoritative** for user access, tenant scope, permissions, persistence, workflow mutations, AI operations, and storage access.
- PostgreSQL stores durable business state; Redis supports realtime state and events; pgvector supports vector-backed knowledge retrieval.
- External commerce, billing, CRM, and ERP action integrations are a **target architecture direction**, not a claim that all such integrations are implemented today.

---

# 2. Product responsibility by role

Each role should be understood as a distinct product experience over the same backend.

```mermaid
flowchart TB
    ROOT[SupportOps AI]

    ROOT --> CUSTOMER[Customer Experience]
    ROOT --> AGENT[Agent Workspace]
    ROOT --> SUP[Supervisor Command Center]
    ROOT --> ADMIN[Administrator Platform]

    CUSTOMER --> C1[Start support request]
    CUSTOMER --> C2[Conversation]
    CUSTOMER --> C3[Ticket status]
    CUSTOMER --> C4[Resolution and feedback]

    AGENT --> A1[My inbox]
    AGENT --> A2[Conversation workspace]
    AGENT --> A3[Customer and ticket context]
    AGENT --> A4[AI suggestions and response drafts]
    AGENT --> A5[Internal notes]

    SUP --> S1[Operational overview]
    SUP --> S2[SLA risk]
    SUP --> S3[Unassigned and overloaded work]
    SUP --> S4[Approvals]
    SUP --> S5[Workforce and queue health]

    ADMIN --> D1[People and role administration]
    ADMIN --> D2[Queues and configuration]
    ADMIN --> D3[Knowledge administration]
    ADMIN --> D4[AI quality and evaluations]
    ADMIN --> D5[Security and platform administration]
```

The intended responsibility split is:

- **Customer:** get a problem resolved.
- **Support agent:** resolve assigned customer work efficiently.
- **Supervisor:** operate the support system and resolve bottlenecks.
- **Administrator:** configure and govern the organization.

---

# 3. Identity, Firebase, tenant selection, and authorization

The current branch is migrating identity toward Firebase while preserving SupportOps as the authority for application access.

The key separation is:

```mermaid
flowchart LR
    F[Firebase] -->|Identity| WHO[Who is this user?]
    DB[SupportOps PostgreSQL] -->|Authorization| WHAT[Which tenant and what permissions?]
```

Firebase custom claims are not intended to be the authoritative source of SupportOps tenant-local roles or permissions.

## Authentication and tenant-context flow

```mermaid
flowchart TD
    A[User authenticates] --> B[Bearer identity token]
    B --> C[FastAPI authentication dependency]

    C --> D{Token type / migration path}
    D -->|Firebase ID token| E[Verify with Firebase Admin]
    D -->|Legacy SupportOps JWT| F[Verify legacy JWT]

    E --> G[Resolve or safely link SupportOps User]
    F --> G

    G --> H[Load active TenantMembership records]
    H --> I{Active memberships}

    I -->|0| J[No-workspace authorization state]
    I -->|1| K[Auto-select tenant]
    I -->|2 or more| L[Require explicit tenant selection]

    K --> M[Resolve tenant context]
    L --> M

    M --> N[Revalidate membership server-side]
    N --> O[Load tenant-local role]
    O --> P[Apply permissions / authorization dependency]
    P --> Q[Tenant-scoped API operation]
```

### Important boundaries

```mermaid
flowchart LR
    FRONTEND[Frontend route guard] -->|UX only| UI[Show / hide / redirect]
    BACKEND[Backend authorization] -->|Security boundary| API[Allow / deny operation]
```

A client-selected `X-Tenant-ID` identifies the requested tenant context; it does **not** grant tenant access by itself. Membership and tenant state are revalidated by the backend.

---

# 4. Backend request architecture

Most backend operations follow a service-oriented request path.

```mermaid
sequenceDiagram
    participant Client
    participant Route as FastAPI Route
    participant Auth as Auth / Tenant Dependency
    participant Schema as Pydantic Schema
    participant Service as Domain Service
    participant Repo as Repository
    participant DB as PostgreSQL

    Client->>Route: HTTP request + bearer token
    Route->>Auth: Resolve user / tenant / role
    Auth->>DB: Validate authoritative access state
    Route->>Schema: Validate request payload
    Route->>Service: Execute domain operation
    Service->>Repo: Query or mutate persistence
    Repo->>DB: Async SQLAlchemy operation
    DB-->>Repo: Rows / persisted state
    Repo-->>Service: Domain data
    Service-->>Route: Result
    Route-->>Client: Response schema
```

### Ownership of responsibilities

```mermaid
flowchart LR
    ROUTE[API Route] -->|transport| SERVICE[Domain Service]
    SERVICE -->|business rules| REPO[Repository]
    REPO -->|persistence| DB[(PostgreSQL)]

    AUTH[Authorization Dependency] --> ROUTE
    AUTH -. also constrains .-> SERVICE
```

Routes should remain thin. Business decisions, lifecycle checks, and workflow rules belong in domain services rather than the frontend.

---

# 5. Customer-support request lifecycle

This diagram shows the product-level journey rather than individual HTTP calls.

```mermaid
flowchart TD
    A[Customer support request] --> B[Validate / normalize intake]
    B --> C[Resolve customer identity]
    C --> D[Resolve relevant order or account context]
    D --> E[Create or locate ticket]
    E --> F[Create conversation and message state]

    F --> G[Run support reasoning workflow]
    G --> H[Retrieve relevant knowledge / context]
    H --> I[Determine intent, risk, and next-step recommendation]
    I --> J[Generate AI suggestion or response draft]

    J --> K{Human approval required?}
    K -->|No| L[Continue allowed workflow]
    K -->|Yes| M[Create ApprovalRequest]
    M --> N{Supervisor decision}
    N -->|Approved| L
    N -->|Rejected| O[Return for revision / escalation]
    O --> J

    L --> P[Persist message / lifecycle / assignment changes]
    P --> Q[Notify customer or staff]
    Q --> R{Resolved?}
    R -->|No| F
    R -->|Yes| S[Resolution / closure]
    S --> T[Feedback, analytics, traces, evaluation]
```

This is the core conceptual loop:

```text
Conversation -> Context -> Decision -> Approval -> Action -> Outcome -> Evaluation
```

---

# 6. AI and governance architecture

SupportOps treats the model as an assistance and reasoning layer, not as the final authority for privileged business operations.

```mermaid
flowchart TD
    INPUT[Ticket + Conversation Context]

    INPUT --> KNOW[Knowledge Retrieval]
    INPUT --> STATE[Customer / Order / Ticket State]
    KNOW --> AI[AI Orchestration]
    STATE --> AI

    AI --> SUG[Suggestion / Draft / Proposed Next Step]
    SUG --> VALIDATE[Server-side Validation]

    VALIDATE --> DECISION{Permitted directly?}
    DECISION -->|Yes| SAFE[Allowed workflow path]
    DECISION -->|Needs human decision| APPROVAL[Approval Request]

    APPROVAL --> REVIEW[Supervisor Review]
    REVIEW -->|Approve| SAFE
    REVIEW -->|Reject| REVISE[Revise / Escalate]

    SAFE --> RECORD[Persist authoritative state]
    RECORD --> TRACE[Audit / Trace / Evaluation data]
```

### Current AI runtime

```mermaid
flowchart LR
    SERVICE[Support Drafting / AI Service] --> FLAG{LLM enabled?}
    FLAG -->|No| FALLBACK[Deterministic fallback]
    FLAG -->|Yes| OLLAMA[Ollama provider]
    OLLAMA --> CHECK[Validation / safety checks]
    FALLBACK --> CHECK
    CHECK --> RESULT[Workspace suggestion / draft]
```

The current repository supports deterministic fallback and optional Ollama-backed drafting. Model quality acceptance is separate from authorization and business-state correctness.

---

# 7. Assignment, queue, and supervisor operations

```mermaid
flowchart TD
    T[Open Ticket] --> Q[Determine Support Queue]
    Q --> W[Inspect queue / workforce state]
    W --> P[Assignment Preview]

    P --> D{Assignment decision}
    D -->|Automatic / existing logic| A[Assigned agent]
    D -->|Supervisor override| M[Manual assign / reassign]
    D -->|Remove assignment| U[Unassign]

    M --> A
    A --> WORK[Agent works ticket]
    U --> Q

    WORK --> SLA[SLA monitoring]
    SLA --> RISK{At risk / breach?}
    RISK -->|No| WORK
    RISK -->|Yes| SUP[Supervisor attention]
    SUP --> M
```

The supervisor experience should be understood as an **operations command center**: queue health, unassigned work, SLA risk, approvals, and workforce capacity are operational signals rather than merely analytics.

---

# 8. Realtime conversation architecture

SupportOps uses server-sent events for realtime ticket conversation updates and Redis for realtime state/event coordination.

```mermaid
sequenceDiagram
    participant User as Customer / Staff
    participant FE as Next.js Frontend
    participant API as FastAPI
    participant Redis
    participant DB as PostgreSQL

    User->>FE: Open conversation
    FE->>API: Open authenticated SSE stream
    API->>Redis: Subscribe / load realtime state
    FE->>API: Presence heartbeat

    User->>FE: Type / send message
    FE->>API: Typing or message request
    API->>DB: Persist committed message / attachment metadata
    API->>Redis: Publish realtime event
    API-->>FE: SSE event
    FE-->>User: Update conversation UI
```

Realtime features include conversation events, presence, typing state, and message receipts. Durable message state remains in PostgreSQL; Redis is not the authoritative system of record for the conversation history.

---

# 9. Data architecture

The durable domain model is organized around tenant-scoped support operations.

```mermaid
erDiagram
    TENANT ||--o{ TENANT_MEMBERSHIP : has
    USER ||--o{ TENANT_MEMBERSHIP : belongs_through

    USER ||--o| CUSTOMER : may_represent
    USER ||--o| SUPPORT_AGENT_PROFILE : may_have

    CUSTOMER ||--o{ ORDER : places
    CUSTOMER ||--o{ TICKET : opens

    TICKET ||--o{ CONVERSATION : has
    CONVERSATION ||--o{ MESSAGE : contains
    MESSAGE ||--o{ MESSAGE_ATTACHMENT : has

    TICKET ||--o{ TICKET_INTERNAL_NOTE : has
    TICKET ||--o{ TICKET_RESPONSE_DRAFT : has
    TICKET ||--o{ TICKET_LIFECYCLE_EVENT : records

    SUPPORT_QUEUE ||--o{ TICKET_ASSIGNMENT : receives
    SUPPORT_AGENT_PROFILE ||--o{ TICKET_ASSIGNMENT : works
    TICKET ||--o{ TICKET_ASSIGNMENT : assignment_history

    TICKET ||--o{ AGENT_RUN : triggers
    AGENT_RUN ||--o{ AGENT_STEP : records
    AGENT_RUN ||--o{ APPROVAL_REQUEST : may_require

    EVALUATION_DATASET ||--o{ EVALUATION_CASE : contains
    EVALUATION_DATASET ||--o{ EVALUATION_EXECUTION : executes
    EVALUATION_EXECUTION ||--o{ EVALUATION_CASE_RESULT : produces
```

The exact columns, indexes, foreign keys, and migration history remain authoritative in `backend/app/models` and `backend/alembic/versions`.

---

# 10. Knowledge and evaluation architecture

```mermaid
flowchart LR
    DOC[Knowledge Document] --> CHUNK[Knowledge Chunks]
    CHUNK --> EMBED[Vector Representation]
    EMBED --> VEC[(pgvector)]

    QUERY[Ticket / support context] --> RETRIEVE[Knowledge Retrieval]
    VEC --> RETRIEVE
    RETRIEVE --> AI[AI / Drafting Workflow]

    AI --> RUN[Agent Run / Steps]
    RUN --> EVAL[Evaluation]

    DATASET[Evaluation Dataset] --> EXEC[Evaluation Execution]
    EXEC --> CASES[Case Results]
    RUN --> CASES
    CASES --> QUALITY[AI Quality Analysis]
```

Evaluation infrastructure is part of the product architecture, not only test tooling. It provides a path for measuring AI behavior against known cases and historical runs.

---

# 11. Current integration boundary vs target action architecture

The current repository has support operations, AI suggestions, approval workflows, storage, analytics, and internal workflow infrastructure. A broader external **Action Engine** is a natural target architecture for safely executing operations in commerce, billing, CRM, and ERP systems.

The following diagram is therefore **target architecture**, not a statement that every connector is currently implemented.

```mermaid
flowchart TD
    REC[AI or Human Recommended Action] --> PROP[Structured Action Proposal]

    PROP --> TYPE[Action Type]
    PROP --> PARAM[Validated Parameters]
    PROP --> RISK[Risk / Policy State]
    PROP --> TARGET[Target External Resource]

    TYPE --> GATE{Execution gate}
    PARAM --> GATE
    RISK --> GATE
    TARGET --> GATE

    GATE -->|Low risk / allowed| AUTO[Automatic execution]
    GATE -->|Human confirmation| AGENT[Agent confirmation]
    GATE -->|Privileged action| SUP[Supervisor approval]

    AUTO --> EXEC[Action Executor]
    AGENT --> EXEC
    SUP --> EXEC

    EXEC --> SHOP[Commerce platform]
    EXEC --> BILL[Billing platform]
    EXEC --> CRM[CRM]
    EXEC --> ERP[ERP]

    SHOP --> RESULT[Execution result]
    BILL --> RESULT
    CRM --> RESULT
    ERP --> RESULT

    RESULT --> AUDIT[Immutable action / decision history]
    AUDIT --> TICKET[Update SupportOps state]
    AUDIT --> ANALYTICS[Analytics / Evaluation]
```

This preserves a critical principle:

> **The LLM may propose; authoritative rules and permissions decide; an action executor performs; an audit trail records.**

---

# 12. Deployment and runtime topology

The currently documented local-development topology is intentionally simple.

```mermaid
flowchart TB
    BROWSER[Browser]
    NEXT[Next.js Frontend]
    API[FastAPI Backend]
    PG[(PostgreSQL + pgvector)]
    REDIS[(Redis)]
    FILES[(Local Attachment Storage)]
    OLLAMA[Optional Ollama]
    FIREBASE[Firebase Auth / Admin Verification]

    BROWSER --> NEXT
    NEXT -->|HTTP + bearer token| API
    NEXT -->|SSE| API

    API --> PG
    API --> REDIS
    API --> FILES
    API --> OLLAMA
    API --> FIREBASE
```

`docker-compose.yml` currently provides PostgreSQL and Redis for local development; frontend, backend, and Ollama are operated separately according to the repository handover documentation.

---

# 13. Architecture invariants

These rules should remain true as SupportOps evolves:

1. **Frontend authorization is not a security boundary.** Backend authorization is authoritative.
2. **Tenant selection is not tenant authorization.** Every tenant-scoped request must be validated against active membership.
3. **Identity and authorization are separate.** Firebase may establish identity; SupportOps owns application tenant, role, and permission state.
4. **PostgreSQL is the authoritative durable business store.** Redis supports realtime behavior rather than replacing durable state.
5. **AI output is not automatically authoritative business state.** Suggestions and drafts remain subject to server-side validation, permissions, lifecycle rules, and approval requirements.
6. **Customer-visible and internal staff data must remain separated.** Internal notes, traces, privileged approvals, and administrative data must never leak into customer-facing contracts.
7. **Cross-tenant direct identifiers must not bypass ownership checks.** UUID knowledge is never sufficient authorization.
8. **Business rules belong in backend domain logic.** Frontend calculations should remain presentation-oriented unless explicitly part of a validated server contract.
9. **External actions should be structured and auditable.** Future integrations should execute typed actions rather than free-form LLM instructions.
10. **Every privileged decision should be explainable after the fact.** Approval state, actor, source context, and execution outcome should be traceable.

---

# 14. Conceptual end-state

The long-term architecture can be summarized as a controlled customer-operations loop:

```mermaid
flowchart LR
    ENGAGE[Engage<br/>Chat / Email / Portal] --> UNDERSTAND[Understand<br/>Intent + Context]
    UNDERSTAND --> DECIDE[Decide<br/>Knowledge + Rules + AI]
    DECIDE --> GOVERN[Govern<br/>Risk + Permissions + Approval]
    GOVERN --> ACT[Act<br/>Workflow / External System]
    ACT --> OUTCOME[Outcome<br/>Customer + Ticket State]
    OUTCOME --> LEARN[Learn<br/>Analytics + Evaluation]
    LEARN -. improve .-> DECIDE
```

Or, in one line:

```text
Engage -> Understand -> Decide -> Govern -> Act -> Measure -> Improve
```

That model keeps SupportOps focused on **safe operational resolution**, rather than reducing the platform to a chatbot interface.

---

## Source of truth

This README is an architecture overview. For exact implementation details, use the codebase and the focused documents in this directory as the source of truth. In particular:

- authentication behavior: [authentication-and-rbac.md](authentication-and-rbac.md) and backend auth code
- request execution: [request-lifecycle.md](request-lifecycle.md)
- persisted entities: [data-model.md](data-model.md) and SQLAlchemy models
- workflow-to-endpoint mapping: [internal-workflows.md](internal-workflows.md)
- realtime behavior: [realtime-and-conversation-flow.md](realtime-and-conversation-flow.md)
- current repository readiness and migration state: `PROJECT_STATUS.md`

Where this README labels a diagram or edge as **target architecture**, it is intentionally documenting a direction rather than claiming the capability is already implemented.
