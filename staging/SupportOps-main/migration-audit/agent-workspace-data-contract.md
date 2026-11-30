# Agent Workspace Data Contract Audit

Audited: 2026-07-18

## Purpose

Maps every data section of the Unified Agent Workspace response to its authoritative
backend source, authorization rule, and workspace usage. No new business logic is
introduced; the workspace endpoint composes existing services only.

---

## Section Map

| Field / Section | Authoritative Source | Existing Endpoint / Service | Nullable | Auth Rule | Workspace Usage |
|---|---|---|---|---|---|
| **ticket** | `Ticket` model | `GET /tickets/{ticket_id}` → `TicketService.get_ticket` | No | `ensure_ticket_read_access` (staff + customer-own) | Always present |
| **customer** | `Customer` model | `GET /customers/{customer_id}` → `CustomerService.get_customer` | No | `ensure_customer_read_access` | Identity/context panel |
| **order** | `Order` + `OrderItem` models | `GET /orders/customer/{customer_id}` → `OrderService` | Yes (ticket may have no order) | `StaffUser` | Order context panel |
| **order_items** | `OrderItem` model | loaded with order | Yes | inherits from order | Order context panel |
| **conversation** | `Conversation` model | `GET /conversations/ticket/{ticket_id}` → `ConversationService` | Yes | `ensure_ticket_read_access` | Conversation panel |
| **messages** | `Message` model | `GET /messages/conversation/{conversation_id}` → `MessageService` | Yes | customer-own or staff | Customer conversation thread |
| **internal_notes** | `TicketInternalNote` (NEW) | `GET /tickets/{ticket_id}/internal-notes` (NEW) | Yes | staff only (never customer) | Internal notes panel |
| **assignment** | `TicketAssignment` model | `GET /assignments/tickets/{ticket_id}` → `AssignmentService` | Yes | `StaffUser` | Right panel — assignment state |
| **assignment_history** | `TicketAssignmentEvent` model | `GET /assignments/tickets/{ticket_id}/history` → `AssignmentService` | Yes (empty list) | `StaffUser` | Right panel — history |
| **lifecycle** | `Ticket` status fields | `GET /tickets/{ticket_id}/lifecycle` → `TicketLifecycleService.get_current_state` | No | staff (customers forbidden) | Right panel — lifecycle state |
| **approval** | `ApprovalRequest` model | `GET /ai/approvals/{approval_id}` + context from support_context | Yes | `StaffUser` | Right panel — approval state |
| **latest_agent_run** | `AgentRun` model | `GET /agent-runs?ticket_id=...&sort_by=created_at&sort_order=desc&page_size=1` → `AgentRunQueryService` | Yes | `StaffUser` | AI context panel |
| **ai_context.intent** | `AgentRun.intent` | from latest_agent_run | Yes | `StaffUser` | AI context panel |
| **ai_context.intent_confidence** | `AgentRun.confidence` | from latest_agent_run | Yes | `StaffUser` | AI context panel |
| **ai_context.risk** | `AgentRun.risk_level` | from latest_agent_run | Yes | `StaffUser` | AI context panel |
| **ai_context.reason_codes** | `AgentRun.state_json["escalation_reason_codes"]` | from latest_agent_run.state_json | Yes | `StaffUser` | AI context panel |
| **ai_context.recommendation** | `AgentRun.state_json["escalation_handoff_type"]` / `["escalation_queue"]` | from latest_agent_run.state_json | Yes | `StaffUser` | AI context panel |
| **ai_context.draft_response** | `AgentRun.draft_response` | from latest_agent_run | Yes | `StaffUser` | AI draft (review-only) |
| **memory_context** | `ConversationSummary` + `CustomerSupportMemory` | `GET /memory/tickets/{ticket_id}/context` → `SupportContextService` | Yes | `StaffUser` | Memory/context panel |
| **memory_context.freshness** | `ConversationMemoryService.is_stale` | derived by `SupportContextService` | No | `StaffUser` | Memory freshness badge |
| **sla** | `AgentRun.state_json` (sla_minutes, sla_due_at) + `TicketSLAService` | `app/services/ticket_sla.py` | Yes | `StaffUser` | SLA panel |
| **notifications** | `Notification` model | `GET /notifications/tickets/{ticket_id}` → `NotificationService` | Yes | `StaffUser` | Notification summary |
| **allowed_actions** | Computed from role + ticket state + lifecycle rules | NEW: `WorkspaceAllowedActionsService` (derives from existing `VALID_TRANSITIONS`, `can_staff_transition_ticket`, role checks) | No | `StaffUser` | Controls visibility |
| **links** | Derived from IDs (ticket, approval, agent_run, trace) | Constructed in workspace service | No | — | Navigation links |

---

## Internal Notes — New Artifact Needed

The audit confirms **no internal note model exists**. Customer-visible messages (`Message` table)
must remain separate. Internal notes require:

- New table: `ticket_internal_notes`
- FK to `tickets.id`
- FK to `users.id` (author)
- `body` TEXT NOT NULL with length constraint
- `is_edited` BOOLEAN
- Indexes: `(ticket_id, created_at)`, `(author_user_id)`
- Never appears in customer-facing message lists
- Always requires staff authorization

---

## Authorization Summary

| Role | Workspace | Internal Notes | Lifecycle Controls | Assignment Controls |
|---|---|---|---|---|
| customer | Forbidden (403) | Forbidden | Forbidden | Forbidden |
| support_agent | Own + assigned tickets | Read + create own | Start work, wait, resolve on assigned | — |
| supervisor | All tickets | Read + create + edit any | All transitions | Assign / reassign / unassign |
| administrator | All tickets | Read + create + edit any | All transitions | Assign / reassign / unassign |

---

## No-Mutation Contract

Opening `GET /tickets/{ticket_id}/workspace` must never:
- Start an AI run
- Create an approval
- Assign a ticket
- Transition lifecycle
- Create a note
- Refresh memory
- Send a message
- Run SLA scan
