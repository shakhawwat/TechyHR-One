# Audit of Simulation-Relevant Capabilities

This document audits the existing SupportOps AI codebase to identify reusable components, existing endpoints, and missing capabilities for implementing the "Real Operations Simulation & Pilot Readiness" phase.

## Existing Reusable Infrastructure

### 1. Database Model Definitions
The project uses PostgreSQL with SQLAlchemy. Models exist for core entities:
*   [User](file:///home/mithon-hossain/projects/supportops-ai/backend/app/models/user.py) (Roles: Administrator, Supervisor, Support Agent)
*   [Customer](file:///home/mithon-hossain/projects/supportops-ai/backend/app/models/customer.py)
*   [Order](file:///home/mithon-hossain/projects/supportops-ai/backend/app/models/order.py) & [OrderItem](file:///home/mithon-hossain/projects/supportops-ai/backend/app/models/order_item.py)
*   [Ticket](file:///home/mithon-hossain/projects/supportops-ai/backend/app/models/ticket.py) (Statuses: `open`, `triaged`, `assigned`, `in_progress`, `waiting_for_customer`, `waiting_for_approval`, `resolved`, `closed`)
*   [SupportQueue](file:///home/mithon-hossain/projects/supportops-ai/backend/app/models/support_queue.py) & [AgentQueueMembership](file:///home/mithon-hossain/projects/supportops-ai/backend/app/models/agent_queue_membership.py)
*   [AgentRun](file:///home/mithon-hossain/projects/supportops-ai/backend/app/models/agent_run.py) (Stores AI intent, risk predictions, and metadata like SLA metrics)
*   [ApprovalRequest](file:///home/mithon-hossain/projects/supportops-ai/backend/app/models/approval_request.py) (Routing rules and decisions)
*   [TicketResponseDraft](file:///home/mithon-hossain/projects/supportops-ai/backend/app/models/ticket_response_draft.py) (Draft status, version control, and lock checks)
*   [Notification](file:///home/mithon-hossain/projects/supportops-ai/backend/app/models/notification.py) (SLA warning/breach triggers)

### 2. Business Services
*   [SupportRequestService](file:///home/mithon-hossain/projects/supportops-ai/backend/app/services/support_request.py): Submission triggers automatic ticket creation, customer message creation, and triggers AI agent workflow.
*   [TicketLifecycleService](file:///home/mithon-hossain/projects/supportops-ai/backend/app/services/ticket_lifecycle.py): Standardizes status transitions, notification creations, and triggers.
*   [TicketResponseDraftService](file:///home/mithon-hossain/projects/supportops-ai/backend/app/services/ticket_response_draft.py): Manages response drafts, safety validation checks, and customer-visible message publishing.
*   [AssignmentService](file:///home/mithon-hossain/projects/supportops-ai/backend/app/services/assignment.py): Handles support agent/queue assignments.
*   [ApprovalService](file:///home/mithon-hossain/projects/supportops-ai/backend/app/services/approval.py): Standardizes approvals and rejections.
*   [AnalyticsService](file:///home/mithon-hossain/projects/supportops-ai/backend/app/services/analytics.py): Collects overall metrics like SLA breach counts, reopened rates, human handoff counts, and run latencies.

### 3. API Endpoints
All main actions are fully exposed via endpoints, ensuring we can execute simulated actions through API requests or direct service method calls with appropriate actor context.

---

## Missing Capabilities & Requirements for Simulation

### 1. Persistence & Scenario Registry
*   No database models currently exist for persisting `SimulationRun` or `SimulationScenarioRun`.
*   We need a Scenario Catalog file: `backend/app/simulation/scenarios.py` defining scenario properties, customer inputs, and expected outcomes.
*   We need a scenario runner `SimulationRunner` that invokes the real API endpoints/services using different logged-in users or direct service session calls.

### 2. Time Control
*   SLA warning and breach logic relies on real-time comparisons (`now()`).
*   To deterministically simulate warnings and breaches without waiting real minutes, we need a clock provider pattern or the ability to pass/simulate timestamps. Since `TicketSLAService` and `SLAAlertService` accept `evaluated_at: datetime | None`, we can mock/override the current time inside our simulation scripts or supply simulated times when invoking services.

### 3. Fake LLM Mocking
*   By default, `settings.llm_draft_enabled` controls LLM. When disabled, the drafting service falls back to a deterministic rules-based responder (`self._build_deterministic_draft` inside `app/agents/nodes.py`), which uses the seed database context and does not require external LLM calls. We can leverage this to run the simulation offline.

### 4. Database Consistency Auditer
*   We need a database consistency checker (`backend/app/simulation/consistency.py`) to verify that the generated records (tickets, messages, drafts, approvals, assignments) are properly linked, free of duplicates, and consistent with the lifecycle event states.

---

## Key Risks
*   **Destructive Data Seeding**: Running the simulation seed might overwrite real production databases.
    *   *Mitigation*: Implement an explicit `SIMULATION_MODE=true` environment check and refuse to run if disabled.
*   **Global Time Contamination**: Monkeypatching `datetime.now()` globally could break connection pools or concurrent requests.
    *   *Mitigation*: Avoid monkeypatching; instead, construct records with backdated timestamps directly or pass parameter overrides to services/scenarios.
*   **External Integration Side-Effects**: Running a simulation could trigger external requests (e.g. sending emails or contacting payment providers).
    *   *Mitigation*: Verify that existing email/notification providers are fully mocked or disabled during test runs. Ensure no real payment/refund executions are triggered.
