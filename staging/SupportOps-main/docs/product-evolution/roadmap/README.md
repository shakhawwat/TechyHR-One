# SupportOps Product Evolution Roadmap

This document is the product and architecture target for SupportOps. It describes what the product should become; it is not a claim that every capability already exists on the current branch. Current branch progress, implementation evidence, and verification status live in [../progress/README.md](../progress/README.md).

## Strategic direction

SupportOps is evolving from ticketing plus chat plus AI drafting into an AI-assisted customer-operations platform centered on one continuous conversation.

The target customer experience is:

```text
Customer Conversation
        ↓
Conversation Orchestrator
        ├── Structured Conversation State
        ├── AI Engine
        ├── Workflow Engine
        ├── Knowledge / Evidence
        ├── Policy Engine
        ├── Action Engine
        ├── External Tools / Connectors
        └── Ownership / Handoff Engine
        ↓
response
OR structured UI
OR action
OR approval
OR human handoff
```

The customer stays in the same conversation. SupportOps must not become merely `ticketing + chat + AI drafts`, and it must not become `frontend -> LLM -> response`. The platform should combine LLM reasoning, deterministic business rules, database state, policies, workflow state, tools/actions, evidence, and structured customer UI.

When a human takes ownership, AI should transition into an internal copilot. It should not compete with the human for customer-facing control.

## Product-first / production-later strategy

Current priority is full product completion before production networking/deployment expansion:

```text
FULL PRODUCT
  -> FULL PRODUCT ACCEPTANCE
  -> FEATURE FREEZE
  -> PRODUCTION READINESS
  -> CONTROLLED PILOT
  -> GENERAL PRODUCTION
```

Future production readiness includes final security hardening, browser/session hardening, CI/CD, staging, observability, backups, disaster recovery, migration validation, load/concurrency testing, failure testing, rate limits, abuse controls, and release/rollback readiness.

Production-later does not mean insecure development now. P0 security bugs, tenant-isolation defects, data-loss risks, data-corruption risks, and correctness bugs discovered during product development must still be repaired immediately.

## Guiding principles

1. **Identity is not authorization.** Firebase proves identity; PostgreSQL tenant membership decides workspace role and permissions.
2. **Tenant-local role is authoritative.** Global `User.role` can remain only as a compatibility field until all operational authorization uses `TenantMembership.role`.
3. **One customer conversation.** Intake, AI help, human handoff, approvals, actions, and follow-up should happen in a continuous customer conversation.
4. **Only one customer-facing owner.** AI and humans must not both act as authoritative customer-facing owners at the same time.
5. **LLMs recommend; deterministic systems decide and execute.** Never allow a model to directly perform refunds, cancellations, replacements, credits, or other external mutations.
6. **Durable customer work cannot depend on AI availability.** Ticket, conversation, messages, and portal claim must be durable before optional AI enrichment/routing.
7. **Tenant behavior must be configurable.** Workspace-specific behavior should be represented in tenant-owned configuration, not Python constants.
8. **Every consequential decision must be auditable.** Preserve policy version, evidence, actor, approval, execution result, lifecycle event, and source.
9. **Side effects should be event-driven.** Notifications, realtime, analytics, SLA, automation, assignment, and AI enrichment should not stay tightly coupled to one request path.
10. **Customer-facing state must be truthful.** Do not fabricate agent identity, wait time, connection state, assignment state, or action completion.
11. **Preserve strong foundations.** Generalize the existing ticket, lifecycle, assignment, approval, memory, evaluation, and realtime architecture instead of rewriting it without a proven reason.

## Existing foundations to preserve

Do **not** rewrite these without a clear defect or architectural reason:

- ticket state machine;
- lifecycle events;
- assignment history;
- queue/waiting model;
- agent capacity concept;
- idempotent intake;
- customer/order verification;
- durable intake before optional AI enrichment;
- `AgentRun` / `AgentStep` trace;
- approval records;
- response draft versioning;
- customer resolution confirmation;
- feedback-to-closure flow;
- conversation memory;
- evaluation architecture;
- SSE/realtime foundation;
- tenant handoff and frontend tenant cache clearing;
- Firebase identity as authentication only;
- PostgreSQL `TenantMembership` as authorization authority.

## Conversation Orchestrator target

The Conversation Orchestrator is a future first-class product component. For each customer turn or trusted system event, it should:

- infer customer intent;
- use already-known state;
- identify missing information;
- retrieve information before asking the customer;
- select tools;
- select policy/workflow;
- decide next action;
- decide whether approval is required;
- decide whether AI or human owns the conversation;
- choose text vs interactive UI;
- preserve evidence and audit trail.

The orchestrator should combine LLM reasoning, deterministic business rules, database state, tools/actions, policies, conversation state, evidence, and structured UI. It does not currently exist as a complete product component.

## Structured Conversation State target

SupportOps should maintain explicit structured state for each ongoing customer conversation. The current `Conversation` and `Message` models should not be replaced hastily; the target state model should be introduced deliberately.

Target state groups:

### Customer

- identity;
- language;
- sentiment;
- preferences.

### Intent

- primary intent;
- confidence;
- urgency.

### Business entities

- order;
- product;
- shipment;
- payment;
- subscription;
- connector-backed objects.

### Workflow

- stage;
- known facts;
- missing facts;
- unresolved questions;
- completed steps;
- next action;
- blockers.

### Decision

- recommendation;
- evidence;
- policy;
- risk;
- confidence;
- approval requirement.

### Ownership

- mode;
- assigned human;
- handoff reason;
- previous owner;
- transition metadata.

## Rich conversation and interactive messaging target

The future customer conversation should support structured customer-facing components, not only plain text. Target message/component kinds include:

- `TEXT`
- `IMAGE`
- `FILE`
- `ORDER_CARD`
- `PRODUCT_CARD`
- `TRACKING_TIMELINE`
- `QUICK_REPLY`
- `FORM`
- `ACTION_CONFIRMATION`
- `REFUND_QUOTE`
- `RETURN_OPTIONS`
- `APPROVAL_STATUS`
- `SYSTEM_EVENT`
- `HANDOFF_EVENT`
- `ACTION_RESULT`

The orchestrator should decide whether to ask the customer in text, retrieve context automatically, render structured UI, trigger approval, hand off to a human, or execute an approved action.

## AI/Human ownership target

Candidate future ownership states:

- `AI_ACTIVE`
- `AI_WAITING_CUSTOMER`
- `AI_PROCESSING`
- `AI_EXECUTING`
- `WAITING_FOR_APPROVAL`
- `HUMAN_REQUESTED`
- `WAITING_FOR_HUMAN`
- `HUMAN_ACTIVE`
- `AI_COPILOT`
- `WAITING_EXTERNAL_SYSTEM`
- `RESOLVED`
- `CLOSED`
- `REOPENED`

Core invariant: there must be only one authoritative customer-facing owner at a time.

When human ownership begins, AI transitions into internal Copilot. Copilot may provide suggested response, context, evidence, policy, recommended action, risk, sentiment, confidence, unresolved questions, and next step. The human chooses send, edit, or ignore.

---

# Phase 1 — Account, Workspace, Employee & Tenant Lifecycle

**Purpose:** finish the foundation for who can access SupportOps, which workspace they belong to, how employees are invited/provisioned/managed, and how tenant-local roles are assigned.

## 1.1 Firebase authentication completion

- [ ] Keep Firebase identity separate from SupportOps authorization.
- [ ] Ensure Firebase ID tokens work anywhere authenticated staff identity is required.
- [ ] Preserve legacy JWT only as a migration/development compatibility path.
- [ ] Harden token refresh, logout, and expired-session handling.
- [ ] Move away from persistent browser bearer-token storage where practical.

## 1.2 Active tenant and role authority

- [x] Use `TenantMembership.role` for staff operational authorization.
- [x] Remove staff operational permission decisions from global `User.role`.
- [x] Preserve customer portal auth separately from staff tenant context.
- [x] Ensure users with multiple tenants can switch active tenant safely.
- [x] Ensure inactive tenant, inactive user, and inactive membership fail closed.

## 1.3 Staff invitation workflow

- [x] Add tenant-scoped staff invitation model.
- [x] Store invited email, tenant, intended role, inviter, status, expiry, and one-time token hash.
- [x] Add invite creation endpoint.
- [x] Add invite listing endpoint.
- [x] Add invite revoke endpoint.
- [x] Add invitation exchange endpoint.
- [x] Enforce verified Firebase email match.
- [x] Prevent cross-tenant invitation use.
- [x] Prevent consumed, expired, and revoked invitation reuse.
- [x] Handle existing SupportOps users joining another tenant.
- [x] Handle first-time SupportOps users safely.
- [x] Create tenant membership in the invited tenant.
- [x] Reactivate inactive membership safely during acceptance.
- [x] Create optional support-agent profile for support-agent invitees.
- [ ] Add invite resend/reissue behavior.
- [ ] Add invitation delivery workflow.
- [ ] Add queue/specialty assignment during or immediately after provisioning.
- [ ] Add capacity/workforce defaults during or immediately after provisioning.

## 1.4 Tenant-aware employee provisioning

- [x] Quarantine direct `/users` provisioning to the explicit legacy compatibility workspace; new tenant staff use invitations.
- [x] Create `TenantMembership` for the intended tenant.
- [x] Keep global user identity separate from tenant-local role.
- [x] Support a single user belonging to multiple tenants with different roles.
- [x] Create optional `SupportAgentProfile` only when needed.
- [ ] Add queue/specialty assignments after provisioning.
- [ ] Ensure inactive tenant/user/membership states fail closed.

## 1.5 Employee management UI

- [ ] Enable `+ Invite employee`.
- [ ] Add invitation form.
- [ ] Show pending/accepted/expired/revoked invitations.
- [ ] Add revoke/resend controls.
- [ ] Enable employee management action.
- [ ] Support activation/deactivation.
- [ ] Support tenant role updates.
- [ ] Support primary/secondary queue responsibilities.
- [ ] Support workload/capacity configuration.

## 1.6 Authentication consistency

- [ ] Unify required and optional authentication resolution.
- [ ] Ensure Firebase-only sessions work everywhere optional auth is used.
- [ ] Centralize authentication resolution instead of duplicating legacy/Firebase logic.
- [ ] Harden browser session handling; migrate away from persistent bearer-token storage where practical.

## 1.7 Workspace owner onboarding

- [ ] Add organization/workspace signup contract.
- [ ] Create tenant + administrator membership transactionally.
- [ ] Add onboarding state/checklist.
- [ ] Configure default queues/policies/SLA templates per workspace.
- [ ] Prevent partial workspace creation on failure.

## 1.8 Customer identity cleanup

- [ ] Stop treating auto-created customer records as password-based accounts.
- [ ] Replace hidden random customer passwords with explicit identity/provider semantics.
- [ ] Preserve claim/magic-link style customer portal access.
- [ ] Optionally support permanent customer account linking later.

---

# Phase 2 — Conversation Orchestrator & Structured Conversation State

**Purpose:** introduce the orchestration layer and durable structured state behind one continuous customer conversation.

- [ ] Add orchestrator decision loop.
- [ ] Track intent, known information, missing information, workflow state, decision state, and ownership state.
- [ ] Read/write state independently of raw message history.
- [ ] Reuse known facts before asking the customer.
- [ ] Retrieve from SupportOps DB/connectors before asking the customer.
- [ ] Preserve malformed/unverified contact evidence without falsely verifying identity.
- [ ] Make intake retries and human handoff idempotent.
- [ ] Keep portal handoff independent from AI/routing completion.
- [ ] Add recovery/reconciliation for post-intake background work lost after process restart.

---

# Phase 3 — Rich Customer Messaging & Interactive Conversation UI

**Purpose:** evolve from text chat toward structured customer interaction.

- [ ] Add typed message/component schema.
- [ ] Add order/product cards.
- [ ] Add tracking timelines.
- [ ] Add quick replies and forms.
- [ ] Add action confirmations, refund quotes, return options, approval status, handoff events, and action-result messages.
- [ ] Add pagination/windowing for customer and staff message lists.
- [ ] Avoid overfetching full message histories for previews.
- [ ] Add robust idempotency for customer follow-up creation, including concurrent retries.
- [ ] Make customer-visible generic message creation publish realtime events consistently.
- [ ] Keep customer portal rendering independent from SSE startup.
- [ ] Distinguish no assignment, assigned/offline, assigned/online, and realtime reconnecting states.
- [ ] Avoid fabricated wait times or fabricated agent assignment.

---

# Phase 4 — AI/Human Ownership, Seamless Handoff & AI Copilot

**Purpose:** make AI-to-human transitions authoritative, customer-safe, and useful to agents.

- [ ] Add ownership state machine.
- [ ] Enforce the one customer-facing owner invariant.
- [ ] Add handoff context containing customer, issue, verified objects, request, known facts, evidence, completed steps, unresolved questions, policy result, escalation reason, recommended next action, sentiment, and confidence.
- [ ] Add AI copilot mode.
- [ ] Add agent controls for send/edit/ignore.
- [ ] Add customer-safe handoff wording.
- [ ] Preserve deterministic fallback behavior when LLM providers fail.

---

# Phase 5 — First-Class Action Execution

**Purpose:** represent business actions as audited, validated, idempotent execution units.

## 5.1 Core action model

- [ ] Add `ActionDefinition`.
- [ ] Add `ActionRequest`.
- [ ] Add `ActionDecision`.
- [ ] Add `ActionExecution`.
- [ ] Add `ActionResult`.
- [ ] Link actions to tenant, ticket, actor, target, source, and evidence.
- [ ] Add action idempotency.
- [ ] Add timestamps for requested/approved/executed/failed/cancelled states.
- [ ] Store external operation IDs and connector results.

## 5.2 Action lifecycle

Recommended lifecycle:

```text
PROPOSED
  -> POLICY_CHECKED
  -> APPROVAL_REQUIRED | READY
  -> APPROVED
  -> EXECUTING
  -> SUCCEEDED | FAILED | CANCELLED
```

- [ ] Validate allowed transitions.
- [ ] Record immutable action lifecycle events.
- [ ] Make retries safe and idempotent.
- [ ] Prevent duplicate external mutations.

## 5.3 Initial action capabilities

- [ ] `refund_order`
- [ ] `cancel_order`
- [ ] `cancel_subscription`
- [ ] `replace_product`
- [ ] `resend_invoice`
- [ ] `apply_credit`
- [ ] `change_plan`
- [ ] `reset_password`
- [ ] `update_shipping_address`
- [ ] `escalate_ticket`

## 5.4 Approval integration

- [ ] Distinguish recommendation approval from action execution.
- [ ] Make approval explicitly reference the action or draft it governs.
- [ ] Introduce explicit `APPROVED_PENDING_ACTION` semantics where appropriate.
- [ ] Never mark external business work complete merely because an approval was granted.

---

# Phase 6 — Policy & Approval Decision Engine

**Purpose:** centralize tenant-configurable policy decisions and approval requirements.

- [ ] Add tenant-scoped `PolicyDefinition`.
- [ ] Add policy versioning.
- [ ] Add status: draft/active/retired.
- [ ] Add priority/order.
- [ ] Add effective date range.
- [ ] Add creator/approver metadata.
- [ ] Add structured conditions and decisions.
- [ ] Preserve policy ID, version, rule identifier, input evidence snapshot, decision, reason codes, evaluated timestamp, and actor/system source.
- [ ] Migrate hard-coded refund thresholds, cancellation eligibility, return/replacement rules, payment issue handling, risk/approval thresholds, routing decisions, SLA selection, queue requirements, and customer-tier handling where appropriate.
- [ ] Keep non-negotiable system invariants in code.

---

# Phase 7 — Dynamic Routing, Workforce, Skills, Queues & SLA

**Purpose:** finish workforce operations as a product, not only assignment mechanics.

- [ ] Tenant administrators can create queues without code changes.
- [ ] Configure business hours/timezone.
- [ ] Configure skills/capabilities.
- [ ] Configure minimum proficiency.
- [ ] Configure capacity.
- [ ] Configure fallback queue.
- [ ] Configure escalation queue.
- [ ] Configure SLA profile.
- [ ] Enable/disable AI auto-assignment.
- [ ] Replace fixed queue-name assumptions with capability records.
- [ ] Support configurable routing inputs: skill match, remaining capacity, workload balance, SLA urgency, responsibility match, and historical performance.
- [ ] Preserve explainable routing reasons.
- [ ] Emit warning/breach events.

---

# Phase 8 — External Connector / Tool Framework

**Purpose:** let SupportOps retrieve and act on external business data safely.

- [ ] Add `Connector`.
- [ ] Add `ConnectorAccount`.
- [ ] Add `ConnectorCapability`.
- [ ] Add `ConnectorCredential`.
- [ ] Add `WebhookSubscription`.
- [ ] Add `SyncCursor`.
- [ ] Add `ExternalObjectMapping`.
- [ ] Support capabilities such as `orders.read`, `orders.cancel`, `refunds.create`, `shipments.read`, `subscriptions.cancel`, `customers.read`, `customers.update`, and `credits.apply`.
- [ ] Add adapter framework for Shopify, WooCommerce, Stripe, HubSpot, Salesforce, and custom REST adapters only after the generic connector contract is stable.

---

# Phase 9 — Domain Events, Transactional Outbox, Automation & Proactive Support

**Purpose:** make automations and post-commit work durable.

- [ ] Add domain event/outbox table.
- [ ] Write domain state and event in the same database transaction.
- [ ] Track processing status.
- [ ] Add retry count/backoff.
- [ ] Preserve last error.
- [ ] Add idempotent consumers.
- [ ] Add tenant-scoped automation definitions.
- [ ] Support `WHEN / IF / THEN` semantics.
- [ ] Version automation definitions.
- [ ] Add enable/disable controls.
- [ ] Add dry-run/preview mode.
- [ ] Add execution history.
- [ ] Add failure/retry handling.

Core events should include ticket creation/status changes, customer messages, agent drafts, assignments, approvals, actions, SLA warnings/breaches, resolution, closure, and feedback.

---

# Phase 10 — Evidence-Grounded AI Safety & Draft/Action Validation

**Purpose:** ensure AI output and action recommendations are grounded in verified evidence.

- [ ] Populate `DraftEvidence` with verified customer, order, policy, payment, shipment, approval, and action facts.
- [ ] Block unsupported execution claims.
- [ ] Preserve evidence references used for every draft.
- [ ] Validate a draft against the exact policy/action state it references.
- [ ] Prevent stale approved evidence from authorizing a newly edited risky response.
- [ ] Record validation decision and reason codes.
- [ ] Ensure AI context builders cannot inject cross-tenant data.
- [ ] Verify generated content remains customer-safe before sending.

---

# Phase 11 — Realtime Agent/Supervisor Operational Experience

**Purpose:** make live operations reliable and transparent.

- [ ] Ticket status changes update workspaces.
- [ ] Assignment changes update workspaces.
- [ ] New messages update workspaces.
- [ ] SLA warnings/breaches update workspaces.
- [ ] Approval created/reviewed events update workspaces.
- [ ] Action started/completed/failed events update workspaces.
- [ ] Customer/agent typing and presence are reliable and truthful.
- [ ] Queue pressure/capacity changes are visible.
- [ ] Add durable replay or recovery semantics beyond ephemeral Redis Pub/Sub.
- [ ] Make the ticket workspace the primary work surface for agents.
- [ ] Add supervisor command center for queue pressure, unassigned work, SLA risk, approval backlog, high-risk actions, staffing/capacity, AI quality/policy blocks, and drill-down.

---

# Phase 12 — Outcome Analytics, Evaluation, Audit & Optimization

**Purpose:** close the loop with measurable quality, outcomes, auditability, and continuous improvement.

- [ ] Link actions to measurable outcomes.
- [ ] Track reopen rate.
- [ ] Track resolution quality.
- [ ] Track customer feedback/CSAT.
- [ ] Track approval acceptance/rejection.
- [ ] Track action success/failure/retry.
- [ ] Track policy decision distribution.
- [ ] Track automation effectiveness.
- [ ] Preserve end-to-end audit trace from customer message to final external action.
- [ ] Feed trustworthy outcomes into evaluation and memory systems.
- [ ] Add product-quality dashboards for private beta.

---

# Requirements carried forward from the earlier roadmap

The old roadmap categories remain preserved in the new sequence:

- Account & Workspace Provisioning -> Phase 1.
- Action Execution Layer -> Phase 5.
- Policy Engine -> Phase 6.
- Dynamic Routing / SLA / Skills -> Phase 7.
- Connector Framework -> Phase 8.
- Domain Events / Automation -> Phase 9.
- Evidence-Aware Draft Safety -> Phase 10.
- Realtime UX -> Phase 11.
- Outcome Analytics / Audit -> Phase 12.

# Recommended delivery order

```text
1. Account, Workspace, Employee & Tenant Lifecycle
2. Conversation Orchestrator & Structured Conversation State
3. Rich Customer Messaging & Interactive Conversation UI
4. AI/Human Ownership, Seamless Handoff & AI Copilot
5. First-Class Action Execution
6. Policy & Approval Decision Engine
7. Dynamic Routing, Workforce, Skills, Queues & SLA
8. External Connector / Tool Framework
9. Domain Events, Transactional Outbox, Automation & Proactive Support
10. Evidence-Grounded AI Safety & Draft/Action Validation
11. Realtime Agent/Supervisor Operational Experience
12. Outcome Analytics, Evaluation, Audit & Optimization
```

Each phase should be implemented on a dedicated feature branch when practical and accepted only after backend tests, frontend tests, tenant-isolation tests, migrations, contract generation where applicable, and end-to-end acceptance checks pass.
