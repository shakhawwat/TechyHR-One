# SupportOps Frontend Redesign Decision

## Current decision

Phase 4 aligns frontend role architecture and product information architecture
to the locked SupportOps business-capability model without changing backend
authorization, API contracts, or business logic.

## Decision summary

The frontend distinguishes aggregate oversight from record-level operational
execution.

- Administrator receives governance and aggregate oversight navigation.
- Supervisor receives operational management navigation.
- Support Agent receives direct customer-work execution navigation.
- Customer routes remain unchanged and outside the staff shell.

## Administrator

Administrator primary navigation is:

- Company Overview
- AI Activity
- AI Safety
- AI Quality
- Support Team
- Routing & Queues
- Conversation Context

Tickets, Approvals, Workload & Capacity, and Service Levels may remain
authorized routes where existing frontend/backend policy allows them, but they
are not Administrator primary navigation. This is an IA decision, not a
security boundary.

## Supervisor

Supervisor primary navigation is:

- Command Center
- Team Inbox
- Live Conversations
- Awaiting Customer
- Resolved
- Approvals
- Support Team
- Routing & Queues
- Workload & Capacity
- Service Levels
- Conversation Context

Supervisor does not receive AI Quality and does not receive full Administrator
AI Safety telemetry as primary navigation in Phase 4.

## Support Agent

Support Agent primary navigation is:

- My Inbox
- Live Conversations
- Awaiting Customer
- Awaiting Approval
- Resolved

Support Agent does not receive aggregate workforce, queue configuration,
approval dashboard, AI Safety, AI Quality, or AI Activity navigation.

## Shared route variants

`/dashboard/tickets` is a shared route with role-specific presentation:

- Administrator: aggregate drill-down / inspection wording.
- Supervisor: Team Inbox operations wording.
- Support Agent: My Inbox execution wording.

The same query keys, hooks, API contracts, and route permissions remain in use.

## Non-goals

- No backend changes.
- No route authorization changes.
- No security claims based on hidden navigation.
- No new API requests.
- No polling, staleTime, query-key, or package changes.
- No simulation UI.
- No customer portal redesign.
