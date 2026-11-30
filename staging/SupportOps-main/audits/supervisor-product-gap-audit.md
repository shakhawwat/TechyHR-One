# Supervisor Product Gap Audit

## Tenancy Phase T8 Status

Last updated: 2026-08-13.

T8 is the final two-tenant backend security regression, not a feature phase. It
does not start Firebase, frontend work, Groq, or AWS.

Surfaces covered by the new focused suite:

- customers, orders, tickets, ticket lists/by-number/customer filters,
  lifecycle-style ticket mutation, ticket subresources, attachments, and storage
  downloads;
- conversations, messages, realtime presence, and memory endpoints;
- support queues, routing/enqueue, assignment, support-agent profiles, and
  cross-tenant agent assignment attempts;
- AI processing, agent-run direct reads/lists, approval direct reads/actions,
  and approval lists;
- knowledge documents/search using same slugs across tenants;
- notifications and analytics aggregation;
- evaluation datasets, executions, and results;
- simulation runs and reports.

T8 test implementation:

- Added `tests/integration/test_tenant_end_to_end_security_regression.py`.
- The suite creates independent Tenant A and Tenant B fixtures with tenant
  admins, supervisors, agents, customers, orders, tickets, conversations,
  messages, queue/profile resources, knowledge documents, notifications,
  direct agent-run/approval state, evaluation datasets/executions/results, and
  simulation runs.
- Assertions cover cross-tenant direct UUID denial, list/search/filter
  exclusion, create relationship spoofing, mutation denial, tenant-local
  same-name/same-slug resources, aggregate filtering before counts, storage
  path non-disclosure, realtime mutation denial, evaluation/simulation
  ownership, and same-tenant positive reads where needed.

Vulnerabilities found/fixed:

- No additional production cross-tenant vulnerability was reproduced during this
  T8 pass.
- The unresolved evaluation/simulation question was already classified as
  tenant-owned and resolved with schema-backed `tenant_id` ownership in Alembic
  revision `e4f6a7b8c9d0`.

Corrected TENANCY status after T8:

- `TENANCY-001` no tenant/membership model: addressed by T1.
- `TENANCY-002` global staff/admin authorization: addressed for the scoped
  externally reachable tenant-sensitive backend surfaces by T2-T8, pending
  DB-backed final verification.
- `TENANCY-003` global direct UUID access: covered by T1-T8 focused tests,
  pending DB-backed final verification.
- `TENANCY-004` global knowledge/vector retrieval: addressed in T5 and included
  in T8 regression coverage.
- `TENANCY-005` global queue/assignment routing: addressed in T4 and included
  in T8 regression coverage.
- `TENANCY-006` global approvals/AI/storage: addressed in T6 and included in
  T8 regression coverage.
- `TENANCY-007` analytics/realtime/conversation/message/memory/notification
  reporting surfaces: addressed in T7 and included in T8 regression coverage.
- `TENANCY-008` evaluation/simulation global resource ownership: addressed with
  schema-backed tenant ownership and T8 regression coverage.

Validation status:

- `DEBUG=false ruff check .`: passed.
- `DEBUG=false python -m compileall app tests -q`: passed.
- `DEBUG=false alembic heads`: single head `e4f6a7b8c9d0`.
- Focused T8 pytest, combined T1-T8 tenant pytest, full backend pytest, and
  `alembic current` are blocked in this environment because PostgreSQL is
  unreachable (`127.0.0.1:5432 - no response`).

Remaining known tenancy risk:

- Multi-tenancy must not be marked complete until the real PostgreSQL-backed T8
  focused suite, combined tenant suite, full backend suite, and Alembic
  current/head checks pass.

## Tenancy Phase T7 Status

Last updated: 2026-08-13.

T7 implements tenant isolation for the remaining operational/admin API surfaces
that were deferred after T6: conversations, messages, staff realtime/presence,
notifications, analytics/reporting, agent-run evaluations, memory endpoints, and
simulation route role guards. It does not start T8, Firebase, frontend work,
Groq, or AWS.

Implemented:

- Conversation routes validate ownership through
  `Conversation -> Ticket.tenant_id` for direct reads, ticket lists, updates,
  and create prechecks.
- Message routes resolve the active tenant through
  `Message -> Conversation -> Ticket.tenant_id` before read/list/create
  operations and use tenant membership role for support/AI/system sender
  authority.
- Staff realtime event streams, presence, typing, and message receipt routes
  validate `Ticket.tenant_id` before opening subscriptions or mutating state.
- Notification inbox, unread count, read-all, read/acknowledge/dismiss, and
  ticket notification history operations filter by active tenant through owned
  ticket or queue.
- SLA alert scanning now accepts active tenant and filters waiting agent runs
  through `AgentRun -> Ticket.tenant_id`.
- Analytics endpoints now resolve tenant-aware supervisor context and filter
  `Ticket.tenant_id` or equivalent owned parent before aggregate/group/count
  queries.
- Agent-run evaluation APIs validate `AgentRun -> Ticket.tenant_id` before
  reading history/current results or writing human evaluations.
- Memory APIs validate ticket, conversation, or customer tenant ownership
  before invoking summary, context, extraction, invalidation, unresolved, recent
  resolution, and generation-event operations.
- Simulation endpoints now require tenant-aware administrator/supervisor
  membership roles instead of global-only role dependencies.
- Focused T7 regression tests were added for cross-tenant conversation/message
  denial, realtime presence denial, notification inbox isolation, analytics
  tenant aggregation, agent-run evaluation denial, and memory ticket/customer
  denial.

Migration:

- No migration was added.
- Current schema lacks tenant ownership columns for `simulation_runs` and
  evaluation dataset/execution resources. Those resources are not fully
  tenant-owned yet; T8 must decide whether they remain platform-global or get
  schema-backed tenant ownership.

Corrected TENANCY status after T7:

- `TENANCY-001` no tenant/membership model: addressed by T1.
- `TENANCY-002` global staff/admin authorization: partially addressed by T2-T7
  route conversions. Simulation and evaluation global resource semantics still
  need final T8 decision where no tenant column exists.
- `TENANCY-003` global direct UUID access: addressed for T1-T7 scoped
  externally reachable tenant-owned surfaces. Evaluation datasets/executions
  and simulations remain schema risks if they are intended to be tenant-owned.
- `TENANCY-004` global knowledge/vector retrieval: addressed for T5 scope.
- `TENANCY-005` global queue/assignment routing: addressed for T4 scope.
- `TENANCY-006` global approvals/AI/storage: addressed for T6 scope.
- `TENANCY-007` global analytics/realtime/conversation/message/memory/
  notification reporting surfaces: addressed for T7 scoped tenant-owned paths,
  pending DB-backed verification.

Validation status:

- `DEBUG=false ruff check .`: passed.
- `DEBUG=false python -m compileall app tests -q`: passed.
- `DEBUG=false alembic heads`: single head `d3e4f6a7b8c9`.
- PostgreSQL-backed focused T7 tests, relevant regressions, full backend tests,
  and `alembic current` are blocked in this environment because PostgreSQL is
  unreachable (`127.0.0.1:5432 - no response`). `alembic current` was
  interrupted after hanging on the unreachable database.

Still deferred:

- T8 final security regression across all tenancy phases.
- Final product decision/schema work for simulation runs and evaluation
  datasets/executions if those resources must become tenant-owned.

## Tenancy Phase T6 Status

Last updated: 2026-08-13.

T6 implements strict tenant isolation for approval requests/workflows,
AI/agent-run processing, agent-run and approval read/list/action APIs, trace
reads backed by agent runs or tickets, and attachment storage upload/download
authorization. It does not start T7 analytics/evaluation/realtime/
conversation/memory, Firebase, frontend work, Groq, or AWS.

Implemented:

- AI processing routes now resolve tenant-aware supervisor context and pass the
  active tenant into the agent workflow.
- `AgentRunService.create_run()` validates the requested ticket through
  `Ticket.tenant_id` before creating AI state.
- Agent-run direct reads and step reads use tenant-scoped repository helpers.
- Approval direct reads, review detail helpers, approve, and reject operations
  resolve ownership through `ApprovalRequest -> AgentRun -> Ticket.tenant_id`.
- Approval and agent-run list services filter by active tenant before
  pagination and final row materialization.
- Trace endpoints no longer use global direct UUID lookups for runs/tickets;
  they validate the owning ticket/run tenant before returning traces.
- Support-request AI enrichment passes the durable ticket tenant into the
  workflow so downstream AI context is tenant-owned.
- Storage uploads now issue tenant-safe object keys under
  `tenants/{tenant_id}/...`.
- Storage downloads resolve attachment metadata through the owning
  message/conversation/ticket and verify ticket tenant before exposing file
  contents.
- Message attachment creation rejects tenant-prefixed storage keys from another
  tenant, preventing upload-key spoofing across tickets.
- Customer storage access remains constrained to owning-customer,
  customer-visible messages.
- Focused two-tenant coverage was added for cross-tenant approval access and
  action denial, agent-run list isolation, AI processing denial, AI context
  mismatch rejection, same-tenant AI read success, storage download isolation,
  and uploaded-object spoofing rejection.

Migration:

- No migration was added.
- T6 uses existing ownership links: `Ticket.tenant_id`,
  `AgentRun.ticket_id`, `ApprovalRequest.agent_run_id`, and
  message attachment -> message -> conversation -> ticket.

Corrected TENANCY status after T6:

- `TENANCY-001` no tenant/membership model: addressed by T1.
- `TENANCY-002` global staff/admin authorization: partially addressed by T2-T6
  route conversions. Deferred domains still need tenant guards.
- `TENANCY-003` global direct UUID access: partially addressed. Customer,
  order, ticket, queue, agent-profile, assignment, knowledge, approval,
  agent-run, trace, and storage attachment access is now tenant-scoped for the
  completed phase scopes; deferred domains remain open.
- `TENANCY-004` global knowledge/vector retrieval: addressed for T5 scope.
- `TENANCY-005` global queue/assignment routing: addressed for T4 scope.
- `TENANCY-006` global approvals: addressed for T6 approval/AI API scope.

Validation status:

- `DEBUG=false ruff check .`: passed.
- `DEBUG=false python -m compileall app tests -q`: passed.
- `DEBUG=false alembic heads`: single head `d3e4f6a7b8c9`.
- PostgreSQL-backed focused T6 tests, relevant approval/AI/storage regressions,
  full backend tests, and `alembic current` are blocked in this environment
  because PostgreSQL is unreachable (`127.0.0.1:5432 - no response`) and
  compose/podman fails with the host Snap storage mismatch:
  `database static dir ".../snap/code/249/.../libpod" does not match ".../snap/code/253/.../libpod"`.

Still deferred:

- Analytics, evaluation, realtime/conversation/message route isolation, memory,
  simulation, notification list/read isolation, and other reporting/operational
  surfaces belong to T7+.
- Conversation/message routes are not fully tenant-converted in T6; only the
  attachment storage-key ownership guard required for T6 was added.

## Tenancy Phase T5 Status

Last updated: 2026-08-13.

T5 implements strict tenant isolation for knowledge documents, knowledge chunks,
embeddings, vector/hybrid retrieval, policy retrieval, knowledge
ingestion/update/archive/activation, embedding backfill, and RAG knowledge
context reads. It does not start T6 approvals/AI/storage, analytics, Firebase,
frontend work, Groq, or AWS.

Implemented:

- Knowledge API routes now resolve tenant-aware auth context and tenant role
  guards before document or retrieval operations.
- Document create assigns the active tenant server-side.
- Document direct UUID lookups, lists, updates, ingestion, activation, archival,
  search, and embedding backfill validate active tenant ownership.
- Duplicate content checks and slug versioning are tenant-local.
- Same slug/version values are allowed across different tenants.
- Lexical, vector, and hybrid retrieval include the tenant predicate in the SQL
  query before final candidate merging/ranking.
- `KnowledgeRetrievalService.retrieve()` now requires an authoritative tenant
  ID.
- Deterministic agent nodes use `ticket.tenant_id` as the authoritative tenant
  source for AI/RAG knowledge context.
- Focused two-tenant coverage was added for cross-tenant document access,
  search, vector retrieval, policy lookup, mutation denial, same slug across
  tenants, and same-tenant ranking preservation.

Migration:

- Added Alembic revision `d3e4f6a7b8c9`.
- The migration is required because the prior global
  `UNIQUE(slug, version)` constraint prevented tenant-local knowledge document
  versioning.
- Knowledge documents are now unique by `(tenant_id, slug, version)`.

Corrected TENANCY status after T5:

- `TENANCY-001` no tenant/membership model: addressed by T1.
- `TENANCY-002` global staff/admin authorization: partially addressed by T2-T5
  route conversions. Deferred domains still need tenant guards.
- `TENANCY-003` global direct UUID access: partially addressed. Customer,
  order, ticket, queue, agent-profile, assignment, and knowledge direct access
  is now tenant-scoped; deferred domains remain open.
- `TENANCY-004` global knowledge/vector retrieval: addressed for T5 scope.
- `TENANCY-005` global queue/assignment routing: addressed for T4 scope.
- `TENANCY-006` global approvals: still open for T6/later phases.

Validation status:

- `DEBUG=false ruff check .`: passed.
- `DEBUG=false python -m compileall app tests -q`: passed.
- `DEBUG=false alembic heads`: single head `d3e4f6a7b8c9`.
- PostgreSQL-backed focused T5 tests, relevant knowledge/RAG regressions, full
  backend tests, and `alembic current` are blocked in this environment because
  the configured PostgreSQL database is unreachable:
  `127.0.0.1:5432 - no response`.

## Tenancy Phase T4 Status

Last updated: 2026-08-12.

T4 implements strict tenant isolation for support queues, queue entries,
routing, ticket assignment, tenant-local support agent profiles, and assignment
workload/capacity queries. It does not start T5 knowledge/vector isolation,
approvals, analytics, Firebase, frontend work, Groq, or AWS.

Implemented:

- Assignment API routes now resolve tenant-aware auth context and tenant role
  guards before queue/profile/assignment operations.
- Queue list/read/create/update operations are tenant-scoped.
- Support agent profile list/read/create/update operations are tenant-scoped.
- Creating a support agent profile requires the target user to have an active
  staff/supervisor/admin tenant membership in the active tenant.
- Queue membership add/remove operations require both the agent profile and the
  queue to belong to the active tenant.
- Ticket assignment, queue insertion, automatic routing, assign-next,
  reassignment, unassignment, assignment history, queue workload, and agent
  workload operations validate active tenant ownership.
- Candidate-agent queries filter by support agent profile tenant before any
  workload, capacity, skill, or fairness scoring occurs.
- Assignment target validation rejects cross-tenant ticket/queue/profile mixes
  using normal not-found behavior.
- Same-tenant assignment scoring behavior is preserved after tenant
  prefiltering.

Migration:

- Added Alembic revision `c2d3e4f6a7b8`.
- The migration is required because T1 added `tenant_id` but existing global
  uniqueness on `support_queues.name` and `support_agent_profiles.user_id`
  prevented independent tenant-local queues and per-tenant agent profiles.
- Queue names are now unique by `(tenant_id, name)`.
- Support agent profiles are now unique by `(tenant_id, user_id)`.

Corrected TENANCY status after T4:

- `TENANCY-001` no tenant/membership model: addressed by T1.
- `TENANCY-002` global staff/admin authorization: partially addressed by T2,
  T3, and T4 route conversions. Deferred domains still need tenant guards.
- `TENANCY-003` global direct UUID access: partially addressed. Customer,
  order, ticket, queue, agent-profile, and assignment direct access is now
  tenant-scoped; deferred domains remain open.
- `TENANCY-004` global knowledge/vector retrieval: still open for T5.
- `TENANCY-005` global queue/assignment routing: addressed for T4 scope.
- `TENANCY-006` global approvals: still open for later phases.

Validation status:

- `DEBUG=false ruff check .`: passed.
- `DEBUG=false python -m compileall app tests -q`: passed.
- `DEBUG=false alembic heads`: single head `c2d3e4f6a7b8`.
- PostgreSQL-backed focused T4 tests, relevant assignment regressions, full
  backend tests, and `alembic current` are blocked in this environment because
  the configured PostgreSQL database is unreachable and compose/podman fails
  with the host Snap storage mismatch:
  `database static dir ".../snap/code/249/.../libpod" does not match ".../snap/code/253/.../libpod"`.

## Tenancy Phase T3 Status

Last updated: 2026-08-12.

T3 implements tenant isolation for customers, orders, and tickets only. It does
not start T4, Firebase, frontend work, Groq/AWS, queues/routing,
knowledge/vector retrieval, approvals, analytics, or storage hardening.

Implemented:

- Customer, order, and ticket repositories now provide tenant-scoped lookup and
  list helpers for active-tenant access.
- Customer, order, and ticket creation assigns `tenant_id` from the resolved
  active tenant on the server side.
- Client-provided `tenant_id` is ignored/rejected by schema boundaries and is
  never used as the authoritative tenant for these creates.
- Customer, order, and ticket API reads, lists, updates, and ticket lifecycle
  transitions validate active tenant ownership before returning or mutating the
  target resource.
- Ticket list/search/count applies `Ticket.tenant_id == active_tenant.id`.
- Order/customer/ticket relationship checks are tenant-local, preventing a
  tenant A request from creating orders/tickets against tenant B resources.
- Ticket subresources keyed by `ticket_id` now perform a tenant-scoped ticket
  pre-check before existing service logic runs.
- Legacy tenant compatibility remains available through the T2 default context
  and legacy public order verification is constrained to the legacy tenant.

Corrected TENANCY status after T3:

- `TENANCY-001` no tenant/membership model: addressed by T1.
- `TENANCY-002` global staff/admin authorization: partially addressed by T2 and
  by T3 customer/order/ticket route conversion. Other domains still need tenant
  guards.
- `TENANCY-003` global direct UUID access: partially addressed. Customer, order,
  and ticket direct UUID access is tenant-scoped; deferred domains remain open.
- `TENANCY-004` global knowledge/vector retrieval: still open for T4+.
- `TENANCY-005` global queue/assignment routing: still open for T4+.
- `TENANCY-006` global approvals: still open for T4+.

Validation status:

- Touched-file Ruff and compileall checks passed.
- PostgreSQL-backed focused T3 tests could not run in this environment because
  the configured PostgreSQL database is unreachable and compose/podman fails
  before startup with the host Snap storage mismatch:
  `database static dir ".../snap/code/249/.../libpod" does not match ".../snap/code/253/.../libpod"`.
- Run the focused T3 test file and full backend suite locally after repairing
  the container runtime before marking T3 fully verified.

## Tenancy Phase T2 Status

Last updated: 2026-08-12.

T2 introduces tenant-aware auth context only. It does not implement full
tenant resource isolation and does not start T3.

Implemented:

- `AuthContext` resolves authenticated global `User` to a validated active
  `TenantMembership`, active `Tenant`, and tenant-local membership role.
- Active tenant selection accepts `X-Tenant-ID` or `X-Tenant-Slug`; either value
  is trusted only after membership validation.
- No tenant selector defaults to the legacy tenant membership only, preserving
  compatibility with the T1 backfilled workspace.
- Tenant-aware role guards use `TenantMembership.role`, not global `User.role`.
- Inactive membership and inactive tenant states are denied explicitly.
- `/auth/tenant-context` exposes the resolved context for T2 verification.
- Existing token login, `/auth/me`, and legacy `/auth/permissions` behavior are
  preserved.
- Newly created users receive a legacy membership so post-T1 legacy flows can
  resolve the default tenant context.

Still deferred:

- ticket/order/customer/queue/knowledge/approval/storage/analytics filtering;
- tenant-scoped vector retrieval;
- tenant-scoped assignment/routing;
- Firebase;
- frontend tenant switching.

Corrected TENANCY status after T2:

- `TENANCY-001` no tenant/membership model: addressed by T1.
- `TENANCY-002` global staff/admin authorization: partially addressed. T2
  provides membership-based tenant auth context and guards, but existing domain
  APIs still use legacy dependencies until T3.
- `TENANCY-003` global direct UUID access: still open for T3.
- `TENANCY-004` global knowledge/vector retrieval: still open for T3.
- `TENANCY-005` global queue/assignment routing: still open for T3.
- `TENANCY-006` global approvals: still open for T3.

Validation status:

- Static checks for T2 files passed.
- PostgreSQL-backed focused T2 tests are blocked in this environment because
  local PostgreSQL is unreachable and compose/podman reports the host Snap
  storage mismatch. Run focused and full backend suites locally before marking
  T2 fully verified.

## Tenancy Phase T1 Status

Last updated: 2026-08-12.

T1 provides a data-model foundation only; tenant authorization is not yet
enforced.

Implemented:

- `Tenant` exists as the first-class tenant/workspace root with UUID primary
  key, name, unique slug, status, and timestamps.
- `TenantMembership` exists with tenant-local role, active state, and
  `UNIQUE(tenant_id, user_id)`.
- `User` remains the global identity. Legacy `User.role`, password hashes, and
  current authentication behavior are preserved for compatibility.
- The deterministic legacy tenant is:
  - name: `SupportOps Legacy Workspace`;
  - slug: `supportops-legacy`;
  - id: `00000000-0000-0000-0000-000000000001`.
- Existing users are backfilled into active/inactive legacy tenant memberships
  according to their current `users.is_active` state, with `users.role` mapped
  to membership role.
- T1 root entities now have direct non-null tenant ownership:
  - `customers`;
  - `orders`;
  - `tickets`;
  - `support_queues`;
  - `support_agent_profiles`;
  - `knowledge_documents`.

Deferred intentionally:

- leaf/domain-derived tables such as conversations, messages, attachments,
  lifecycle events, response drafts, and internal notes;
- approval requests, agent runs, notifications, evaluation/simulation objects;
- direct duplicate tenant fields on ticket assignments and queue entries;
- tenant-aware API authorization, tenant switching, Firebase, Groq, AWS,
  tenant-scoped knowledge/vector retrieval, tenant-scoped queue routing, and
  tenant-scoped approvals.

Corrected TENANCY status after T1:

- `TENANCY-001` no tenant/membership model: partially addressed. The schema
  foundation now exists, but it is not yet authoritative for authorization.
- `TENANCY-002` global staff/admin authorization: still open. Current runtime
  authorization still uses legacy global `User.role`.
- `TENANCY-003` global direct UUID access: still open. Repository and route
  scoping is a later phase.
- `TENANCY-004` global knowledge/vector retrieval: still open. T1 only adds
  `knowledge_documents.tenant_id`.
- `TENANCY-005` global queue/assignment routing: still open. T1 only adds
  tenant roots to queues and agent profiles.
- `TENANCY-006` global approvals: still open and intentionally deferred.
- Firebase remains blocked until tenant-aware auth context and isolation tests
  are implemented.

Validation status:

- Static checks passed: `DEBUG=false ruff check .`.
- Compile check passed: `DEBUG=false python -m compileall app tests -q`.
- Alembic has a single new head: `b1c2d3e4f6a7`.
- Offline Alembic upgrade/downgrade SQL generation for the T1 revision passed.
- Online PostgreSQL-backed migration/tests are blocked in this environment
  because local compose services cannot start due a host Snap/Podman storage
  mismatch. No destructive database action was taken.
- Recovery hardening: full/integration pytest now verifies the T1 physical
  schema before test setup. If the database is still at the pre-T1 schema, it
  exits with one migration-sync message instead of surfacing hundreds of
  unrelated ORM `UndefinedColumnError` failures. This does not change runtime
  authorization and does not start T2.

## Post-Phase-5 Defect Remediation Status

Last updated: 2026-08-11.

This pass was limited to P1/P2 defect remediation after Phase 5. Phase 6 was
not started.

Corrected status:

- Customer privacy boundary: fixed. Generic `/tickets/...` endpoints are now
  staff operational APIs; customer-safe reads and attachment lists remain under
  `/customer/tickets/...`. Customer callers no longer receive staff-only
  attachment metadata or generic operational ticket fields.
- Ticket creation authority: fixed. Generic `POST /tickets` is staff-only.
  Customers cannot directly set priority, required support role, created-by
  source, or arbitrary order associations through the internal path.
- Intake handoff: fixed. Repeated malformed-email intake can persist a durable
  handoff without falsely verifying the contact email or order ownership. The
  raw invalid contact is preserved as unverified evidence in customer metadata.
- Queue state consistency: fixed. Active assignment and waiting queue ownership
  are mutually exclusive; assignment closes waiting entries; terminal queued
  tickets are cancelled/skipped so stale queue heads do not block valid work.
- Lifecycle idempotency: fixed. Duplicate same-payload resolve returns
  idempotently and does not duplicate resolved lifecycle events or customer
  confirmation prompts.
- Feedback concurrency: fixed defensively. Sequential retries return existing
  feedback, and expected concurrent uniqueness conflicts now roll back and
  return the authoritative existing row instead of surfacing a 500.
- Summary freshness: fixed. Summary source versions no longer use generic
  `Ticket.updated_at`, so summary writes do not self-invalidate. Summary context
  still includes ticket timestamps after explicit awaited reload, preserving the
  earlier MissingGreenlet fix.
- Duplicate summary refresh: reduced. Assignment creates its real joined notice
  inside the assignment transaction and relies on the assignment refresh. A
  customer message that causes a lifecycle transition relies on the lifecycle
  refresh instead of forcing a second message refresh for the same mutation.

Validation in the Codex sandbox:

- `DEBUG=false ruff check .`: passed.
- `DEBUG=false python -m compileall app tests -q`: passed.
- Focused non-DB backend: 65 passed.
- Backend collection: 452 tests collected.
- Alembic heads: single head `de45f6a7b8c9`.
- Frontend focused support/customer portal tests: 2 files passed, 7 tests
  passed.
- Frontend full unit/static/build gates: lint passed with 0 errors and 18
  warnings; typecheck passed; Vitest passed 23 files and 108 tests; production
  build passed with 22 static routes.

Open verification:

- Real PostgreSQL-backed focused integration suites, full backend suite,
  Alembic current/upgrade/current, and live workflow verification remain local
  gates because PostgreSQL-backed commands hang in the Codex sandbox.

Local PostgreSQL follow-up:

- Alembic current/head was verified locally at `de45f6a7b8c9`.
- The focused DB integration group initially exposed two follow-up defects:
  malformed-email handoff used a synthetic reserved-domain email rejected by
  `EmailStr`, and terminal queued-ticket coverage could select older waiting
  rows from the shared canonical queue.
- The handoff path now uses a valid synthetic account email domain while the
  raw malformed contact remains unverified evidence.
- `TicketLifecycleService.resolve()` no longer refreshes the ticket before
  commit, avoiding accidental loss of pending resolution state.
- The terminal queue regression now isolates pre-existing waiting rows before
  creating its stale/valid queue scenario.
- Verified locally:
  - exact failing tests: 2 passed;
  - focused PostgreSQL-backed integration group: 83 passed.

## Gate A and Phase 2 Status - Structured Intake State and Order Recovery

Last updated: 2026-08-10.

Gate A passed against real PostgreSQL after fixing two P1 regressions found during verification: ticket evidence idempotency and stale lifecycle reopen state.

Phase 2 keeps `Ticket.order_id` nullable until deterministic verification succeeds. The authoritative intake scratch state is workflow/conversation metadata, not additional ticket columns.

## Phase 2 Structured Intake State

Authoritative state is returned by `POST /support/intake/evaluate` and persisted on intake message metadata at ticket submission time. It tracks:

- `customer_identity`
- `customer_verification_status`
- `email_validation_status`
- `order_verification_status`
- `alternative_order_evidence`
- `known_fields`
- `missing_fields`
- `verified_fields`
- `unverified_fields`
- `verification_attempts`
- `next_required_action`

Deterministic backend ownership:

- email syntax validation;
- customer lookup by email;
- exact order-number lookup;
- order/customer ownership validation;
- alternative candidate lookup by verified customer plus product/model/date evidence;
- retry/handoff decision.

AI/frontend ownership:

- frontend renders the assistant prompt returned by the backend;
- LLM may phrase future messages, but it must receive explicit state and next action rather than deciding database truth.

## Phase 2 State Transitions

```text
REQUEST_ISSUE_DESCRIPTION
  -> REQUEST_ORDER_ID
  -> REQUEST_EMAIL_AND_PRODUCT
  -> CONFIRM_VERIFIED_ORDER
  -> ticket submission

REQUEST_ORDER_ID
  -> ORDER_ID_UNAVAILABLE
  -> REQUEST_EMAIL_AND_PRODUCT
  -> REQUEST_APPROXIMATE_PURCHASE_DATE
  -> CONFIRM_VERIFIED_ORDER | HUMAN_HANDOFF

REQUEST_EMAIL_AND_PRODUCT
  -> REQUEST_EMAIL_CORRECTION
  -> REQUEST_EMAIL_CORRECTION | HUMAN_HANDOFF
```

Customer-safe failure messages do not disclose whether an account exists. Internal reasons such as `order_number_not_found`, `order_email_mismatch`, `email_not_matched_to_customer`, `multiple_order_candidates`, and `no_order_candidates` remain available for operations/debugging.

## Phase 2 Verification

- PostgreSQL connectivity: `select 1=1`; PostgreSQL 17.10.
- Alembic current/head: `bb23d4e5f6a7 (head)`.
- Part A idempotency verification: no duplicate `(ticket_id, source_message_attachment_id)` rows were present before/after the idempotency constraint; live DB constraint is `UNIQUE (ticket_id, source_message_attachment_id)`.
- Focused Gate A DB suite: 25 passed.
- Full backend suite before Phase 2: 400 passed.
- Expanded Phase 2 support intake matrix: 17 passed.
- Attachment/provenance/customer visibility focused suite: 11 passed.
- Final backend suite after expanded Phase 2 matrix: 412 passed.
- Final frontend suite after Phase 2: lint passed with 0 errors and 18 warnings; typecheck passed; Vitest passed 23 files and 105 tests; build passed with 22 static routes.

This file records the supervisor product-gap audit decisions and the Phase 1 implementation status. Phase 1 intentionally does not implement richer AI conversation recovery, weighted queue scheduling, FCFS/SLA queue ordering, language/product expertise routing, feedback automation, or customer portal redesign.

## Ticket Schema Decisions

| Concept | Decision | Phase 1 Status |
| --- | --- | --- |
| Ticket primary key | Already represented correctly on `tickets.id`. | Existing |
| Human-readable ticket number | Already represented correctly on `tickets.ticket_number`. | Existing |
| Subject/title | Already represented correctly on `tickets.subject`. | Existing |
| Original/full description | Ticket column. Original intake text must not be overwritten by summaries. | Added `tickets.description` |
| Customer-facing summary | Ticket column, distinct from internal summary. | Added `tickets.customer_facing_summary` |
| Internal AI summary | Ticket column, distinct from customer-facing summary and original text. | Added `tickets.internal_ai_summary` |
| Customer FK | Already represented correctly on `tickets.customer_id`. | Existing |
| Conversation FK | Existing related `Conversation.ticket_id`; do not duplicate on ticket. | Existing related model |
| Optional order/transaction relationship | Ticket FK to existing `orders.id`. | Added `tickets.order_id` |
| Category | Already represented on `tickets.category`; still coarse. | Existing |
| Subcategory | Ticket column for later controlled taxonomy. | Added `tickets.subcategory` |
| Required support role | Ticket column for later routing policy output. | Added `tickets.required_support_role` |
| Queue association | Derived from authoritative active `TicketAssignment.queue_id`; do not duplicate. | Existing related model |
| Assignment method | Ticket summary column derived/stamped by `AssignmentService`; history remains authoritative. | Added `tickets.assignment_method` |
| Ticket-level evidence attachments | New related model; references message provenance when applicable. | Added `ticket_attachments` |
| SLA due time | Ticket column for canonical operational deadline. | Added `tickets.sla_due_at` |
| Assigned timestamp | Ticket summary column derived/stamped by `AssignmentService`; assignment history remains authoritative. | Added `tickets.assigned_at` |
| First-response timestamp | Ticket summary column set from first customer-visible human reply. | Added `tickets.first_response_at` |
| Feedback state | Ticket column for workflow state; rating remains in `CustomerFeedback`. | Added `tickets.feedback_state` |
| CSAT score | Keep `CustomerFeedback.rating` authoritative; do not duplicate on ticket in Phase 1. | Existing related model |
| Created-by/source | Ticket column. | Added `tickets.created_by_source` |

## Gaps Addressed In Phase 1

- Generic `PATCH /tickets/{id}` can no longer mutate `Ticket.status`; `TicketUpdate` rejects extra fields and the service does not assign status.
- Status transitions remain centralized in `TicketLifecycleService`.
- Support intake now commits customer request records before optional AI workflow or automatic assignment.
- AI enrichment failure after durable intake is logged and recorded as a staff-only system message on the conversation.
- Automatic assignment no longer uses silent `except Exception: pass`; expected failures are logged and recorded as `automatic_assignment_failed` events, and unexpected failures are logged with failure metadata.
- Ticket foundation columns and a normalized `TicketAttachment` model were added.
- Message attachments continue to work and now create ticket-level evidence rows with message and message-attachment provenance.
- Staff and customer attachment-list endpoints use existing ticket/customer authorization; customer endpoint returns only `customer_visible` evidence.

## Still Open For Later Phases

- Language beyond current queue/specialty metadata, product expertise, and richer permission-sensitive eligibility.
- Alternative order-ID recovery and richer customer email recovery dialogue. Phase 2 implements the first backend-owned recovery path; richer multi-turn UX and broader matching policy can still improve.
- Automated feedback/CSAT prompting and close workflow.
- AI ticket summarization UX and automatic summary refresh policy.
- Customer portal redesign for richer attachment/resolution display.
- Production-grade storage hardening beyond the existing local storage subsystem.

## Phase 3 Queue and Assignment Routing

Last updated: 2026-08-11.

Phase 3 separates three responsibilities while preserving the existing
assignment architecture:

- routing decides the required support role and operational queue from the
  existing escalation queue/classification metadata;
- queue scheduling owns waiting-ticket order through `ticket_queue_entries`;
- agent assignment still uses `ticket_assignments` as the authoritative
  active agent ownership/history record.

Implementation decisions:

- Added `TicketQueueEntry` / `ticket_queue_entries` instead of making
  `TicketAssignment.agent_profile_id` nullable. This keeps assignment history
  semantically clean: a waiting ticket is queued, not assigned to a phantom
  agent.
- `ticket_queue_entries` has a partial unique index for one waiting queue entry
  per ticket.
- Queue draining uses PostgreSQL row locking with `FOR UPDATE SKIP LOCKED`
  when selecting the next waiting ticket.
- Waiting queue order is urgent/high priority first, then SLA risk, then
  queue entry time, then deterministic ticket ID.
- Automatic no-agent/no-capacity outcomes enqueue the ticket and record
  auditable assignment events instead of losing the routing decision.
- Candidate selection uses centralized workload weights instead of raw active
  count only. Waiting-for-customer is low weight, assigned/not-started is
  medium, in-progress is full, and high/urgent plus SLA warning/breach add
  workload.
- Capacity remains a hard automatic-assignment limit; skill cannot bypass it.
- Candidate ordering is role/membership/availability/shift/capacity first,
  then weighted workload, recent-assignment fairness, skill/responsibility,
  remaining capacity, and stable ID tie-break.
- Event metadata includes selected queue, required role, candidate count,
  exclusion summary, selected agent/profile when present, weighted workload,
  capacity, remaining capacity, scheduling reason, and assignment method.

Validation status:

- Static backend checks passed for the changed assignment/API/schema/model
  files.
- `tests/test_assignment_service.py` passed: 32 tests.
- Alembic reports a single head: `cd34e5f6a7b8`.
- DB-backed focused integration was started but could not complete inside the
  sandbox because local PostgreSQL access hung, matching the previously
  documented sandbox-localhost limitation. Run the focused DB command locally
  after `DEBUG=false alembic upgrade head`.

Local PostgreSQL follow-up found and corrected two implementation/test issues:
the no-capacity integration test now isolates canonical queue state before
asserting queue fallback, the urgent-first assign-next test now isolates
canonical queue state before asserting the deterministic selected profile, and
`assign_next_from_queue` now reloads queue entry and assignment records after
commit before API serialization. Static, compileall, and assignment unit tests
pass after the correction; DB-backed focused rerun still needs local PostgreSQL
execution outside the sandbox.

## Phase 4 Ticket Summarization and Human/Customer Context

Last updated: 2026-08-11.

Authoritative responsibility:

- Original customer evidence: `Ticket.description`, customer messages,
  attachments, verified orders, lifecycle events, approvals, and assignment
  history remain authoritative and are never overwritten by generated summary
  text.
- Conversation memory summary: `ConversationSummary` remains the versioned
  conversation-continuity artifact with message-count/current/stale semantics.
- Customer-facing ticket summary: `Ticket.customer_facing_summary` is the
  concise customer-safe understanding of the request.
- Internal operational summary: `Ticket.internal_ai_summary` is the concise
  staff handoff context.

Phase 4 implementation:

- Added `ticket_summary_snapshots` for summary type, version, source version,
  provider/model/prompt version, fallback flag, validation result, generated
  time, and current/stale state.
- Added `TicketSummaryService` to build summaries from structured ticket,
  bounded message, conversation summary, order, assignment, approval, and
  lifecycle context.
- Added deterministic fallback and optional Ollama phrasing path.
- Added backend validation for customer and internal summaries.
- Added non-blocking refresh hooks for ticket create/update, messages,
  assignment changes, and lifecycle transitions.
- Added staff-only manual refresh endpoint
  `POST /tickets/{ticket_id}/summaries/refresh`.
- Customer portal list/detail expose only `customer_facing_summary`.
- Generic ticket reads clear `internal_ai_summary` for customer users.
- Staff workspace receives internal summary and summary freshness metadata.
- Minimal frontend display was added to the staff workspace AI panel and
  customer ticket list/detail views.

Validation status:

- Backend static/compile passed for changed Phase 4 files.
- Focused non-DB backend tests passed: 40 tests.
- Alembic reports single head `de45f6a7b8c9`.
- Focused DB-backed summary test file was added with 18 required cases, but
  the sandbox-localhost PostgreSQL limitation prevented executing it here.
- Local PostgreSQL follow-up found the summary test helper was creating the
  initial customer message under administrator auth; the endpoint correctly
  rejected it with 403. The helper now switches to the owning customer token for
  that message and restores administrator auth afterward.
- Later local PostgreSQL follow-up found two remaining issues: the resolution
  test attempted an invalid direct `open -> resolved` transition, and message
  creation still propagated summary-refresh exceptions. Tests now triage before
  resolving, and `MessageService` logs summary refresh failures without failing
  message creation.
- MissingGreenlet follow-up found `Ticket.updated_at` can be expired after the
  lifecycle flush because the timestamp uses SQLAlchemy `onupdate=func.now()`.
  `TicketSummaryService` now explicitly reloads the authoritative ticket row
  with `populate_existing=True` and awaited `session.refresh()` for every ticket
  column used by summary context construction. Duplicate-refresh audit found a
  single summary refresh call for each lifecycle transition; other refresh hooks
  correspond to separate ticket/message/assignment/manual source-state changes.
- Phase 5 found that feedback was requested immediately when a staff/automation
  actor marked a ticket resolved. Customer confirmation did not exist, resolved
  tickets did not close after feedback, and the customer portal rendered CSAT
  for any resolved ticket. Phase 5 keeps the existing lifecycle statuses and
  makes `Ticket.feedback_state` authoritative: `eligible` asks whether the
  proposed resolution solved the issue, `requested` shows CSAT after customer
  YES, `submitted` records one final `CustomerFeedback`, and `declined` closes
  without a CSAT row. Customer NO returns the ticket to `in_progress` without
  feedback and keeps prior resolution evidence in lifecycle history.
- Frontend typecheck passed.
- Focused frontend tests passed: 3 files, 23 tests.

## Historical Phase 1 Verification

- `DEBUG=false ruff check app tests`: passed.
- `DEBUG=false python -m compileall app tests`: passed.
- `DEBUG=false pytest -q tests/test_ticket_lifecycle.py tests/test_assignment_service.py tests/test_agent_workflow.py tests/test_support_drafting.py tests/test_order_lookup.py tests/test_escalation_routing.py tests/test_sla_alerts.py`: 88 passed.
- `npm run lint`: passed with 0 errors and 19 warnings.
- `npm run typecheck`: passed.
- `npm run test`: 23 files passed, 105 tests passed.
- `npm run build`: passed, 22 static routes generated.

## Historical Blocked Verification

Earlier DB-backed integration was blocked because local PostgreSQL was unavailable. This is superseded by Gate A verification above.
