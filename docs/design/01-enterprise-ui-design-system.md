# TechyHR One — Enterprise UI/UX Design System
**Status:** Approved design direction, proposed implementation · **Version:** 1.0 · **Date:** 2026-11-04

> **Official design baseline:** **Modern Enterprise Light UI** with selective subtle glass surfaces for AI overlays. TechyHR One must feel like secure, data-rich multinational enterprise software—not a marketing dashboard. This is a design specification; no actual UI code or Figma file is included.

## 1. Design principles and objectives

1. **Clarity before decoration:** high information density, readable tables, consistent labels and controls.
2. **Role-specific workspaces:** HR, payroll, support agents, managers, employees, supervisors and platform operators share one design system, not one crowded screen.
3. **AI-native but unobtrusive:** contextual copilot can assist without blocking workflows or concealing authoritative business state.
4. **Accessible enterprise quality:** keyboard navigation, visible focus, screen readers, semantic components, adequate contrast, reduced motion.
5. **Light-first:** white surfaces and cool neutral canvas; do not use black-dominant layouts or extravagant glassmorphism.
6. **Fast operational tasks:** visible statuses, inline contextual actions, predictable search/filter/bulk actions.
7. **Multitenant trust:** show active enterprise, role, legal entity/context, authorization restrictions and sensitive-data cues.
8. **Responsive design:** desktop-first administrative workspaces and native mobile-first Flutter employee self-service.

## 2. Official design tokens (initial specification)

| Token | Value | Purpose |
|---|---|---|
| `brand.primary` | `#16C2FF` | Official Techy Fellow/TechyHR One accent, controlled selection and branding |
| `color.canvas` | `#F5F8FC` | App background |
| `color.surface` | `#FFFFFF` | Cards, tables, forms and sidebars |
| `color.border` | `#E7EDF5` | Dividers and boundaries |
| `color.text.primary` | `#243447` | Main text |
| `color.text.secondary` | `#596A7E` | Secondary information; validate contrast |
| `color.action` | `#2563EB` | Legible action links/buttons when cyan on white lacks contrast |
| `color.success` | `#16804A` | Positive states |
| `color.warning` | `#B66B08` | Attention states |
| `color.danger` | `#C43131` | Errors/high-risk actions |
| `radius.control` | `8px` | Inputs and buttons |
| `radius.panel` | `12px` | Cards, drawers and overlays |
| `space.base` | `8px` | Spacing rhythm, with 4px microspacing |
| `font.primary` | Inter or Geist with robust multilingual fallbacks | Readable text and numerical tables |

**Token requirements:** AA text contrast for normal and large type, non-color-only status indicators, focus indication, disabled/loading states and color-contrast validation before implementation. The brand cyan is **not** automatically suitable for small white text.

### Typography
- Strong hierarchy: page title, section title, field label, data value and helper text.
- Indicative desktop sizes: page title 24–28px; section 16–20px; body 14–16px; dense table 13–14px, subject to accessibility testing.
- Use tabular numbers for monetary, attendance and KPI values.
- Preserve readable employee names, Bangla and other localized scripts using fallbacks; avoid truncating critical financial values.

## 3. Application shell

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│ TechyHR One │ Tenant switch / Search / Notifications / Help / Account       │
├──────────────────────┬────────────────────────────────────┬─────────────────┤
│ Collapsible sidebar  │ Page title + scope + primary action│ Optional AI     │
│ Dashboard            │ Breadcrumb / filters / saved views │ Copilot drawer  │
│ People / Organization│                                    │                 │
│ Recruitment          │ KPI summary where useful           │ Contextual      │
│ Attendance / Leave   │                                    │ guidance &      │
│ Payroll / Benefits   │ MAIN WORKSPACE                     │ authorized      │
│ Customer Service     │ Tables, cases, calendars, forms    │ actions         │
│ Analytics            │                                    │                 │
│ AI Agent Control     │                                    │                 │
│ Admin / Settings     │                                    │                 │
└──────────────────────┴────────────────────────────────────┴─────────────────┘
```

### Navigation behavior
- Main navigation is permission- and entitlement-aware; hidden options do **not** replace backend authorization.
- Persistent sidebar may collapse to icons; active workspace shows hierarchy and contextual breadcrumbs.
- Cross-domain navigation preserves tenant scope but must not leak restricted HR content into CX surfaces.
- Global search respects domain and field-level authorization, providing scoped results and safe empty states.
- Notification center distinguishes task, approval, service incident, security and agent handover status.
- No more than one primary call-to-action per page region; use consistent confirm/cancel semantics.

## 4. Role-based workspaces and screen specifications

### A. HCM dashboard (HR administrator)
**Layout:** compact KPI strip (headcount, new hires, leave requests, attendance exceptions), approvals inbox, team movement, tasks, workforce trends and context-specific quick actions.

**Core navigation:** People Directory, Organization, Recruiting, Onboarding, Time & Attendance, Shifts, Leave & Absence, Compensation, Payroll, Benefits, Performance, Learning, Employee Relations, Reports.

**Critical design details:** dense virtualized employee tables; saved filters; effective-dated change history; masked restricted fields; authoritative approval states; audit drilldowns. Never present an AI suggestion as a completed HR record change.

### B. Payroll workspace
**Layout:** pay-run status and period selector, validation exceptions, deterministic summary values, reconciliation panel, approval chain, downloadable permitted exports and change history.

**Guardrails:** pay figures use tabular numerals, clear currency/period, locked finalized snapshots, dual control where mandated, irreversible-action confirmation and no hidden action auto-submitted from AI chat.

### C. Customer support / CX workspace
**Recommended operating layout:**
1. **Left:** channels, queue, cases, saved views, assignment and SLA indicators.
2. **Center:** live chat/email/call timeline with message composer and tool actions.
3. **Right:** customer information, verified identity status, order/integration context (if available), open tickets, permitted knowledge and AI suggestions.

**Requirements:** keyboard-friendly queue navigation, precise ticket state, visible customer verification, scoped data access, call controls, transfer state, suggested replies requiring agent review when applicable, and human escalation controls.

### D. AI Agent Control Center
**Panels:** active and historical tasks, routing mode (M1/M2/M3/HUMAN), Master/Executor/Verifier activity, provider/model/version, verified completion rates, tool authorization outcomes, human handovers, escalation queues, cost by tenant and task type.

**Rules:** show token usage and estimated cost when available, separate *planned* from *executed* actions, preserve human-readable audit receipts, use actionable low-cost/accuracy alerts. Human handover state = queued versus accepted versus active versus resolved.

### E. Enterprise settings
Legal entities, SSO/MFA, membership roles, permission policy, AI model/provider allowlist, domain isolation options, integrations, contact-center operating hours, retention, audit and billing. Provide clear destructive-action confirmation and scoped role previews.

### F. Employee Flutter mobile experience
Mobile-first home with today's shift/check-in, leave balance, pending approvals, tasks, payslips, profile, notifications and a compact AI assistant. Use bottom navigation for highest-frequency tasks; preserve touch target sizing and accessible form controls. Do not compress a full desktop payroll administration screen into a phone.

### G. External customer help portal / chat widget
Tenant-brandable support portal with search, knowledge, chat, case status and permitted voice. Customer-facing identity must remain separate from workforce identity. Human support must be accessible without traversing a lengthy AI flow.

### H. Platform super-admin workspace
Tenant registry, provisioning/deployment cells, subscriptions, quota overview, infrastructure health, incident operations and audited privileged access. No unrestricted employee/payroll/customer content in the control-plane view.

## 5. AI interactions and trust UX
- Show whether a response is AI-generated and indicate authoritative source/last updated for retrieved policy knowledge.
- Distinguish **suggestion**, **draft**, **submitted**, **pending approval**, **completed**, **failed** and **human queued**.
- A task can be answered by one, two or three adaptive agents; this routing is internal but can be surfaced transparently in operations UI.
- Keep AI assistant docked/collapsible on desktop and available via a focused screen/bottom sheet in mobile.
- For approved writes, show confirm-and-review UI only when required; preserve user consent where applicable.
- Provide one-click human escalation in customer support and clear confidentiality options for HR.
- Never falsely indicate a human has joined before human acceptance.
- During outage, hide unavailable agent actions and preserve non-AI core workflows.

## 6. Component library specification

| Component | Core variants/behavior |
|---|---|
| AppShell / SideNav / TopNav | Expanded, collapsed, narrow viewport; breadcrumbs and tenant context |
| KPI Card | Value, period, trend, source freshness and accessible status |
| Enterprise DataTable | Sort, filter, pinned columns, resize, virtualize, bulk actions, row permissions |
| FilterBar / SavedView | Search, chips, date periods, advanced filters, reset |
| Forms | Grouped sections, schema validation, errors, autosave only where safe |
| Timeline / ActivityLog | Actor, time, action, state, audit ref |
| ApprovalCard | Risk, reason, difference view, approve/reject permission and confirmation |
| ChatComposer | Attachments, verified customer state, drafts, send state |
| Softphone | Calling, mute, hold, transfer, AI handoff and recording indicator |
| StatusBadge | Text + icon, not color alone |
| AI Copilot Drawer | Context, tools, citations, verified status, human handover |
| Toast / Banner / Dialog | Success, error, pending, destructive confirmation |
| Skeleton / Empty / Error | Loading, no permission, no result, integration unavailable |
| Analytics Chart | Accessible summary/table alternative and correct units |

## 7. Technical frontend implementation proposal
| Area | Preferred choice | Notes |
|---|---|---|
| Enterprise web | React + TypeScript | Modular application, role and domain boundaries |
| Styling | Tailwind CSS + CSS design tokens | Central tokens with theme and accessible variants |
| Components | shadcn/ui + Radix primitives | Custom audited enterprise components |
| Tables | TanStack Table | Server-side filtering, row scopes, optional virtualization |
| Forms | React Hook Form + Zod | Backend remains authoritative for validation |
| Charts | Recharts or Apache ECharts | Accessible alternatives and number formatting |
| Icons | Lucide | Consistent outline set |
| Mobile | Flutter with customized Material 3 | Shared semantic tokens, platform-native patterns |
| Design source | Figma tokens/components | Proposed design workspace; none created yet |

Components and dependencies are choices for implementation review, not claims they are installed.

## 8. Responsive behavior and layout
- **Desktop ≥1280px:** nav + main content + optional contextual right rail.
- **Tablet ~768–1279px:** collapsible navigation; right rail becomes a drawer; tables prioritize essential columns.
- **Mobile <768px:** task-first layouts and stacked controls, with horizontal scrolling for unavoidable dense financial tables; full data remains accessible.
- Mobile client uses native Flutter navigation rather than reproducing web sidebar.
- Respect viewport, safe areas, font scaling, high zoom and localization.

Thresholds are initial targets to validate in usability testing.

## 9. Accessibility and internationalization acceptance
- Aim for WCAG 2.2 AA, validated in development; do not claim certification prematurely.
- Keyboard-only operation and accessible focus for tables, dialogs, chat and phone controls.
- No color-only meaning; readable badges with icon + text.
- Reduce motion, avoid flashing content; offer captions/transcripts for voice where permitted.
- Locale-aware dates, currencies, decimal separators, names and time zones.
- Support long company/entity names and right-to-left layout where required.
- Employee, customer and company information must be masked appropriately in notifications, search and browser tab titles.

## 10. Design quality gates before release
1. Visual consistency with token/theme source of truth and primary brand color `#16C2FF`.
2. Critical workflows completed without AI: attendance, leave, payroll validation and support case handling.
3. No inaccessible contrast, keyboard traps or unreadable table density.
4. Clear differentiation between draft, pending, completed, rejected and AI-proposed operations.
5. Verified enterprise tenant context remains visible and no restricted records leak between HR/CX.
6. Support agent can chat, call and transfer within a usable operational layout.
7. AI handover status accurately distinguishes requested/queued/accepted/active.
8. Loading, empty, network failure, provider downtime and permission-denied states designed.
9. Core screens tested at supported viewport sizes and applicable locales.
10. Usability testing completed with real HR/payroll/support representative scenarios.

## 11. Deliverable sequence
**D0:** sitemap and role/entitlement navigation matrix → **D1:** wireframes for HCM/CX/AI/Employee → **D2:** shared Figma component library and tokens → **D3:** clickable prototypes and usability review → **D4:** React and Flutter component implementations → **D5:** accessible end-to-end workflow tests.

## 12. Explicit design exclusions
Avoid black-dominant themes, oversized KPI cards, blurred-glass tables, excessive gradients, distracting motion, decorative 3D hero art in enterprise workspaces, unreviewed AI auto-actions and default-visible verbose agent traces on routine user screens.

**Owner:** Techy Fellow Limited · **Product:** TechyHR One · **Design decision:** Modern Enterprise Light UI
