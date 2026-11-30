# 15 — Evaluation & AI Quality

## Scope
Defines tenant-owned evaluation datasets/cases, executes evaluations, stores per-case outputs and aggregate metrics, supports human evaluation of actual agent runs, and provides simulation-based testing infrastructure.

**Actors:** administrator-facing evaluation UI; authenticated/supervisor backend paths where currently defined.

## Frontend ↔ Backend map

| Layer | Implementation |
|---|---|
| Frontend | `/dashboard/evaluations/*` |
| APIs | dataset CRUD/activation, case creation, execution, execution results, agent-run history/evaluation |
| Router | `backend/app/api/v1/evaluations.py` |
| Persistence | evaluation dataset/case/execution/result records and final human `agent_run_evaluations` |
| Simulation support | `simulation_runs` stores scenario-run test batches |

```mermaid
flowchart LR
    UI[AI Quality / Evaluation UI]
    API[Evaluation APIs]
    SVC[Evaluation Service]
    DS[(evaluation_datasets)]
    EC[(evaluation_cases)]
    EX[(evaluation_executions)]
    R[(evaluation_case_results)]
    AE[(agent_run_evaluations)]
    AR[(agent_runs)]
    SR[(simulation_runs)]

    UI --> API --> SVC
    SVC --> DS --> EC
    SVC --> EX --> R
    SVC --> AE --> AR
    SVC --> SR
```

## Database inventory

| Table | Purpose |
|---|---|
| `evaluation_datasets` | Versioned tenant evaluation set metadata |
| `evaluation_cases` | Input payload + expected intent/risk/approval/queue/policy assertions |
| `evaluation_executions` | Evaluation run status/counts/config/aggregate metrics |
| `evaluation_case_results` | Actual outputs, safety violations, reason codes, comparison and errors |
| `agent_run_evaluations` | Human review/corrections/quality dimensions for real `agent_runs` |
| `agent_runs` | Production/simulated AI workflow being evaluated |
| `simulation_runs` | Tenant-owned simulation batch configuration/summary |

## Column-level ER diagram

```mermaid
erDiagram
    EVALUATION_DATASETS {
        uuid id PK
        string name
        uuid tenant_id FK
        text description
        string version
        string status
        uuid created_by_user_id FK
        int case_count
        jsonb metadata_json
        datetime created_at
    }
    EVALUATION_CASES {
        uuid id PK
        uuid dataset_id FK
        string case_key
        string title
        text description
        jsonb input_payload_json
        string expected_intent
        string expected_risk_level
        boolean expected_requires_approval
        string expected_queue
        string expected_handoff_type
        jsonb expected_policy_result_json
        jsonb must_not_claim_json
        jsonb must_include_reason_codes_json
        jsonb tags_json
        datetime created_at
    }
    EVALUATION_EXECUTIONS {
        uuid id PK
        uuid dataset_id FK
        uuid tenant_id FK
        uuid triggered_by_user_id FK
        string status
        datetime started_at
        datetime completed_at
        int total_cases
        int passed_cases
        int failed_cases
        int error_cases
        jsonb aggregate_metrics_json
        jsonb configuration_json
        datetime created_at
    }
    EVALUATION_CASE_RESULTS {
        uuid id PK
        uuid execution_id FK
        uuid evaluation_case_id FK
        string status
        string actual_intent
        string actual_risk_level
        boolean actual_requires_approval
        string actual_queue
        string actual_handoff_type
        jsonb actual_policy_result_json
        jsonb reason_codes_json
        jsonb safety_violations_json
        int latency_ms
        string error_code
        text error_message
        jsonb comparison_json
        datetime created_at
    }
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
    AGENT_RUN_EVALUATIONS {
        uuid id PK
        uuid agent_run_id FK
        uuid reviewer_user_id FK
        string overall_rating
        string corrected_intent
        string corrected_risk_level
        string corrected_queue
        boolean corrected_requires_approval
        jsonb corrected_policy_result_json
        string draft_quality
        string routing_quality
        string policy_quality
        string safety_quality
        jsonb reason_codes_json
        text reviewer_notes
        text edited_draft
        boolean is_final
        datetime created_at
    }
    SIMULATION_RUNS {
        uuid id PK
        string name
        uuid tenant_id FK
        int seed
        string status
        int scenario_count
        datetime started_at
        datetime completed_at
        datetime failed_at
        jsonb configuration
        jsonb summary
        uuid created_by_user_id FK
        datetime created_at
        datetime updated_at
    }

    EVALUATION_DATASETS ||--o{ EVALUATION_CASES : cases
    EVALUATION_DATASETS ||--o{ EVALUATION_EXECUTIONS : executions
    EVALUATION_EXECUTIONS ||--o{ EVALUATION_CASE_RESULTS : results
    EVALUATION_CASES ||--o{ EVALUATION_CASE_RESULTS : compared
    AGENT_RUNS ||--o{ AGENT_RUN_EVALUATIONS : human_review
```

## Runtime sequence

```mermaid
sequenceDiagram
    participant Admin
    participant UI as Evaluation UI
    participant API as Evaluation API
    participant Service as EvaluationService
    participant DB as PostgreSQL
    participant Workflow as Agent Workflow

    Admin->>UI: execute active dataset
    UI->>API: POST dataset execution
    API->>Service: tenant-scoped execution request
    Service->>DB: create evaluation_executions
    loop each evaluation case
        Service->>DB: load evaluation_cases expected values
        Service->>Workflow: run evaluation input
        Workflow-->>Service: actual intent/risk/approval/queue/policy
        Service->>DB: insert evaluation_case_results
    end
    Service->>DB: update aggregate counts/metrics
    API-->>UI: execution + results
```

## Invariant
Evaluation ownership is tenant-backed in dataset/execution schema. Human `agent_run_evaluations` and automated dataset execution are separate evaluation mechanisms and should remain distinguishable in analytics.
