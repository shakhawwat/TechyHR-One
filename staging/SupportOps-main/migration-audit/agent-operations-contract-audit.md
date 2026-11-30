# SupportOps AI Agent Operations Contract Audit

Date: July 17, 2026
Project root: `/home/mithon-hossain/projects/supportops-ai`
Scope: audit only, no implementation

## Executive Summary

The backend already exposes meaningful operational APIs for ticket inbox listing, assignments, lifecycle transitions, approvals, agent-run inspection, traces, support-context memory, notifications, and analytics. The frontend dashboard is partly aligned with that surface, but it is mostly read-only outside evaluations and does not yet implement the full agent-operations workflow.

The current state is best described as:

- Supported: inbox listing, ticket detail read models, assignment administration APIs, approval listing/detail/review, agent-run listing/detail/trace, lifecycle transitions, support-context reads, notifications, analytics, evaluation operations
- Partial: queue-aware inbox context, approval workflow UX, message sending UX, assignment UX, memory/trace UX breadth, SLA state exposure in ticket list, operational linking between surfaces
- Missing: internal note API, dedicated draft-review-send contract, draft safety validation endpoint, outbound-send workflow API, frontend mutation flows for approvals/assignments/lifecycle/messages, unified agent workspace endpoint, explicit inbox counters/queue summaries, operational notification UI

## Route Inventory By Workflow Area

### Inbox and Ticket Detail

Backend:

- `GET /tickets` in [backend/app/api/v1/tickets.py](/home/mithon-hossain/projects/supportops-ai/backend/app/api/v1/tickets.py:63)
- `GET /tickets/{ticket_id}` in [backend/app/api/v1/tickets.py](/home/mithon-hossain/projects/supportops-ai/backend/app/api/v1/tickets.py:137)
- `GET /tickets/by-number/{ticket_number}` in [backend/app/api/v1/tickets.py](/home/mithon-hossain/projects/supportops-ai/backend/app/api/v1/tickets.py:112)
- `GET /memory/tickets/{ticket_id}/context` in [backend/app/api/v1/memory.py](/home/mithon-hossain/projects/supportops-ai/backend/app/api/v1/memory.py:55)
- `GET /traces/tickets/{ticket_id}` in [backend/app/api/v1/traces.py](/home/mithon-hossain/projects/supportops-ai/backend/app/api/v1/traces.py:101)

Frontend consumers:

- [frontend/src/app/dashboard/tickets/page.tsx](/home/mithon-hossain/projects/supportops-ai/frontend/src/app/dashboard/tickets/page.tsx:97)
- [frontend/src/app/dashboard/tickets/[ticketId]/page.tsx](/home/mithon-hossain/projects/supportops-ai/frontend/src/app/dashboard/tickets/[ticketId]/page.tsx:33)

Classification:

- Status: `partial`
- Why: the inbox list is real and filterable, and ticket detail aggregates trace and context, but there is no single workspace contract for agent actions and some displayed fields are not fully backed.

Observed capabilities:

- Pagination and filters for `search`, `status`, `priority`, `category`, `customer_id`, `assigned_agent_id`, `queue_id`, `is_assigned`, `requires_approval`, created-at range, and sort fields
- Authorization limits support agents to their assigned tickets via [backend/app/services/ticket_query.py](/home/mithon-hossain/projects/supportops-ai/backend/app/services/ticket_query.py:211)
- Queue and approval summary are composed into list results

Gaps:

- `sla_state` exists on `TicketListItem` but is not populated in `TicketQueryService`; list rows will effectively show "Not tracked" from the frontend fallback
- No endpoint for inbox counters such as "mine", "unassigned", "waiting for approval", "breached", or "by queue"
- No dedicated queue inbox endpoint like `/tickets/mine` or `/queues/{id}/tickets`
- No ticket detail action bundle for assignment, lifecycle, message draft, approval decisions, and notifications in one response

### Assignment Operations

Backend:

- Queue CRUD and agent profile APIs in [backend/app/api/v1/assignments.py](/home/mithon-hossain/projects/supportops-ai/backend/app/api/v1/assignments.py:48)
- Ticket assignment read, preview, auto-assign, manual-assign, reassign, unassign, history, queue workload, and agent workload in [backend/app/api/v1/assignments.py](/home/mithon-hossain/projects/supportops-ai/backend/app/api/v1/assignments.py:230)

Frontend consumers:

- No direct assignment management page found in `frontend/src/app/dashboard`
- Queue and agent pages consume analytics only:
  - [frontend/src/app/dashboard/queues/page.tsx](/home/mithon-hossain/projects/supportops-ai/frontend/src/app/dashboard/queues/page.tsx:12)

Classification:

- Status: `partial`
- Why: the backend assignment contract is strong, but the frontend does not drive it yet.

Observed capabilities:

- Automatic and manual assignment APIs
- Assignment preview for recommendation before mutation
- Reassignment and unassignment
- Assignment history
- Queue and agent workload read models

Gaps:

- No dashboard workflow for assign/reassign/unassign
- No "claim ticket" endpoint for assigned agents
- No inbox-integrated assignment action surface
- No lightweight assignment summary endpoint for list rows beyond current joins

### Internal Notes

Search evidence:

- `rg` found no `TicketInternalNote`, `internal_note`, `is_internal`, or equivalent backend API/model contract

Classification:

- Status: `missing`

Gaps:

- No internal note model
- No internal note API
- No internal note read/write UI
- No distinction between customer-visible and staff-only conversation artifacts beyond sender type

### Approvals

Backend:

- `GET /approvals` in [backend/app/api/v1/approvals.py](/home/mithon-hossain/projects/supportops-ai/backend/app/api/v1/approvals.py:27)
- `GET /ai/approvals/{approval_request_id}` and review packet routes in [backend/app/api/v1/ai.py](/home/mithon-hossain/projects/supportops-ai/backend/app/api/v1/ai.py:79)
- `POST /ai/approvals/{approval_request_id}/approve` and `/reject` in [backend/app/api/v1/ai.py](/home/mithon-hossain/projects/supportops-ai/backend/app/api/v1/ai.py:196)

Frontend consumers:

- List page: [frontend/src/app/dashboard/approvals/page.tsx](/home/mithon-hossain/projects/supportops-ai/frontend/src/app/dashboard/approvals/page.tsx:80)
- Detail page: [frontend/src/app/dashboard/approvals/[approvalId]/page.tsx](/home/mithon-hossain/projects/supportops-ai/frontend/src/app/dashboard/approvals/[approvalId]/page.tsx:36)
- Ticket detail deep-links to approval detail: [frontend/src/app/dashboard/tickets/[ticketId]/page.tsx](/home/mithon-hossain/projects/supportops-ai/frontend/src/app/dashboard/tickets/[ticketId]/page.tsx:53)

Classification:

- Status: `partial`
- Why: backend review and decision APIs exist, frontend currently reads but does not act.

Observed capabilities:

- Filterable approval inbox
- Approval detail record
- Action-type-specific review packet endpoints
- Approve and reject mutation endpoints that return approval, updated run, and optional message id

Gaps:

- Approval detail page is explicitly read-only
- No frontend approve/reject controls
- Frontend `reviewPath` map uses values that do not fully match backend action naming conventions:
  - frontend expects `payment_issue_review` and `escalation_recommendation`
  - approvals list options use `payment_issue_recommendation` and `escalation_handoff`
  - this likely causes detail review packet misses for some approval types
- No bulk approval workflow

### Drafts, Safety, and Outbound Sending

Backend evidence:

- Agent runs store `draft_response` in [backend/app/schemas/agent.py](/home/mithon-hossain/projects/supportops-ai/backend/app/schemas/agent.py:70)
- Workflow generates `draft_response` in [backend/app/agents/nodes.py](/home/mithon-hossain/projects/supportops-ai/backend/app/agents/nodes.py:1342)
- Generic message creation exists in [backend/app/api/v1/messages.py](/home/mithon-hossain/projects/supportops-ai/backend/app/api/v1/messages.py:55)

Frontend consumers:

- Agent-run detail shows trace and evaluation form, but no draft editing or send flow:
  - [frontend/src/app/dashboard/agent-runs/[agentRunId]/page.tsx](/home/mithon-hossain/projects/supportops-ai/frontend/src/app/dashboard/agent-runs/[agentRunId]/page.tsx:18)

Classification:

- Status: `partial` for draft generation, `missing` for operator send workflow

Observed capabilities:

- AI processing can create a draft inside agent-run state
- Supervisory approval decision can return a `message_id`, implying some post-approval emission path
- Generic `POST /messages` can create support, customer, AI-agent, or system messages with auth checks

Gaps:

- No dedicated draft retrieval/edit/save/send endpoint family
- No explicit "validate draft safety" endpoint
- No "send drafted response" contract with preview, audit reason, and idempotency semantics
- No frontend draft editor
- No frontend send confirmation or approval-aware send path
- No outbound-delivery status model surfaced to dashboard

### Lifecycle

Backend:

- Lifecycle read and history in [backend/app/api/v1/ticket_lifecycle.py](/home/mithon-hossain/projects/supportops-ai/backend/app/api/v1/ticket_lifecycle.py:92)
- Transition actions: `triage`, `start-work`, `wait-for-customer`, `wait-for-approval`, `resolve`, `close`, `reopen`, `transition`

Frontend consumers:

- Ticket detail reads timeline via traces, not lifecycle history directly:
  - [frontend/src/app/dashboard/tickets/[ticketId]/page.tsx](/home/mithon-hossain/projects/supportops-ai/frontend/src/app/dashboard/tickets/[ticketId]/page.tsx:39)

Classification:

- Status: `partial`

Observed capabilities:

- Strong backend transition surface
- Role-aware authorization for assigned agents versus supervisors
- Structured lifecycle event records

Gaps:

- No frontend lifecycle controls
- No direct lifecycle history UI using lifecycle endpoints
- Timeline and lifecycle are separate read models rather than a unified case history contract

### Trace and Explainability

Backend:

- Agent-run trace, step detail, and ticket timeline in [backend/app/api/v1/traces.py](/home/mithon-hossain/projects/supportops-ai/backend/app/api/v1/traces.py:61)

Frontend consumers:

- Agent-run detail: [frontend/src/app/dashboard/agent-runs/[agentRunId]/page.tsx](/home/mithon-hossain/projects/supportops-ai/frontend/src/app/dashboard/agent-runs/[agentRunId]/page.tsx:25)
- Ticket detail timeline: [frontend/src/app/dashboard/tickets/[ticketId]/page.tsx](/home/mithon-hossain/projects/supportops-ai/frontend/src/app/dashboard/tickets/[ticketId]/page.tsx:39)

Classification:

- Status: `supported`

Observed capabilities:

- Authorized trace inspection for staff
- Ticket-level chronological timeline
- Step-detail contract

Gap notes:

- Good read coverage already exists
- No direct link from approvals detail to step-specific evidence packet beyond generic review endpoint

### Memory and Context

Backend:

- Ticket context, conversation summaries, customer memories, related tickets, unresolved tickets, recent resolutions, generation events in [backend/app/api/v1/memory.py](/home/mithon-hossain/projects/supportops-ai/backend/app/api/v1/memory.py:55)

Frontend consumers:

- Ticket detail context: [frontend/src/app/dashboard/tickets/[ticketId]/page.tsx](/home/mithon-hossain/projects/supportops-ai/frontend/src/app/dashboard/tickets/[ticketId]/page.tsx:45)
- Memory analytics page is analytics-only: [frontend/src/app/dashboard/memory/page.tsx](/home/mithon-hossain/projects/supportops-ai/frontend/src/app/dashboard/memory/page.tsx:11)

Classification:

- Status: `partial`

Observed capabilities:

- Ticket support context
- Summary generation, refresh, history, invalidation
- Customer memory extraction and invalidation
- Related-ticket and recent-resolution context

Gaps:

- Frontend only consumes ticket context, not the broader memory APIs
- No operator page for summary refresh, memory invalidation, or customer memory inspection
- No unified workspace view combining context with actionable controls

### Notifications and SLA

Backend:

- Notification inbox actions and ticket notification history in [backend/app/api/v1/notifications.py](/home/mithon-hossain/projects/supportops-ai/backend/app/api/v1/notifications.py:46)
- SLA scan mutation at `POST /notifications/sla/scan`

Frontend consumers:

- No notification inbox page found
- SLA page reads analytics only: [frontend/src/app/dashboard/sla/page.tsx](/home/mithon-hossain/projects/supportops-ai/frontend/src/app/dashboard/sla/page.tsx:13)

Classification:

- Status: `partial`

Observed capabilities:

- Personal notification list, unread count, mark-read, acknowledge, dismiss
- Supervisor SLA scan trigger
- Ticket notification history

Gaps:

- No dashboard notification center
- No UI for unread count or actionable notifications
- SLA page intentionally does not trigger scans, so operational scan flow is backend-only

### Analytics and Safety

Backend:

- Analytics endpoints in [backend/app/api/v1/analytics.py](/home/mithon-hossain/projects/supportops-ai/backend/app/api/v1/analytics.py:41)

Frontend consumers:

- Queue, memory, safety, SLA pages all consume analytics endpoints

Classification:

- Status: `supported` for telemetry, `not operational workflow`

Observed capabilities:

- Ticket, agent-run, approval, SLA, queue, agent, safety, and memory metrics

Gap notes:

- Strong read-only telemetry
- Not a substitute for action workflows

### Evaluation Operations

Backend:

- Dataset and execution endpoints in [backend/app/api/v1/evaluations.py](/home/mithon-hossain/projects/supportops-ai/backend/app/api/v1/evaluations.py:50)

Frontend consumers:

- Datasets and executions pages under `frontend/src/app/dashboard/evaluations`

Classification:

- Status: `supported`

Gap notes:

- This area is the most complete end-to-end workflow in the dashboard today

## Backend Contract Quality Notes

### Strong Areas

- Ticket, approval, and agent-run list endpoints follow a consistent paginated response shape
- Authorization is enforced in query services, not only at page level
- Trace and memory detail contracts are already separated from generic CRUD
- Assignment and lifecycle mutations are more mature than the frontend suggests

### Contract Mismatches and Risks

- `TicketListItem.sla_state` is not populated by the query service
- Approval action naming appears inconsistent across frontend mapping and backend list vocabulary
- The frontend assumes detail routes under tickets, approvals, and agent-runs but not all adjacent operator actions are wired
- Draft generation exists in workflow state, but there is no explicit API contract for human draft handling

## Frontend Dashboard Coverage

### Fully or Mostly Wired

- Ticket list and ticket detail read views
- Approval list and detail read views
- Agent-run list and detail read views
- Evaluation dataset and execution workflows
- Analytics pages

### Missing Operator Flows

- Assign or claim a ticket
- Reassign or unassign a ticket
- Transition lifecycle state from the dashboard
- Approve or reject from the dashboard
- Read/write internal notes
- Edit, validate, or send an AI draft response
- Work a personal notification inbox
- Inspect and manage customer memories outside raw ticket context

## Capability Classification Matrix

- Ticket inbox list filters: `partial`
- Ticket detail workspace/context: `partial`
- Queue and assignment administration APIs: `supported`
- Assignment frontend workflow: `missing`
- Internal notes: `missing`
- Approval list/detail read models: `supported`
- Approval decision frontend workflow: `missing`
- AI draft generation backend: `partial`
- Draft review/edit/send contract: `missing`
- Safety telemetry: `supported`
- Draft safety action workflow: `missing`
- Message sending backend primitive: `partial`
- Lifecycle backend transitions: `supported`
- Lifecycle frontend controls: `missing`
- Trace and timeline inspection: `supported`
- Memory/context backend: `supported`
- Memory operator frontend: `missing`
- Notifications backend: `partial`
- Notifications frontend: `missing`
- Analytics: `supported`
- Evaluations: `supported`

## Recommended Next Implementation Order

1. Fix contract mismatches already implied by current UI
2. Add a unified ticket workspace action contract
3. Add internal notes
4. Add approval decision UI
5. Add assignment actions in ticket detail
6. Add draft-review-validate-send workflow
7. Add notification center
8. Add memory operator surfaces

### Step 1: Current UI Contract Fixes

- Populate `sla_state` in ticket inbox responses or remove the column
- Normalize approval action-type enums across backend and frontend
- Verify every dashboard detail deep-link has a stable backend counterpart

### Step 2: Unified Workspace Contract

Recommended addition:

- A consolidated read endpoint for ticket workspace state that joins:
  - ticket
  - assignment summary
  - lifecycle summary
  - approval summary
  - latest agent run summary
  - support context
  - notification summary
  - allowed actions for current user

This would reduce frontend orchestration complexity and make action gating explicit.

## Bottom Line

SupportOps AI already has a substantial backend operations surface, but the current dashboard is still mostly an observation console plus evaluations. The biggest missing pieces for true agent operations are internal notes, frontend mutation flows, and an explicit draft-review-send contract that turns AI output into a safe operator workflow.
