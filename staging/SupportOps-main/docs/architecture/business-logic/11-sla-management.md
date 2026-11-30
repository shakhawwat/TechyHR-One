# 11 — SLA Management

## Scope
Tracks ticket due times and first-response timing, ranks queued work by SLA risk, surfaces SLA analytics, and persists SLA warning/breach notifications. There is **no dedicated `sla` table** in the current ORM; SLA state is distributed across ticket/queue/notification records.

**Actors:** supervisor/administrator for operational monitoring; agents consume due-soon priority.

## Frontend ↔ Backend map

| Layer | Implementation |
|---|---|
| Frontend | `/dashboard/sla`, due-soon inbox views, supervisor dashboard |
| APIs | `/analytics/sla`, ticket/queue analytics and notification paths |
| Backend | analytics/SLA scan logic over ticket and queue state |
| Primary fields | `tickets.sla_due_at`, `tickets.first_response_at`, `ticket_queue_entries.sla_risk_rank` |
| Persistence of alerts | `notifications` + recipient records |

```mermaid
flowchart LR
    UI[SLA Dashboard / Due Soon]
    API[Analytics + Notification APIs]
    SVC[SLA/Analytics Logic]
    T[(tickets)]
    QE[(ticket_queue_entries)]
    LE[(ticket_lifecycle_events)]
    N[(notifications)]
    NR[(notification_recipients)]

    UI --> API --> SVC
    SVC --> T
    SVC --> QE
    SVC --> LE
    SVC --> N --> NR
```

## Database inventory

| Table | SLA responsibility |
|---|---|
| `tickets` | Due date, assignment time, first response and terminal timestamps |
| `ticket_queue_entries` | Persisted `sla_risk_rank` for queue scheduling |
| `ticket_lifecycle_events` | Timeline used to reason about state changes |
| `notifications` | `sla_warning` and `sla_breached` event records |
| `notification_recipients` | Which users receive/read/acknowledge SLA alerts |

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
    NOTIFICATION_RECIPIENTS {
        uuid id PK
        uuid notification_id FK
        uuid user_id FK
        string recipient_type
        string delivery_status
        datetime read_at
        datetime acknowledged_at
        datetime dismissed_at
        datetime created_at
        datetime updated_at
    }

    TICKETS ||--o{ TICKET_QUEUE_ENTRIES : schedules
    TICKETS ||--o{ TICKET_LIFECYCLE_EVENTS : timeline
    TICKETS ||--o{ NOTIFICATIONS : alerts
    NOTIFICATIONS ||--o{ NOTIFICATION_RECIPIENTS : delivers
```

## Runtime sequence

```mermaid
sequenceDiagram
    participant UI as Supervisor SLA UI
    participant API as Analytics API
    participant Logic as SLA/Analytics Logic
    participant DB as PostgreSQL

    UI->>API: GET /analytics/sla
    API->>Logic: tenant-scoped SLA calculation
    Logic->>DB: tickets + queue entries + lifecycle state
    DB-->>Logic: due/response/status data
    Logic-->>API: warnings/breaches/at-risk metrics
    API-->>UI: SLA operational view
```

## Important architecture fact
SLA is currently a **business capability over existing tables**, not a standalone aggregate/table. Documentation and future schema changes should preserve that distinction unless a dedicated SLA policy model is intentionally added.
