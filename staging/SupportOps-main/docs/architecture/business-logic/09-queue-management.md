# 09 — Queue Management

## Scope
Defines tenant support queues, which agents belong to each queue, the skill/responsibility metadata for those memberships, and the waiting ticket scheduling state.

**Actors:** supervisor/administrator for queue and membership operations; support agents consume queue-scoped work.

## Frontend ↔ Backend map

| Layer | Implementation |
|---|---|
| Frontend | `/dashboard/queues`, workforce/queue views |
| APIs | `/assignments/queues`, queue workload endpoints, agent queue membership mutations |
| Backend | assignment router + `AssignmentService` |
| Authorization | supervisor-level mutations; tenant-scoped reads |
| Persistence | queues, agent memberships, queue entries and ticket/agent references |

```mermaid
flowchart LR
    UI[Queues & Specialties UI]
    API[Assignment / Queue APIs]
    SVC[AssignmentService]
    Q[(support_queues)]
    M[(agent_queue_memberships)]
    A[(support_agent_profiles)]
    E[(ticket_queue_entries)]
    T[(tickets)]

    UI --> API --> SVC
    SVC --> Q
    SVC --> M
    SVC --> A
    SVC --> E
    E --> T
```

## Database inventory

| Table | Purpose |
|---|---|
| `support_queues` | Tenant queue configuration/capacity policy |
| `agent_queue_memberships` | Agent skill/responsibility membership in queues |
| `support_agent_profiles` | Availability/capacity of queue members |
| `ticket_queue_entries` | Waiting/assigned/cancelled queue scheduling rows |
| `tickets` | Required role/priority/SLA inputs for queue scheduling |

## Column-level ER diagram

```mermaid
erDiagram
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
    TICKETS {
        uuid id PK
        uuid customer_id FK
        uuid tenant_id FK
        uuid assigned_to_id FK
        uuid order_id FK
        string ticket_number
        string subject
        text description
        text summary
        text customer_facing_summary
        text internal_ai_summary
        string subcategory
        string required_support_role
        string assignment_method
        datetime sla_due_at
        datetime assigned_at
        datetime first_response_at
        string feedback_state
        string created_by_source
        enum status
        enum priority
        enum category
        datetime resolved_at
        datetime closed_at
        datetime reopened_at
        string resolution_code
        text resolution_summary
        string closure_reason
        datetime last_status_changed_at
        datetime handoff_started_at
        datetime created_at
        datetime updated_at
    }

    SUPPORT_QUEUES ||--o{ AGENT_QUEUE_MEMBERSHIPS : members
    SUPPORT_AGENT_PROFILES ||--o{ AGENT_QUEUE_MEMBERSHIPS : participates
    SUPPORT_QUEUES ||--o{ TICKET_QUEUE_ENTRIES : schedules
    TICKETS ||--o{ TICKET_QUEUE_ENTRIES : enters
```

## Runtime sequence

```mermaid
sequenceDiagram
    participant Sup as Supervisor
    participant UI as Queue UI
    participant API as Assignment API
    participant Service as AssignmentService
    participant DB as PostgreSQL

    Sup->>UI: open queue/workload
    UI->>API: GET queue/workload data
    API->>Service: tenant-scoped request
    Service->>DB: support_queues + memberships + profiles + queue entries
    DB-->>Service: queue state
    Service-->>UI: operational queue view
```

## Constraints represented in schema
Queue names are tenant-unique and constrained to lowercase; optional per-agent active assignment capacity must be positive. Membership skill and responsibility values are constrained by the database model.
