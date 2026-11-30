# Frontend Role-Route Matrix

This document tracks all frontend routes and defines authorization guards, sidebar navigation visibility, and allowed roles based on current implementation details.

| Route | Source File | Administrator | Supervisor | Support Agent | Customer | Description / Context |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| `/` | `src/app/page.tsx` | Allowed | Allowed | Allowed | Allowed | Root path, handles redirection based on role. |
| `/login` | `src/app/login/page.tsx` | Allowed | Allowed | Allowed | - | Sign-in page for staff roles. |
| `/forbidden` | `src/app/forbidden/page.tsx` | Allowed | Allowed | Allowed | Allowed | Access denied/fallback page. |
| `/support` | `src/app/support/page.tsx` | - | - | - | Allowed | Customer support intake/submission form. |
| `/support/claim` | `src/app/support/claim/page.tsx` | - | - | - | Allowed | Customer portal claim/login page. |
| `/support/tickets` | `src/app/support/tickets/page.tsx` | - | - | - | Allowed | List of tickets submitted by the customer. |
| `/support/tickets/[ticketId]` | `src/app/support/tickets/[ticketId]/page.tsx` | - | - | - | Allowed | Customer conversation portal/view for a single ticket. |
| `/dashboard` | `src/app/dashboard/page.tsx` | **Visible** | **Visible** | Redirects | - | Company Overview for Administrator; Command Center for Supervisor. |
| `/dashboard/tickets` | `src/app/dashboard/tickets/page.tsx` | Allowed | **Visible** | **Visible** | - | Administrator inspection drill-down when manually opened; Team Inbox for supervisors; My Inbox for agents. |
| `/dashboard/tickets/[ticketId]` | `src/app/dashboard/tickets/[ticketId]/page.tsx` | Allowed | Allowed | Allowed | - | Staff view of a single ticket. |
| `/dashboard/tickets/[ticketId]/workspace` | `src/app/dashboard/tickets/[ticketId]/workspace/page.tsx` | Allowed | Allowed | Allowed | - | Agent conversation workspace, response drafting, internal notes. |
| `/dashboard/queues` | `src/app/dashboard/queues/page.tsx` | **Visible** | **Visible** | Redirects | - | Routing & queue management, member agent configs. |
| `/dashboard/employees` | `src/app/dashboard/employees/page.tsx` | **Visible** | **Visible** | Redirects | - | Agent directory, status tracking. |
| `/dashboard/workforce` | `src/app/dashboard/workforce/page.tsx` | Allowed | **Visible** | Redirects | - | Supervisor-primary workforce capacity constraints and load charts. |
| `/dashboard/approvals` | `src/app/dashboard/approvals/page.tsx` | Allowed | **Visible** | Redirects | - | Supervisor-primary pending and historical agent draft response approvals. |
| `/dashboard/approvals/[approvalId]` | `src/app/dashboard/approvals/[approvalId]/page.tsx` | Allowed | **Visible** | Redirects | - | Supervisor-primary detailed approval view with decision buttons. |
| `/dashboard/sla` | `src/app/dashboard/sla/page.tsx` | Allowed | **Visible** | Redirects | - | Supervisor-primary Service Level Agreement breach and warning logs. |
| `/dashboard/safety` | `src/app/dashboard/safety/page.tsx` | **Visible** | Allowed | Redirects | - | Administrator-primary AI safety guardrail telemetry. |
| `/dashboard/memory` | `src/app/dashboard/memory/page.tsx` | **Visible** | **Visible** | Redirects | - | Conversation context analytics; admin aggregate/advanced, supervisor secondary visibility. |
| `/dashboard/evaluations` | `src/app/dashboard/evaluations/page.tsx` | Allowed | Redirects | Redirects | - | Redirects to `/dashboard/evaluations/datasets`. |
| `/dashboard/evaluations/datasets` | `src/app/dashboard/evaluations/datasets/page.tsx` | **Visible** | Redirects | Redirects | - | Evaluation datasets and creation. |
| `/dashboard/evaluations/datasets/[datasetId]` | `src/app/dashboard/evaluations/datasets/[datasetId]/page.tsx` | Allowed | Redirects | Redirects | - | Evaluation dataset details and test cases. |
| `/dashboard/evaluations/executions` | `src/app/dashboard/evaluations/executions/page.tsx` | **Visible** | Redirects | Redirects | - | List of evaluation simulation execution runs. |
| `/dashboard/evaluations/executions/[executionId]` | `src/app/dashboard/evaluations/executions/[executionId]/page.tsx` | Allowed | Redirects | Redirects | - | Execution results, scores, and regressions/differences. |
| `/dashboard/agent-runs` | `src/app/dashboard/agent-runs/page.tsx` | **Visible** | **Visible** | Redirects | - | AI agent workflow runs. (Visible via subpage link / URL). |
| `/dashboard/agent-runs/[agentRunId]` | `src/app/dashboard/agent-runs/[agentRunId]/page.tsx` | Allowed | Allowed | Redirects | - | Agent run detailed steps, timeline, and trace. |

## Phase 4 Page Role-Fit Classification

| Route | Classification |
| :--- | :--- |
| `/dashboard` | Administrator aggregate overview; Supervisor command-center overview; Agent redirects |
| `/dashboard/tickets` | Shared route with role-specific presentation: Administrator aggregate inspection, Supervisor primary operations, Agent primary execution |
| `/dashboard/tickets/[ticketId]` | Shared record detail, allowed by existing authorization |
| `/dashboard/tickets/[ticketId]/workspace` | Agent-primary execution workspace; Supervisor oversight allowed; Administrator broad authorized access only |
| `/dashboard/employees` | Supervisor primary / Administrator secondary team oversight |
| `/dashboard/queues` | Supervisor primary / Administrator secondary routing governance |
| `/dashboard/workforce` | Supervisor primary |
| `/dashboard/approvals` | Supervisor primary |
| `/dashboard/approvals/[approvalId]` | Supervisor primary decision workflow |
| `/dashboard/sla` | Supervisor primary |
| `/dashboard/safety` | Administrator primary |
| `/dashboard/memory` | Agent-primary capability, Supervisor secondary, Administrator aggregate/advanced |
| `/dashboard/evaluations/*` | Administrator primary AI Quality |
| `/dashboard/agent-runs/*` | Administrator primary AI Activity; Supervisor allowed detail for operational context |

### Legend:
- **Visible**: Route is allowed and present in the role's sidebar navigation.
- **Allowed**: Route is allowed but not directly in the sidebar navigation (accessible via URL/links).
- **Redirects**: Router redirects the user to their role landing path (e.g. `/dashboard/tickets` for Support Agent, `/dashboard` for Supervisor).
- **Hidden (Disabled)**: Appears in the sidebar but is styled as a greyed-out restricted link.
- **-**: No access (unauthenticated or redirected to `/forbidden`).
