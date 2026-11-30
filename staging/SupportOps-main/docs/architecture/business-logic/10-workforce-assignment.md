# 10 — Workforce & Assignment

## Scope
Matches tickets to eligible queues/agents, exposes workload/capacity, supports assignment preview, manual assignment, reassignment and unassignment, and records assignment history.

**Actors:** supervisor for assignment mutations; support agents as assignment recipients.

## Frontend ↔ Backend map

| Layer | Implementation |
|---|---|
| Frontend | `/dashboard/workforce`, employee capacity views, ticket assignment controls |
| APIs | `/assignments/agents`, agent workload, `/assignments/queues`, queue workload, ticket `preview`, `manual-assign`, `reassign`, `unassign` |
| Router | `backend/app/api/v1/assignments.py` |
| Service | `backend/app/services/assignment.py` (`AssignmentService`) |
| Persistence | profiles, memberships, queues, assignments, assignment events, queue entries |

```mermaid
flowchart LR
    UI[Workforce / Ticket Assignment UI]
    API[Assignment APIs]
    SVC[AssignmentService]
    U[(users)]
    AP[(support_agent_profiles)]
    Q[(support_queues)]
    M[(agent_queue_memberships)]
    A[(ticket_assignments)]
    E[(ticket_assignment_events)]
    QE[(ticket_queue_entries)]

    UI --> API --> SVC
    SVC --> AP
    SVC --> Q
    SVC --> M
    SVC --> A
    SVC --> E
    SVC --> QE
    AP --> U
```

## Database inventory

| Table | Purpose |
|---|---|
| `users` | Identity behind agent profile and assignment actor |
| `support_agent_profiles` | Availability, assignability, capacity, shift state |
| `support_queues` | Queue settings/capacity |
| `agent_queue_memberships` | Skills/responsibility eligibility |
| `ticket_assignments` | Assignment record and active status |
| `ticket_assignment_events` | Assignment/reassignment/unassignment audit |
| `ticket_queue_entries` | Waiting/scheduling state before assignment |

## Column-level ER diagram

```mermaid
erDiagram
    USERS {
        uuid id PK
        string email
        string firebase_uid
        string hashed_password
        string full_name
        enum role
        boolean is_active
        datetime created_at
        datetime updated_at
    }
    SUPPORT_AGENT_PROFILES {
        uuid id PK
        uuid user_id FK
        uuid tenant_id FK
        string availability_status
        boolean is_assignable
        int max_active_assignments
        datetime current_shift_started_at
        datetime created_at
        datetime updated_at
    }
    SUPPORT_QUEUES {
        uuid id PK
        uuid tenant_id FK
        string name
        string display_name
        text description
        boolean is_active
        boolean requires_supervisor
        int max_active_assignments_per_agent
        datetime created_at
        datetime updated_at
    }
    AGENT_QUEUE_MEMBERSHIPS {
        uuid id PK
        uuid agent_profile_id FK
        uuid queue_id FK
        string skill_level
        string responsibility_type
        boolean is_active
        datetime created_at
        datetime updated_at
    }
    TICKET_ASSIGNMENTS {
        uuid id PK
        uuid ticket_id FK
        uuid queue_id FK
        uuid agent_profile_id FK
        uuid assigned_by_user_id FK
        string assignment_source
        text assignment_reason
        string status
        datetime assigned_at
        datetime unassigned_at
        datetime created_at
        datetime updated_at
    }
    TICKET_ASSIGNMENT_EVENTS {
        uuid id PK
        uuid ticket_id FK
        uuid assignment_id FK
        string event_type
        uuid from_queue_id FK
        uuid to_queue_id FK
        uuid from_agent_profile_id FK
        uuid to_agent_profile_id FK
        uuid actor_user_id FK
        text reason
        jsonb metadata_json
        datetime created_at
    }
    TICKET_QUEUE_ENTRIES {
        uuid id PK
        uuid ticket_id FK
        uuid queue_id FK
        string status
        string required_support_role
        int priority_rank
        int sla_risk_rank
        text scheduling_reason
        string assignment_method
        jsonb metadata_json
        datetime entered_at
        datetime assigned_at
        datetime created_at
        datetime updated_at
    }

    USERS ||--o{ SUPPORT_AGENT_PROFILES : profile
    SUPPORT_AGENT_PROFILES ||--o{ AGENT_QUEUE_MEMBERSHIPS : skills
    SUPPORT_QUEUES ||--o{ AGENT_QUEUE_MEMBERSHIPS : membership
    SUPPORT_AGENT_PROFILES ||--o{ TICKET_ASSIGNMENTS : receives
    SUPPORT_QUEUES ||--o{ TICKET_ASSIGNMENTS : routes
    TICKET_ASSIGNMENTS ||--o{ TICKET_ASSIGNMENT_EVENTS : history
    SUPPORT_QUEUES ||--o{ TICKET_QUEUE_ENTRIES : waits
```

## Runtime sequence

```mermaid
sequenceDiagram
    participant Sup as Supervisor
    participant UI as Next.js
    participant API as /assignments
    participant Svc as AssignmentService
    participant DB as PostgreSQL

    Sup->>UI: preview assignment
    UI->>API: POST /assignments/tickets/{id}/preview
    API->>Svc: ticket + tenant context
    Svc->>DB: queues + profiles + memberships + workload
    DB-->>Svc: eligible/capacity state
    Svc-->>UI: assignment preview
    Sup->>UI: confirm manual assign/reassign
    UI->>API: mutation
    API->>Svc: assignment command
    Svc->>DB: update assignment + queue entry + event history
```

## Schema invariants
Only one `ticket_assignments` row may be active for a ticket via a partial unique index. Availability, queue membership, capacity and assignment-source/status values are explicitly represented in the persistence model.
