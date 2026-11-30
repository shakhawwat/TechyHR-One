# SupportOps Role IA Map

This document records the Phase 4 frontend information architecture after
aligning navigation and shared route presentation to the locked SupportOps
business-capability model.

Phase 4 is presentation and information architecture only. It does not change
backend authorization, API contracts, business rules, tenant isolation, ticket
lifecycle behavior, assignment behavior, approvals, AI behavior, or data
loading semantics.

## Administrator

### Primary capabilities

- CAP-10 AI Agent System
- CAP-11 AI Safety & Redactions
- CAP-13 AI Quality

### Secondary capabilities

- CAP-03 Ticketing aggregate visibility
- CAP-06 Routing aggregate/configuration visibility
- CAP-07 Workforce aggregate visibility
- CAP-08 Approval aggregate visibility
- CAP-09 SLA aggregate visibility
- CAP-12 Conversation Context aggregate/advanced visibility
- CAP-14 ERP aggregate support context where already surfaced

### Aggregate-only capabilities

- Open conversations
- Unassigned open work
- Approval backlog counts
- Queue health summary
- SLA health
- AI activity summary

### Navigation

- Overview
  - Company Overview
- AI & Governance
  - AI Activity
  - AI Safety
  - AI Quality
- Team & Routing
  - Support Team
  - Routing & Queues
- Context
  - Conversation Context

### Workflow ownership

Administrator governs the system and inspects aggregate operational health.
Administrator is not the primary customer-conversation execution role and does
not receive Tickets, Approvals, or Workload & Capacity as primary sidebar
workflows.

### Shared routes and variants

- `/dashboard`: Company Overview.
- `/dashboard/tickets`: authorized inspection variant when manually opened from
  a drill-down or URL; no direct "Needs your response" execution framing.
- `/dashboard/tickets/[ticketId]/workspace`: broad authorized access remains a
  backend/frontend route-guard fact, not a primary navigation item.
- `/dashboard/approvals*`, `/dashboard/workforce`, `/dashboard/sla`: broad
  authorized access may remain, but these are not primary Administrator
  sidebar workflows.

## Supervisor

### Primary capabilities

- CAP-03 Ticketing
- CAP-06 Routing & Assignment
- CAP-07 Workforce Capacity
- CAP-08 Approvals
- CAP-09 SLA

### Secondary capabilities

- CAP-04 Conversation oversight
- CAP-12 Memory/Context

### Aggregate-only capabilities

- AI activity and safety signals only where they are already embedded in
  operations or secondary context. Full AI Quality and full AI Safety telemetry
  are not primary Supervisor navigation.

### Navigation

- Overview
  - Command Center
- Inbox
  - Team Inbox
  - Live Conversations
  - Awaiting Customer
  - Resolved
- Operations
  - Approvals
  - Support Team
  - Routing & Queues
  - Workload & Capacity
  - Service Levels
- AI Support
  - Conversation Context

### Workflow ownership

Supervisor owns operational management: triage oversight, approval decisions,
routing, queue health, capacity, and service-level intervention.

### Shared routes and variants

- `/dashboard`: Command Center.
- `/dashboard/tickets`: Team Inbox operational variant.
- `/dashboard/approvals*`: primary decision workflow.
- `/dashboard/sla`: primary service-level intervention workflow.

## Support Agent

### Primary capabilities

- CAP-03 Ticketing
- CAP-04 Conversation & Realtime
- CAP-05 Agent Workspace
- CAP-12 Memory & Context
- CAP-14 ERP support context

### Secondary capabilities

- None exposed as top-level management navigation in Phase 4.

### Aggregate-only capabilities

- None in primary navigation.

### Navigation

- My Work
  - My Inbox
  - Live Conversations
  - Awaiting Customer
  - Awaiting Approval
  - Resolved

### Workflow ownership

Support Agent owns direct customer-support execution: responding to customers,
using the workspace, and resolving assigned work.

### Shared routes and variants

- `/dashboard/tickets`: My Inbox execution variant.
- `/dashboard/tickets/[ticketId]` and `/dashboard/tickets/[ticketId]/workspace`:
  direct support-work execution routes.

## Customer

### Primary capabilities

- CAP-02 Support Intake
- CAP-04 Conversation
- Own ticket visibility
- Feedback and resolution actions

### Navigation

Customer routes remain outside the staff shell:

- `/support`
- `/support/claim`
- `/support/tickets`
- `/support/tickets/[ticketId]`

### Phase 4 impact

No customer portal redesign was performed in Phase 4. Customer IA is deferred
to Phase 11.

## Performance contract

- Navigation changes add zero API requests.
- Administrator dashboard remains six queries:
  `/analytics/overview`, `/analytics/tickets`, `/analytics/sla`,
  `/analytics/agent-runs`, `/analytics/approvals`, `/analytics/queues`.
- Supervisor dashboard remains five queries:
  `/analytics/overview`, `/analytics/tickets`, `/analytics/sla`,
  `/analytics/agent-runs`, `/analytics/approvals`.
- Agent landing remains one ticket-list query.
- No polling, staleTime, query-key, package, or endpoint changes were made.
