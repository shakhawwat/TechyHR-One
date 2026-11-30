# SupportOps AI - Frontend Redesign Plan

This document maps out the redesign implementation roadmap for the SupportOps AI frontend. It respects all hard constraints, ensures no backend APIs or database models are modified, and outlines a structured, safe roll-out plan.

## 1. Redesign Principles
- **Aesthetic Excellence**: Elevate UI with premium, modern styles using dark mode, clean card layouts, HSL color palettes, and Google Fonts typography.
- **Role Awareness**: Deliver dedicated user experiences specifically tailored to Administrator, Supervisor, Agent, and Customer roles.
- **Developer Phrasing Elimination**: Translate technical database concepts and UUIDs into friendly, human-readable operational representations.
- **Zero Backend Modification**: Focus entirely on frontend changes. Handle gaps in backend APIs gracefully rather than inventing mock data or custom logic.

## 2. Frontend-Only Boundaries
- **Do Not Touch**: API contracts, authentication endpoints, route permission validation logic, tenant context headers, database models, ticket lifecycle state machines, assignment logic, queue routing.
- **Safe to Modify**: Layout structure, sidebar links formatting, CSS styles, dialog/drawer overlays, metrics presentation, loading/error states, client-side filtering, client-side list-controls.

## 3. Proposed SupportOps Information Architecture
- **Company**: Overview analytics, queue status summaries, overall SLA indicators, and AI activities.
- **Administrator**: Control plane for team directory, queue configuration, and AI Quality datasets/executions.
- **Supervisor**: Command Center view focusing on pending approvals, SLA warning alerts, unassigned queue loads, and workforce capacity.
- **Support Agent**: Work Inbox with a clean three-pane conversation view (List + selected Conversation + Customer details & Context).
- **Customer**: Clean ticket portal and claim/intake flow with simplified, friendly statuses.

## 4. Company Overview Architecture
- **KPIs**: Active Conversations, Unassigned Open, Awaiting Customer Response, SLA Breach Counts.
- **Drill-downs**:
  - SLA Risks -> Routing & Queues / SLA view.
  - Pending Approvals -> Approvals list.
  - Active Workload -> Workforce Capacity view.

## 5. Administrator Control Plane Architecture
- Focus on configuration and governance controls. Demote the ticket list and active conversations from the administrator's default sidebar navigation to avoid role confusion, but preserve full route authorization to ticket details and conversation workspaces for debugging and audit purposes.
- Keep Team Directory (Agent Profiles), Queues configurations, and the AI Quality (evaluations/datasets).

## 6. Supervisor Command Center Architecture
- Focus on operational intervention.
- Immediate actions for pending approvals and SLA risks.
- Drill-downs to workforce capacity metrics and queues loads.

## 7. Support Agent Workbench Architecture
- Streamline Workspace using a three-pane layout:
  - **Pane 1**: Ticket Inbox List (filtered by priority/SLA status).
  - **Pane 2**: Selected Ticket Conversation Timeline, internal notes list, and response composer.
  - **Pane 3**: Customer Details, order verification details, and AI context recommendations.

## 8. Customer Experience Architecture
- Simple ticket list with friendly category labels.
- Rich intake chat experience with structured forms and confirmation steps.

## 9. Design-System Architecture
- **Layout**: `AppShell`, `ThreePaneLayout`, `SplitView`, `DetailDrawer`.
- **Navigation**: `Sidebar`, `Topbar`, `Breadcrumbs`, `CommandPalette`.
- **Operations**: `MetricCard`, `QueueHealthCard`, `AgentRow`, `CapacityBar`, `SLAIndicator`.
- **Workflow**: `ConversationHistory`, `AISuggestionCard`, `ApprovalDecisionCard`.
- **Feedback**: `Toast`, `LoadingSkeleton`, `ErrorState`, `EmptyState`.

## 10. Search Strategy
- Implement local search debouncing client-side where list data is already fetched.
- If backend supports text-based query params, map it to input fields. Otherwise, document gaps rather than building fake search endpoints.

## 11. Dynamic & Realtime Frontend Strategy
- Maintain SSE stream integration in [use-ticket-events.ts](file:///home/mithon-hossain/projects/supportops-ai/frontend/src/hooks/use-ticket-events.ts) for typing, presence, and message receipts.
- Maintain a 45-second cache/stale time for general operational queries using TanStack Query.

## 12. Drill-Down Strategy
- Make metric cards interactive. Clicking on "SLA Risk" redirects to `/dashboard/sla` or filters the ticket list.

## 13. Progressive-Disclosure Strategy
- Use sliding drawers (`DetailDrawer`) to display secondary metadata (e.g. raw UUIDs, timestamp logs, or JSON trace logs) so primary tables remain clean.

## 14. 10 Implementation Phases
Each phase defines goals, files to modify, reusable components, and definition of done.

### Phase 1: Design System & Application Shell [COMPLETED]
- **Goals**: Create design tokens, layout grids, global colors, and responsive Shell.
- **Likely Files**: `src/app/globals.css`, `src/components/shell/app-shell.tsx`.
- **Definition of Done**: Builds successfully with zero style regressions. [DONE]

### Phase 2: Role-Specific Navigation & Terminology [COMPLETED]
- **Goals**: Apply terminology map, hide forbidden sidebar links for Agent/Supervisor roles.
- **Likely Files**: `src/components/layout/role-aware-sidebar.tsx`, `src/components/layout/top-navigation.tsx`.
- **Definition of Done**: Login as Agent displays only authorized, active sidebar elements. [DONE]

### Phase 3: Company-Wide End-to-End Overview [COMPLETED]
- **Goals**: Redesign overview analytics cards, charts, and distribution metrics.
- **Likely Files**: `src/app/dashboard/page.tsx`, `src/components/charts/analytics-charts.tsx`.
- **Definition of Done**: Clean metrics grid with zero dead controls. [DONE]

### Phase 4: Administrator Control-Plane Home
- **Goals**: Clean up employees list and queue tables for administrators.
- **Likely Files**: `src/app/dashboard/employees/page.tsx`, `src/app/dashboard/queues/page.tsx`.
- **Definition of Done**: Admin page renders agent profiles and configuration settings without exposing UUIDs.

### Phase 5: Supervisor Command Center
- **Goals**: Redesign the operations dashboard, highlighting pending approvals and capacity.
- **Likely Files**: `src/app/dashboard/page.tsx` (for Supervisor view).
- **Definition of Done**: Supervisor landing page displays actionable operational insights first.

### Phase 6: Agent Inbox & Conversation Workspace
- **Goals**: Redesign ticket page into a three-pane inbox workspace.
- **Likely Files**: `src/app/dashboard/tickets/[ticketId]/workspace/page.tsx`, `src/components/chat/*`.
- **Definition of Done**: Agent can view message feed and compose responses side-by-side with customer details.

### Phase 7: Team, Routing & Queues, and Workload Capacity
- **Goals**: Polish capacity bars and employee status rows.
- **Likely Files**: `src/app/dashboard/workforce/page.tsx`, `src/components/ui/capacity-bar.tsx`.
- **Definition of Done**: Workforce view visually presents load distribution clearly.

### Phase 8: Approvals & Service Levels
- **Goals**: Redesign approvals table and SLA warnings.
- **Likely Files**: `src/app/dashboard/approvals/page.tsx`, `src/app/dashboard/sla/page.tsx`.
- **Definition of Done**: SLA warnings and approvals display countdown timers/priority badges instead of raw database IDs.

### Phase 9: AI Safety, Knowledge & Context, and AI Quality
- **Goals**: Redesign memory metrics, guardrail telemetries, and dataset pages.
- **Likely Files**: `src/app/dashboard/safety/page.tsx`, `src/app/dashboard/memory/page.tsx`, `src/app/dashboard/evaluations/*`.
- **Definition of Done**: Safety page reads "AI Guardrails Healthy" instead of just zeros.

### Phase 10: Global Search, Commands, and Accessibility
- **Goals**: Wire command palette hooks, polish keyboard navigation, and perform final QA.
- **Likely Files**: All files, `src/app/layout.tsx`.
- **Definition of Done**: App passes accessibility checks and compiles in production build.

## 15. Dependencies
- Tailwind CSS configuration.
- React Query client cache invalidation behavior.
- Uvicorn backend running during E2E testing.

## 16. Risks
- Route guards breaking during layout changes (mitigated by strict client-side checks in `AuthProvider`).
- Real-time SSE disconnected warnings (mitigated by maintaining the original `useTicketEvents` stream logic).

## 17. Full Redesign Definition of Done
- Zero backend code or migrations modified.
- Zero API response schemas changed.
- App builds cleanly (`npm run build` succeeds).
- All Vitest and Playwright test suites pass.
- Role-isolation is fully maintained and verified.
- The UI contains zero developer terminology or raw UUID exposures.
