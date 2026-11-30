# 13 — AI Reasoning & Drafting

## Scope
Runs the support-ticket AI workflow, records each run/step, consumes ticket/conversation/message/knowledge context, produces draft text and risk/approval metadata, and supports editable response drafts.

**Actors:** support agent/supervisor consuming suggestions; AI workflow/system generating runs.

## Frontend ↔ Backend map

| Layer | Implementation |
|---|---|
| Frontend | Ticket workspace AI suggestion/draft panels |
| Read path | `GET /tickets/{ticket_id}/workspace`, agent-run/trace endpoints |
| Processing path | optional `/ai/tickets/{ticket_id}/process` and related AI routes |
| Backend | `agent_workflow.py`, `agent_run.py`, drafting/LLM services |
| Provider | deterministic fallback or optional Ollama provider |
| Governance | `requires_approval`/risk state can create `approval_requests` |

```mermaid
flowchart LR
    UI[Ticket AI Panel / Draft Composer]
    API[Workspace + AI APIs]
    WF[Agent Workflow / Drafting Service]
    T[(tickets)]
    C[(conversations)]
    M[(messages)]
    K[(knowledge_chunks)]
    R[(agent_runs)]
    S[(agent_steps)]
    D[(ticket_response_drafts)]
    A[(approval_requests)]
    SS[(ticket_summary_snapshots)]

    UI --> API --> WF
    WF --> T
    WF --> C
    WF --> M
    WF --> K
    WF --> R --> S
    WF --> D
    R --> A
    WF --> SS
```

## Database inventory

| Table | AI responsibility |
|---|---|
| `tickets` | Case state and stored summaries/risk-relevant fields |
| `conversations` | Conversation context |
| `messages` | Triggering/user/AI messages |
| `knowledge_chunks` | Retrieved grounded knowledge |
| `agent_runs` | Workflow-level intent/risk/confidence/draft/state |
| `agent_steps` | Per-step inputs/outputs/model/prompt/latency/errors |
| `ticket_response_drafts` | Human-editable AI-derived response draft |
| `approval_requests` | Human decision gate linked to run/draft |
| `ticket_summary_snapshots` | Generated ticket summaries with model/provider/validation metadata |

## Column-level ER diagram

```mermaid
erDiagram
    AGENT_RUNS {
        uuid id PK
        uuid ticket_id FK
        uuid conversation_id FK
        uuid triggering_message_id FK
        enum status
        string workflow_name
        string workflow_version
        string intent
        enum risk_level
        numeric confidence
        text draft_response
        boolean requires_approval
        jsonb state_json
        datetime started_at
        datetime completed_at
        datetime failed_at
        text error_message
        datetime created_at
        datetime updated_at
    }
    AGENT_STEPS {
        uuid id PK
        uuid agent_run_id FK
        string step_name
        int sequence_number
        enum status
        jsonb input_json
        jsonb output_json
        datetime started_at
        datetime completed_at
        int latency_ms
        string model_name
        string prompt_version
        text error_message
        datetime created_at
        datetime updated_at
    }
    TICKET_RESPONSE_DRAFTS {
        uuid id PK
        uuid ticket_id FK
        uuid author_user_id FK
        uuid source_agent_run_id FK
        uuid approval_request_id FK
        uuid sent_message_id FK
        text original_ai_text
        text current_text
        enum status
        datetime sent_at
        int version
        datetime created_at
        datetime updated_at
    }
    APPROVAL_REQUESTS {
        uuid id PK
        uuid agent_run_id FK
        uuid requested_by_id FK
        uuid reviewed_by_id FK
        enum status
        text reason
        text draft_content
        text reviewer_notes
        jsonb approval_metadata
        datetime reviewed_at
        datetime expires_at
        datetime created_at
        datetime updated_at
    }
    TICKET_SUMMARY_SNAPSHOTS {
        uuid id PK
        uuid ticket_id FK
        string summary_type
        int summary_version
        text summary_text
        string source_version
        string provider
        string model_name
        string prompt_version
        boolean used_fallback
        string validation_result
        jsonb validation_violations
        boolean is_current
        text stale_reason
        jsonb context_json
        datetime generated_at
        datetime invalidated_at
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
    CONVERSATIONS {
        uuid id PK
        uuid ticket_id FK
        enum status
        enum channel
        datetime last_message_at
        datetime created_at
        datetime updated_at
    }
    MESSAGES {
        uuid id PK
        uuid conversation_id FK
        uuid sender_id FK
        enum sender_type
        enum visibility
        text content
        text redacted_content
        boolean model_generated
        datetime delivered_at
        datetime read_at
        jsonb message_metadata
        datetime created_at
        datetime updated_at
    }
    KNOWLEDGE_CHUNKS {
        uuid id PK
        uuid document_id FK
        int chunk_index
        string heading
        text content
        int token_count
        int character_count
        string content_hash
        vector embedding
        string embedding_model
        datetime embedded_at
        jsonb chunk_metadata
        datetime created_at
        datetime updated_at
    }

    TICKETS ||--o{ CONVERSATIONS : has
    CONVERSATIONS ||--o{ MESSAGES : contains
    TICKETS ||--o{ AGENT_RUNS : runs
    AGENT_RUNS ||--o{ AGENT_STEPS : steps
    AGENT_RUNS ||--o{ APPROVAL_REQUESTS : requests
    AGENT_RUNS ||--o{ TICKET_RESPONSE_DRAFTS : sources
    TICKETS ||--o{ TICKET_SUMMARY_SNAPSHOTS : summaries
```

## Runtime sequence

```mermaid
sequenceDiagram
    participant UI as Ticket Workspace
    participant API as FastAPI AI/Workspace
    participant WF as Agent Workflow
    participant DB as PostgreSQL/pgvector
    participant LLM as Ollama or Fallback

    UI->>API: request/process AI context
    API->>WF: authorized ticket context
    WF->>DB: ticket + conversation + messages + knowledge
    WF->>DB: create/update agent_runs + agent_steps
    WF->>LLM: draft request when enabled
    LLM-->>WF: candidate output
    WF->>WF: validation / policy-safety checks
    WF->>DB: store draft/risk/approval/snapshot state
    API-->>UI: ranked suggestion/draft context
```

## Invariant
The LLM is not the authorization or persistence authority. Model output is converted into server-side workflow state and remains subject to validation, approval, ticket lifecycle, and role/tenant constraints.
