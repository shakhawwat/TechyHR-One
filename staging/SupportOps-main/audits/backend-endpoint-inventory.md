# Backend Endpoint Inventory: SupportOps AI

## Summary of Registered Routers & Authorization Requirements

| Router | Method | Path | Required Role / Guard | Description | Current Frontend Caller |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `health` | GET | `/health/live` | Public | Liveness probe | Monitoring |
| `health` | GET | `/health/ready` | Public | Readiness probe | Monitoring / Verification |
| `auth` | POST | `/auth/login` | Public | Staff & Customer login | `LoginPage` (`/login`) |
| `auth` | GET | `/auth/me` | AuthenticatedUser | Fetch current user session | `AuthProvider` |
| `assignments` | GET | `/assignments/agents` | SupervisorUser | List staff profiles | `useAgents` (Employees, Queues, Workforce, Workspace) |
| `assignments` | GET | `/assignments/agents/{id}` | SupervisorUser | Get staff profile detail | `useAgent` |
| `assignments` | POST | `/assignments/agents` | SupervisorUser | Create staff profile | Admin / Supervisor controls |
| `assignments` | GET | `/assignments/queues` | StaffUser | List support queues | `QueuesPage`, `WorkforcePage` |
| `assignments` | GET | `/assignments/tickets/{id}/preview` | StaffUser | Ticket assignment preview | `AgentWorkspacePage` |
| `customer_portal` | POST | `/support/requests` | Public | Submit customer intake request | `SupportPage` (`/support`) |
| `customer_portal` | POST | `/portal/claims/exchange` | Public (Claim Token) | Exchange claim token for portal token | `ClaimPageClient` (`/support/claim`) |
| `customer_portal` | GET | `/customer/tickets/{id}` | Customer | Get customer ticket detail | `CustomerTicketDetailPage` |
| `customer_portal` | GET | `/customer/tickets/{id}/messages` | Customer | Get customer visible messages | `CustomerTicketDetailPage` |
| `customer_portal` | POST | `/customer/tickets/{id}/follow-up` | Customer | Post customer follow-up message | `CustomerTicketDetailPage` |
| `customer_portal` | POST | `/customer/tickets/{id}/feedback` | Customer | Post customer feedback rating | `CustomerTicketDetailPage` |
| `orders` | GET | `/orders/verify/public` | Public | Public order & email verification | `SupportPage` (`/support` chatbot intake) |
| `tickets` | GET | `/tickets` | StaffUser | List tickets with filters & pagination | `TicketsPage` (`/dashboard/tickets`) |
| `tickets` | GET | `/tickets/{id}/workspace` | StaffUser | Get unified ticket workspace | `AgentWorkspacePage` |
| `tickets` | POST | `/tickets/{id}/response-drafts/{draft_id}/send` | StaffUser | Send response draft to customer | `AgentWorkspacePage` |
| `analytics` | GET | `/analytics/overview` | SupervisorUser | Overview analytics | `useDashboardAnalytics` (`/dashboard`) |
| `analytics` | GET | `/analytics/tickets` | SupervisorUser | Ticket metrics | `useDashboardAnalytics` (`/dashboard`) |
| `analytics` | GET | `/analytics/agent-runs` | SupervisorUser | Agent run metrics | `useDashboardAnalytics` (`/dashboard`) |
| `analytics` | GET | `/analytics/approvals` | SupervisorUser | Approval metrics | `ApprovalsPage` (`/dashboard/approvals`) |
| `analytics` | GET | `/analytics/sla` | SupervisorUser | SLA metrics | `SlaPage` (`/dashboard/sla`) |
| `analytics` | GET | `/analytics/queues` | SupervisorUser | Queue metrics | `QueuesPage`, `WorkforcePage` |
| `analytics` | GET | `/analytics/safety` | SupervisorUser | Safety signals | `SafetyPage` (`/dashboard/safety`) |
| `analytics` | GET | `/analytics/memory` | SupervisorUser | Memory metrics | `MemoryPage` (`/dashboard/memory`) |
| `approvals` | GET | `/approvals` | StaffUser | List approvals | `ApprovalsPage` (`/dashboard/approvals`) |
| `approvals` | GET | `/ai/approvals/{id}` | StaffUser | Get approval detail | `ApprovalDetailPage` |
| `approvals` | POST | `/ai/approvals/{id}/approve` | SupervisorUser | Approve recommendation | `ApprovalDetailPage` |
| `approvals` | POST | `/ai/approvals/{id}/reject` | SupervisorUser | Reject recommendation | `ApprovalDetailPage` |
| `realtime` | GET | `/customer/tickets/{id}/events` | Customer | SSE stream for customer | `useTicketEvents` (`scope: customer`) |
| `realtime` | GET | `/staff/tickets/{id}/events` | StaffUser | SSE stream for staff | `useTicketEvents` (`scope: staff`) |
| `realtime` | POST | `/customer/tickets/{id}/presence` | Customer | Update customer presence | `useTicketEvents` |
| `realtime` | POST | `/staff/tickets/{id}/presence` | StaffUser | Update staff presence | `useTicketEvents` |
| `storage` | POST | `/storage/upload` | Staff / Customer | Upload message attachment | `ChatComposer` |
| `storage` | GET | `/storage/download/{key}` | Staff / Customer | Download message attachment | `AuthenticatedImage` / `MessageAttachment` |
