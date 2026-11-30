# 08 — Ticket Lifecycle

## Scope
Controls legal ticket status transitions and records immutable transition events. Lifecycle state is stored on `tickets`; transition history is stored in `ticket_lifecycle_events`.

**Actors:** support agent/supervisor under assignment and role checks; system/approval/customer-message/agent-workflow sources may trigger supported transitions.

## Frontend ↔ Backend map

| Layer | Implementation |
|---|---|
| Frontend | workspace lifecycle controls |
| APIs | `/tickets/{id}/start-work`, `/resolve`, `/close`, `/transition` and related lifecycle actions |
| Service | `TicketLifecycleService` |
| Authorization | staff role + tenant + assignment/lifecycle checks |
| Notifications | lifecycle outcomes may create notification records |

```mermaid
flowchart LR
    UI[Workspace Lifecycle Controls]
    API[Ticket Lifecycle APIs]
    SVC[TicketLifecycleService]
    T[(tickets)]
    E[(ticket_lifecycle_events)]
    U[(users)]
    N[(notifications)]

    UI --> API --> SVC
    SVC --> T
    SVC --> E
    E --> U
    SVC --> N
```

## Database inventory

| Table | Purpose |
|---|---|
| `tickets` | Current lifecycle state and resolution/closure fields |
| `ticket_lifecycle_events` | Transition history, source, actor, reason, metadata |
| `users` | Human lifecycle actor reference |
| `notifications` | Lifecycle/SLA/assignment notifications generated around state changes |

## Column-level ER diagram

```mermaid
erDiagram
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
    TICKET_LIFECYCLE_EVENTS {
        uuid id PK
        uuid ticket_id FK
        string from_status
        string to_status
        string event_type
        uuid actor_user_id FK
        string source
        text reason
        string resolution_code
        string closure_reason
        jsonb metadata_json
        datetime created_at
    }
    NOTIFICATIONS {
        uuid id PK
        string notification_type
        string category
        string priority
        string title
        text message
        uuid ticket_id FK
        uuid assignment_id FK
        uuid approval_request_id FK
        uuid queue_id FK
        string source_event_type
        string deduplication_key
        jsonb metadata_json
        datetime created_at
        datetime expires_at
    }

    TICKETS ||--o{ TICKET_LIFECYCLE_EVENTS : records
    USERS ||--o{ TICKET_LIFECYCLE_EVENTS : acts
    TICKETS ||--o{ NOTIFICATIONS : emits
```

## Runtime sequence

```mermaid
sequenceDiagram
    participant Agent
    participant UI as Ticket Workspace
    participant API as Lifecycle API
    participant Service as TicketLifecycleService
    participant DB as PostgreSQL

    Agent->>UI: choose transition
    UI->>API: lifecycle mutation
    API->>Service: actor + tenant + ticket + requested state
    Service->>DB: load current ticket state
    Service->>Service: validate transition rule
    Service->>DB: update tickets.status/timestamps
    Service->>DB: insert ticket_lifecycle_events
    API-->>UI: updated ticket state
```

## Database-enforced event vocabulary
`ticket_lifecycle_events.event_type` is constrained to the implemented event vocabulary including `status_changed`, `triaged`, `assigned`, `work_started`, waiting states, `resolved`, `closed`, `reopened`, automatic/manual transitions and rejected transitions. The `source` column is separately constrained.
