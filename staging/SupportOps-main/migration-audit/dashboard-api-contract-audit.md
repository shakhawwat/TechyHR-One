# Dashboard API Contract Audit

Date: July 25, 2026
Project root: `/home/mithon-hossain/projects/supportops-ai`
Scope: dashboard/auth/API/navigation audit before any Pass 6 work

## Executive Summary

The redesigned dashboard had one confirmed frontend/backend contract break: the employee hook called `GET /agents`, but the backend registers agent profile APIs under `GET /assignments/agents`. Because the Employees and Queues pages both depended on that hook, Employees failed and Queues could not prove live membership counts.

The frontend has now been aligned to the registered backend endpoint. Unsupported prototype navigation and SaaS placeholders were disabled or removed rather than presented as real production state.

## Frontend Route Inventory

| Route | Page file | Status | Navigation entry | Required role | Backend dependencies | Runtime status |
| --- | --- | --- | --- | --- | --- | --- |
| `/dashboard` | `frontend/src/app/dashboard/page.tsx` | Implemented, needs live verification | Yes, administrator | Staff, non-customer | `/analytics/overview`, `/analytics/tickets`, `/analytics/agent-runs`, `/analytics/approvals`, `/analytics/sla` | Static audit fixed required/optional loading split |
| `/dashboard/employees` | `frontend/src/app/dashboard/employees/page.tsx` | Implemented, needs live verification | Yes, supervisor/admin | Supervisor or administrator | `/assignments/agents` | Fixed from broken `/agents` |
| `/dashboard/queues` | `frontend/src/app/dashboard/queues/page.tsx` | Implemented, needs live verification | Yes, supervisor/admin | Supervisor or administrator | `/analytics/queues`, `/assignments/agents`, `/assignments/queues` | Fixed employee dependency and false-zero handling |
| `/dashboard/tickets` | `frontend/src/app/dashboard/tickets/page.tsx` | Existing operational page | Yes, staff | Staff | `/tickets` | Not changed in this slice |
| `/dashboard/tickets/[ticketId]` | `frontend/src/app/dashboard/tickets/[ticketId]/page.tsx` | Existing operational page | Deep link | Staff | `/tickets`, `/traces`, `/memory`, `/assignments` | Not changed in this slice |
| `/dashboard/tickets/[ticketId]/workspace` | `frontend/src/app/dashboard/tickets/[ticketId]/workspace/page.tsx` | Existing workspace page | Deep link | Staff | `/tickets/{id}/workspace`, assignment preview, realtime endpoints | Not changed in this slice |
| `/dashboard/agent-runs` | `frontend/src/app/dashboard/agent-runs/page.tsx` | Existing operational page | Not in admin prototype nav | Staff | `/agent-runs` | Not changed in this slice |
| `/dashboard/agent-runs/[agentRunId]` | `frontend/src/app/dashboard/agent-runs/[agentRunId]/page.tsx` | Existing detail page | Deep link | Staff | `/ai/runs/{id}`, `/traces/agent-runs/{id}` | Not changed in this slice |
| `/dashboard/approvals` | `frontend/src/app/dashboard/approvals/page.tsx` | Existing operational page | Supervisor nav | Supervisor/admin | `/approvals`, `/analytics/approvals` | Not changed in this slice |
| `/dashboard/approvals/[approvalId]` | `frontend/src/app/dashboard/approvals/[approvalId]/page.tsx` | Existing decision page | Deep link | Supervisor/admin | `/ai/approvals/{id}`, approval review routes | Not changed in this slice |
| `/dashboard/evaluations` and children | `frontend/src/app/dashboard/evaluations/**` | Existing evaluation workflow | Not in prototype nav | Staff where authorized | `/evaluations/*` | Not changed in this slice |
| `/dashboard/memory` | `frontend/src/app/dashboard/memory/page.tsx` | Existing analytics page | Support/supervisor nav | Staff | `/analytics/memory` | Not changed in this slice |
| `/dashboard/safety` | `frontend/src/app/dashboard/safety/page.tsx` | Existing analytics page | Not in prototype nav | Staff | `/analytics/safety` | Not changed in this slice |
| `/dashboard/sla` | `frontend/src/app/dashboard/sla/page.tsx` | Existing analytics page | Supervisor nav | Staff/supervisor | `/analytics/sla` | Not changed in this slice |
| `/dashboard/roles` | No page file | Missing | Disabled | Administrator | No dedicated frontend route | No longer linked |
| `/dashboard/capacity` | No page file | Missing, Pass 6 not started | Disabled | Administrator | Not implemented | No longer linked |
| `/dashboard/workforce` | No page file | Missing | No active link | Administrator | Not implemented | Not linked |
| `/dashboard/analytics` | No page file | Missing | Disabled | Supervisor/admin | Analytics endpoints exist, route not implemented | No longer linked |
| `/dashboard/settings` | No page file | Missing | Disabled | Administrator | No dedicated route | No longer linked |

## Backend Endpoint Inventory

Relevant registered prefixes:

| Area | Registered endpoints |
| --- | --- |
| Authentication | `POST /auth/login`, `GET /auth/me`, `GET /auth/me/permissions` |
| Users | `POST /users`, `GET /users/{user_id}` |
| Support agents | `POST /assignments/agents`, `GET /assignments/agents`, `GET /assignments/agents/{agent_profile_id}`, `PATCH /assignments/agents/{agent_profile_id}`, `GET /assignments/agents/{agent_profile_id}/workload` |
| Queue memberships | `POST /assignments/agents/{agent_profile_id}/queues`, `DELETE /assignments/agents/{agent_profile_id}/queues/{queue_id}` |
| Queues | `GET /assignments/queues`, `POST /assignments/queues`, `GET /assignments/queues/{queue_id}`, `PATCH /assignments/queues/{queue_id}`, `GET /assignments/queues/{queue_id}/workload` |
| Assignments | `GET /assignments/tickets/{ticket_id}`, `POST /assignments/tickets/{ticket_id}/preview`, `auto-assign`, `manual-assign`, `reassign`, `unassign`, `GET /assignments/tickets/{ticket_id}/history` |
| Analytics | `/analytics/overview`, `/analytics/tickets`, `/analytics/agent-runs`, `/analytics/approvals`, `/analytics/sla`, `/analytics/queues`, `/analytics/agents`, `/analytics/safety`, `/analytics/memory` |
| Tickets | `/tickets`, `/tickets/{ticket_id}`, `/tickets/by-number/{ticket_number}`, workspace, internal notes, response drafts |
| Approvals | `GET /approvals`, `/ai/approvals/*`, approve/reject routes |
| Feedback | Customer feedback exists under `/customer/tickets/{ticket_id}/feedback` |
| Organizations | No organization/tenant administration API found in this scope |
| Roles/permissions | `GET /auth/me/permissions`; no dedicated role-management route found |

## Frontend-To-Backend Contract Matrix

| Frontend page | Hook/client | Method | Requested endpoint before | Actual backend endpoint | Expected response | Authorization | Current result | Required fix |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `/dashboard` | `useDashboardAnalytics` | GET | `/analytics/overview` | Same | `AnalyticsOverviewRead` | Staff | Logs show 200 | Keep as required query |
| `/dashboard` | `useDashboardAnalytics` | GET | `/analytics/tickets` | Same | `TicketMetricsRead` | Staff | Logs show 200 | Keep as required query |
| `/dashboard` | `useDashboardAnalytics` | GET | `/analytics/agent-runs` | Same | `AgentRunMetricsRead` | Staff | Logs show 200 | Treat as optional section |
| `/dashboard` | `useDashboardAnalytics` | GET | `/analytics/approvals` | Same | `ApprovalMetricsRead` | Staff | Logs show 200 | Treat as optional section |
| `/dashboard` | `useDashboardAnalytics` | GET | `/analytics/sla` | Same | `SLAMetricsRead` | Staff | Logs show 200 | Keep as required query |
| `/dashboard/employees` | `useAgents` | GET | `/agents` | `/assignments/agents` | `SupportAgentProfileRead[]` | Supervisor/admin | Was 404 | Fixed hook endpoint |
| `/dashboard/queues` | `useQueries` | GET | `/analytics/queues` | Same | `{ queues: QueueWorkload[] }` | Supervisor/admin | Needs live verification | Preserve queue workload |
| `/dashboard/queues` | `useAgents` | GET | `/agents` | `/assignments/agents` | `SupportAgentProfileRead[]` | Supervisor/admin | Was 404 via shared hook | Fixed hook endpoint |
| `/dashboard/queues` | `AgentConfig` | GET | `/assignments/agents` | Same | `SupportAgentProfileRead[]` | Supervisor/admin | Already aligned | No change |
| `/dashboard/queues` | `AgentConfig` | GET | `/assignments/queues` | Same | `SupportQueueRead[]` | Staff | Already aligned | No change |

## `/agents` 404 Audit

- Introduced in `frontend/src/hooks/use-agents.ts`.
- Consumers: `frontend/src/app/dashboard/employees/page.tsx` and `frontend/src/app/dashboard/queues/page.tsx`.
- It appears to be a frontend contract assumption from dashboard redesign work, not a registered backend route.
- Correct existing route: `GET /assignments/agents`.
- OpenAPI generated types include `/assignments/agents` and do not define top-level `/agents`.
- Response shape is a raw array of `SupportAgentProfileRead`, matching the hook’s expected `SupportAgentProfile[]`.
- Authorization requires `SupervisorUser`, so support agents should not administer employee lists.

## Overview Loading Audit

Confirmed risk: only `overview.isError` was handled. If `tickets` or `sla` failed after loading, the page could render neither skeleton nor content.

Fix: required analytics are now grouped as overview, tickets, and SLA. Optional analytics failures for agent-runs and approvals remain localized.

## Navigation Audit

Broken admin links were present for `/dashboard/roles`, `/dashboard/capacity`, `/dashboard/analytics`, and `/dashboard/settings`. These routes have no page files. They are now disabled and marked `Soon`; Pass 6 remains not started.

## Placeholder Data Audit

Removed or disabled as real state:

- `Acme Commerce` tenant switcher
- `Enterprise plan`
- `58 of 75 employee seats used`
- `12 AI specialists enabled`
- top-navigation notification count `8`
- global search behavior

Remaining values are either authenticated-user data, API data, or clearly disabled/unavailable controls.

## Employee Field Availability

| Field | Availability |
| --- | --- |
| employee name | Returned directly as `user_full_name` |
| email | Not returned by `SupportAgentProfileRead`; now shown as unavailable |
| role | Returned directly as `user_role` |
| primary specialty | Derived from active `queue_memberships` |
| secondary specialties | Derived from active `queue_memberships` |
| fallback specialty | Returned in memberships but not shown on Employees yet |
| skill level | Returned in memberships but not shown on Employees yet |
| availability | Returned directly |
| shift | Timestamp exists, but shift semantics are not modeled; shown as unavailable when absent |
| active conversations | Returned as `active_workload` |
| maximum capacity | Returned as `max_active_assignments` |
| remaining capacity | Not returned by list endpoint; available through per-agent workload endpoint only |

## Queues Page Audit

The Queues page loaded queue workload and then depended on employee memberships for agent counts. Before the fix, the shared employee hook used `/agents`, so membership counts could not be trusted. The page now loads from `/assignments/agents`; if employee data fails, agent counts render `Unavailable` instead of false zeroes while queue workload remains visible.

## Corrected Roadmap State

- Pass 1: complete
- Pass 2: complete
- Pass 3: needs runtime verification
- Pass 4: needs runtime verification after employee endpoint fix
- Pass 5: needs runtime verification after employee endpoint fix
- Pass 6: not started
- Pass 7: not started
- Pass 8: not started
- Pass 9: not started
- Pass 10: not started
- Pass 11: not started
- Pass 12: not started
