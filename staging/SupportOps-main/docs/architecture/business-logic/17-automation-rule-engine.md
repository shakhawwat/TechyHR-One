# 17 — Automation & Rule Engine

## Classification
**Rule-like business automation exists, but there is no generic user-configurable automation-rule ORM model in the audited branch.**

Current automation behavior is embedded in domain services and workflow rules: ticket lifecycle transitions, queue scheduling/automatic assignment, SLA risk processing/notifications, memory generation, approval gating, and cancellation eligibility.

## Current frontend ↔ backend boundary

| Layer | Implemented today |
|---|---|
| Frontend | Operational controls and outputs are exposed through ticket, queue, SLA, approval and workforce views |
| Backend rule locations | assignment/lifecycle/SLA/notification/AI workflow services and `CancellationEligibilityService` |
| Persisted rule outcomes | ticket/queue/assignment/lifecycle/notification/memory tables |
| Missing generic layer | no persisted `automation_rules`, `triggers`, `conditions`, `automation_actions`, or automation-run table was found in the ORM model registry |

```mermaid
flowchart LR
    EVENT[Business Event]
    RULES[Domain Service Rules]
    T[(tickets)]
    QE[(ticket_queue_entries)]
    AE[(ticket_assignment_events)]
    N[(notifications)]
    MG[(memory_generation_events)]
    GENERIC[Generic Configurable Automation Engine]

    EVENT --> RULES
    RULES --> T
    RULES --> QE
    RULES --> AE
    RULES --> N
    RULES --> MG
    RULES -. not implemented as generic model .-> GENERIC
```

## Current supporting database tables

| Table | Rule outcome represented |
|---|---|
| `tickets` | Current state, priority, SLA and routing hints |
| `ticket_queue_entries` | Automatic queue scheduling/risk ranking |
| `ticket_assignment_events` | Automatic assignment failures/overrides/history |
| `notifications` | Event-derived operational alerts |
| `memory_generation_events` | System memory-generation/invalidation/redaction event results |

## Column-level ER diagram — current persistence only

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
    MEMORY_GENERATION_EVENTS {
        uuid id PK
        uuid customer_id FK
        uuid conversation_id FK
        uuid ticket_id FK
        string event_type
        string generator
        string generator_version
        int input_message_count
        int summaries_created
        int memories_created
        int memories_invalidated
        int redactions_applied
        jsonb metadata_json
        datetime created_at
    }

    TICKETS ||--o{ TICKET_QUEUE_ENTRIES : scheduling
    TICKETS ||--o{ TICKET_ASSIGNMENT_EVENTS : assignment_events
    TICKETS ||--o{ NOTIFICATIONS : operational_alerts
    TICKETS ||--o{ MEMORY_GENERATION_EVENTS : memory_events
```

## Current rule flow

```mermaid
sequenceDiagram
    participant Event as Ticket/Message/Approval Event
    participant Service as Domain Service
    participant DB as PostgreSQL
    participant Notify as Notification Logic

    Event->>Service: domain event/input
    Service->>DB: load current tenant-owned state
    Service->>Service: evaluate hard-coded/domain rule
    Service->>DB: persist state/queue/assignment/lifecycle outcome
    Service->>Notify: create alert when rule requires attention
    Notify->>DB: persist notifications/recipients
```

## Target gap, not current schema
A configurable automation product would require explicit tenant-owned rule definitions, trigger schemas, condition groups, typed actions, versioning, enable/disable state, execution history, retries/idempotency and audit attribution. None should be shown as an existing database table until corresponding ORM models/migrations exist.
