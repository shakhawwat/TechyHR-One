# Internal Workflows

Purpose: map required end-to-end flows to implemented components.

Audience: all engineers.

Related documents: [request lifecycle](request-lifecycle.md), [../api/README.md](../api/README.md).

| Flow | Actor | Frontend route/component | API endpoint | Service/model path | Auth and failure behavior |
| --- | --- | --- | --- | --- | --- |
| Staff authentication | Staff | `/login`, `AuthProvider` | `POST /auth/login`, `GET /auth/me` | `AuthService`, `User` | Invalid login `401`; inactive `403`; customer-role access to the internal dashboard is redirected to `/forbidden`. |
| Customer support-request creation | Customer | `/support` | `POST /support/requests`, `GET /orders/verify/public` | `SupportRequestService`, `Customer`, `Ticket`, `Conversation`, `Message`, `AgentRun` | Public endpoint; idempotency key prevents duplicate workflow graph. |
| Customer ticket claim/access | Customer | `/support/claim`, `/support/tickets` | `POST /customer/portal/claims/exchange`, `GET /customer/tickets` | `CustomerPortalClaim`, `Customer`, `Ticket` | Invalid/expired claim denied; token stored separately from staff token. |
| Ticket listing/filtering | Staff | `/dashboard/tickets` | `GET /tickets` | `TicketQueryService`, `Ticket` | Staff only; support agents scoped to assigned tickets. |
| Ticket assignment | Supervisor | Ticket detail/workspace | `/assignments/tickets/{ticket_id}/preview`, `/manual-assign`, `/reassign`, `/unassign` | `AssignmentService`, `TicketAssignment`, `SupportQueue`, `SupportAgentProfile` | Supervisor required for mutations; conflicts return `409`. |
| Conversation message creation | Customer/staff | Shared chat/workspace composer | Customer message endpoints or draft send | `MessageService`, `Message`, `Conversation` | Participant/assignment checks; invalid lifecycle returns business errors. |
| Attachment upload/retrieval | Customer/staff | `ChatComposer`, `AuthenticatedImage` | `POST /storage/upload`, `GET /storage/download/{storage_key}` | `StorageService`, `MessageAttachment` | Authenticated; unauthorized download returns `403`. |
| Internal notes | Staff | Workspace internal note components | `/tickets/{ticket_id}/internal-notes` | `TicketInternalNoteService`, `TicketInternalNote` | Staff only; not exposed to customer portal. |
| Ticket lifecycle changes | Staff/supervisor | Workspace lifecycle controls | `/tickets/{ticket_id}/start-work`, `/resolve`, `/close`, `/transition` | `TicketLifecycleService`, `TicketLifecycleEvent` | Role and assignment checks; invalid transition returns `422`. |
| Response draft creation | Staff | Workspace response composer | `/tickets/{ticket_id}/response-drafts` | `TicketResponseDraftService`, `TicketResponseDraft` | Staff only; validates draft state/version. |
| AI suggestion generation | Staff/supervisor | Workspace AI panel | `GET /tickets/{ticket_id}/workspace`, optional `/ai/tickets/{ticket_id}/process` | `SupportDraftingService`, `AgentRun`, `AgentStep` | Staff read; process endpoint supervisor; fallback if LLM disabled/fails. |
| Approval creation/decision | AI workflow/supervisor | `/dashboard/approvals` | `/approvals`, `/ai/approvals/{id}/approve`, `/reject` | `ApprovalService`, `ApprovalRequest` | Staff read; supervisor decision. |
| Analytics loading | Supervisor/admin | Dashboard analytics pages | `/analytics/*` | `AnalyticsService` | Supervisor required; support-agent hooks must not mount. |
| Evaluation dataset/execution | Administrator frontend | `/dashboard/evaluations` | `/evaluations/datasets`, `/executions` | `EvaluationService`, evaluation models | Backend has authenticated/supervisor mix; frontend gates admin. |
| Same-browser role switching | Staff | Login/logout/AuthProvider | `/auth/login`, `/auth/me` | `User`, React Query cache | New token clears protected cache and routes by confirmed role. |
| Cross-tab staff-session change | Staff | AuthProvider browser listeners | `/auth/me` after token replacement | localStorage session, React Query cache | Shared staff identity policy; storage event clears previous-role cache. |
