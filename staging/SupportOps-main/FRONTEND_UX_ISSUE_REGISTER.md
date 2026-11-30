# Frontend UX Issue Register

This register details pre-existing, deduplicated user experience issues, misleading controls, developer terminology leaks, and layout problems found in the SupportOps AI frontend.

## Register

### Issue #1: Dead Queue Filter Dropdown on Dashboard
- **Severity**: P1
- **Route**: `/dashboard`
- **File(s)**: [page.tsx](file:///home/mithon-hossain/projects/supportops-ai/frontend/src/app/dashboard/page.tsx#L57)
- **Role(s)**: Administrator, Supervisor
- **Category**: Misleading Control
- **Current Behavior**: A dropdown for selecting queues is displayed next to the page title. However, changing its value does not query the API or filter the displayed analytics cards and charts.
- **User Impact**: Users believe they are filtering dashboard data by queue when it remains company-wide.
- **Recommended Frontend Direction**: Either remove the dropdown until backend supports queue-scoped analytics queries, or make it filter client-side if data is loaded, or clearly disable/label it.
- **Backend Dependency**: No (can be removed frontend-only)
- **Safe for Frontend-Only Redesign**: Yes

---

### Issue #2: Disabled Global Notifications Control
- **Severity**: P2
- **Route**: `/dashboard/*`
- **File(s)**: [top-navigation.tsx](file:///home/mithon-hossain/projects/supportops-ai/frontend/src/components/layout/top-navigation.tsx#L34)
- **Role(s)**: All staff roles
- **Category**: Dead Control
- **Current Behavior**: The bell icon in the top header is permanently disabled. Hovering over it shows a tooltip explaining that notifications are shown inside the workspace.
- **User Impact**: Interactive-looking UI element that does nothing, cluttering the top bar.
- **Recommended Frontend Direction**: Hide the bell icon entirely until a global notification feed API is built, or replace it with a clean status indicator.
- **Backend Dependency**: Yes (needs notifications stream API to be functional)
- **Safe for Frontend-Only Redesign**: Yes (removal is safe)

---

### Issue #3: Proactive Exposure of Future Roadmap Gaps as UI Pills
- **Severity**: P1
- **Route**: `/dashboard`
- **File(s)**: [page.tsx](file:///home/mithon-hossain/projects/supportops-ai/frontend/src/app/dashboard/page.tsx#L108)
- **Role(s)**: Administrator, Supervisor
- **Category**: Misleading Control / Usability
- **Current Behavior**: A dedicated "Data Availability & Metric Roadmap" panel lists metrics that are "Unavailable" or "Roadmap" due to missing APIs (Presence, Feedback, Intent mapping).
- **User Impact**: Makes the product feel unfinished or buggy rather than a professional SaaS dashboard.
- **Recommended Frontend Direction**: Remove the entire "Data Availability & Metric Roadmap" panel. Gaps in APIs should be handled gracefully (e.g., omitting cards or rendering empty states) rather than explaining backend architecture gaps in a panel.
- **Backend Dependency**: No
- **Safe for Frontend-Only Redesign**: Yes

---

### Issue #4: Cluttered Disabled Navigation Links for Support Agents
- **Severity**: P2
- **Route**: `/dashboard/*`
- **File(s)**: [role-aware-sidebar.tsx](file:///home/mithon-hossain/projects/supportops-ai/frontend/src/components/layout/role-aware-sidebar.tsx#L56)
- **Role(s)**: Support Agent
- **Category**: Usability / Clutter
- **Current Behavior**: The "Knowledge" navigation link is visible in the Support Agent sidebar but styled as a disabled "Restricted" element.
- **User Impact**: Agents see links they can never click, creating visual noise in their focused workspace.
- **Recommended Frontend Direction**: Hide menu links entirely if the active role does not have authorization to view them, rather than showing disabled links.
- **Backend Dependency**: No
- **Safe for Frontend-Only Redesign**: Yes

---

### Issue #5: Exposure of Backend Architecture Terminology
- **Severity**: P2
- **Route**: `/dashboard/*`
- **File(s)**: [role-aware-sidebar.tsx](file:///home/mithon-hossain/projects/supportops-ai/frontend/src/components/layout/role-aware-sidebar.tsx#L128)
- **Role(s)**: All staff roles
- **Category**: Terminology Exposure
- **Current Behavior**: The sidebar prints "Single-tenant local workspace" and "SAAS ADMIN CONSOLE". The dashboard metric cards display labels like "Development API data" and "Safely derived value".
- **User Impact**: Distracts from business operations and exposes internal engineering classifications.
- **Recommended Frontend Direction**: Replace with user-friendly labels (e.g., "Default Workspace" and omit technical details/subtitles from metrics).
- **Backend Dependency**: No
- **Safe for Frontend-Only Redesign**: Yes

---

### Issue #6: Exposure of Raw Database IDs and UUIDs
- **Severity**: P1
- **Route**: `/dashboard/tickets`, `/dashboard/approvals`, `/dashboard/evaluations/*`
- **File(s)**: Multiple pages (e.g., `src/components/ui/id-lookup.tsx`)
- **Role(s)**: All roles
- **Category**: Information Hierarchy / Usability
- **Current Behavior**: Raw UUIDs, approval request IDs, and agent run IDs are displayed in the primary columns of tables and page headers.
- **User Impact**: Makes tables hard to read and scan. Users cannot quickly identify cases.
- **Recommended Frontend Direction**: Replace raw UUIDs with short friendly display names or sequence numbers (e.g., Ticket #1234, Approval #89). Expose raw UUIDs only in secondary metadata or copyable info buttons.
- **Backend Dependency**: No
- **Safe for Frontend-Only Redesign**: Yes

---

### Issue #7: Misleading Metric Label for Live Customers Waiting
- **Severity**: P1
- **Route**: `/dashboard`
- **File(s)**: [page.tsx](file:///home/mithon-hossain/projects/supportops-ai/frontend/src/app/dashboard/page.tsx#L84)
- **Role(s)**: Administrator, Supervisor
- **Category**: Incorrect Metric Phrasing
- **Current Behavior**: Dashboard overview labels `tickets.data?.waiting_for_customer` as "Live customers waiting" and gives it a warning tone if > 0.
- **User Impact**: Inverts the operational meaning. In SupportOps, the status `waiting_for_customer` represents tickets where the support agent has responded and is waiting for the customer's reply. The customer is *not* waiting.
- **Recommended Frontend Direction**: Relabel to "Awaiting Customer Response" and tone down the warning color.
- **Backend Dependency**: No
- **Safe for Frontend-Only Redesign**: Yes

---

### Issue #8: Extreme Queue Capacity Load Percentage Presentation
- **Severity**: P1
- **Route**: `/dashboard/queues`
- **File(s)**: [page.tsx](file:///home/mithon-hossain/projects/supportops-ai/frontend/src/app/dashboard/queues/page.tsx#L140)
- **Role(s)**: Administrator, Supervisor
- **Category**: Extreme Value Presentation
- **Current Behavior**: Capacity pressure is printed directly as `load%`, displaying values like `4700%` when a queue is heavily loaded.
- **User Impact**: Visually confusing layout and alarms supervisors unnecessarily.
- **Recommended Frontend Direction**: Use a friendly representation like `47x normal load` instead of raw percentage.
- **Backend Dependency**: No
- **Safe for Frontend-Only Redesign**: Yes

---

### Issue #9: Exposure of Raw/Internal Queue Names
- **Severity**: P1
- **Route**: `/dashboard/queues`, `/dashboard/tickets`
- **File(s)**: [page.tsx](file:///home/mithon-hossain/projects/supportops-ai/frontend/src/app/dashboard/queues/page.tsx#L102)
- **Role(s)**: Administrator, Supervisor
- **Category**: Information Hierarchy / Internal Terminology
- **Current Behavior**: Internal queue database names (e.g. `tenant_queue_billing`) are displayed in cards/tables rather than display names.
- **User Impact**: Exposes backend prefix patterns to business supervisors.
- **Recommended Frontend Direction**: Use the `display_name` field from the API where available, or strip the `tenant_queue_` prefix client-side.
- **Backend Dependency**: No
- **Safe for Frontend-Only Redesign**: Yes
