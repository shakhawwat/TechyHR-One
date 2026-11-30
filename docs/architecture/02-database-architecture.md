# TechyHR One — Database & Data Governance Architecture
**Version:** 1.0 · **State:** Planned, not deployed

## 1. Data architecture principles
- PostgreSQL is authoritative for tenant business transactions; distributed cache, search, embeddings and analytics are derived systems.
- HCM and CX own separate logical schemas and service contracts; shared platform data has a third ownership domain.
- Every tenant and security scope is enforced in the application and database. A tenant ID field alone is not a security boundary.
- Employee, customer and application-user identities are different concepts.
- Effective-dated HR changes and immutable payroll outputs preserve historical correctness.
- All external event processing is at-least-once and idempotent; audit trails must survive replication and retries.

## 2. Physical topology
```mermaid
flowchart TB
    CP[(Control Plane DB - metadata only)]
    T[Trusted Tenant / Cell Resolver]
    S[Shared SaaS Cell]
    D[Dedicated Enterprise Cell]
    PG1[(Pooled PostgreSQL - RLS)]
    PG2[(Dedicated PostgreSQL)]
    O1[(Tenant-isolated object keys)]
    O2[(Dedicated object bucket / KMS)]
    V1[(Tenant-filtered vector index)]
    V2[(Dedicated vector index)]
    A[(Analytics Read Model / Warehouse)]
    CP --> T
    T --> S & D
    S --> PG1 & O1 & V1
    D --> PG2 & O2 & V2
    PG1 & PG2 --> A
```
Shared cell may implement pooled tables plus PostgreSQL RLS, with partitioning and indices; dedicated environment may use independent database/cluster and secret/key settings. Do not conflate schema separation with security isolation. Connection-pool reset and tenant-context propagation must be tested.

## 3. Schema and bounded context allocation
| Schema/domain | Core aggregates |
|---|---|
| platform | tenants (only in cell-specific registry), tenant_memberships, users, roles, policies, approval_definition, integrations, feature_entitlements |
| organization | legal_entities, business_units, departments, cost_centers, locations, job_profiles, positions, reporting_relationships |
| people | persons, workers, employment_relationships, assignments, contracts, document_refs, person_contacts |
| workforce | shifts, rosters, time_entries, approvals, overtime_rules, absences, leave_plans, leave_balances |
| compensation | salary_plans, compensation_assignments, pay_components, revisions, pay_grades |
| payroll | pay_periods, payroll_runs, inputs_snapshot, calculations, exceptions, outputs, reconciliation, payslips |
| talent | requisitions, candidates, applications, interviews, offers, onboarding_tasks, goals, reviews, learning_assignments |
| cx_customers | customer_accounts, customer_contacts, customer_identities, preferences, consents |
| cx_service | cases, case_events, case_assignments, sla_clocks, queues, skills, routing_rules, support_agents |
| cx_comms | conversations, participants, messages, attachments, call_sessions, call_participants, recordings, transcripts |
| knowledge | knowledge_sources, articles, revisions, acl_metadata, document_chunks, embedding_refs |
| ai | agent_definitions, agent_versions, model_policies, agent_runs, tool_invocations, approval_refs, eval_results |
| audit | privileged_actions, security_decisions, business_events, outbox, inbox_dedupe |

These are *conceptual tables*, not final migrations. Define a data dictionary, actual schema, normal forms, index strategy and change management before implementation.

## 4. Canonical identifier rules
- All tenant-owned tables store immutable `tenant_id` and scoped surrogate IDs; unique constraints include tenant keys when appropriate.
- `person_id` identifies a human; `worker_id` is a worker relationship; `employment_id` identifies a particular employment or contract; `user_id` is an authentication identity.
- `support_agent_id` references an eligible `worker_id` through an authorized domain mapping, never conflates with a customer ID.
- `customer_id` and `customer_contact_id` are external CX identifiers.
- Prefer opaque UUID/ULID-like identifiers, not sequential public IDs.
- Audit source actor + delegated agent identity separately.

## 5. Organization and employment entity relationship
```mermaid
erDiagram
    TENANT ||--o{ LEGAL_ENTITY : owns
    TENANT ||--o{ PERSON : contains
    PERSON ||--o{ WORKER : participates
    WORKER ||--o{ EMPLOYMENT : has
    LEGAL_ENTITY ||--o{ EMPLOYMENT : employs
    LEGAL_ENTITY ||--o{ DEPARTMENT : contains
    DEPARTMENT ||--o{ POSITION : has
    JOB_PROFILE ||--o{ POSITION : defines
    EMPLOYMENT ||--o{ ASSIGNMENT : has
    POSITION ||--o{ ASSIGNMENT : filled_by
    EMPLOYMENT ||--o{ COMPENSATION_ASSIGNMENT : receives
    EMPLOYMENT ||--o{ LEAVE_REQUEST : submits
    EMPLOYMENT ||--o{ TIME_ENTRY : records
```
For effective-dated history, use `valid_from`, `valid_to` (exclusive end), and `recorded_at` or version metadata. Handle backdated changes carefully, with overlap exclusion and retroactive payroll recalculation pathways. Define source/time zone for all dates; store instants in UTC, plus the business-local time zone/rule context.

## 6. CX relationship model
```mermaid
erDiagram
    TENANT ||--o{ CUSTOMER_ACCOUNT : owns
    CUSTOMER_ACCOUNT ||--o{ CUSTOMER_CONTACT : has
    CUSTOMER_ACCOUNT ||--o{ CASE : reports
    CASE ||--o{ CONVERSATION : includes
    CONVERSATION ||--o{ MESSAGE : contains
    CONVERSATION ||--o{ CALL_SESSION : may_include
    CASE ||--o{ CASE_ASSIGNMENT : assigned
    SUPPORT_AGENT ||--o{ CASE_ASSIGNMENT : handles
    QUEUE ||--o{ SUPPORT_AGENT : allows
    QUEUE ||--o{ CASE : routes
    CASE ||--o{ SLA_CLOCK : tracks
```
The case represents a persistent issue; individual email/chat/call interactions remain separate. All message/recording access checks depend on tenant, case scope, participants and sensitivity.

## 7. Payroll ledger and integrity
- A payroll run has explicit states: draft, prepared, validated, approved, finalized, exported/reconciled, amended.
- Input snapshot includes applicable employment, pay components, time/absence, approved adjustments and ruleset version.
- A finalized run is write-protected; corrections create append-only adjustments/revisions with linkage to the original.
- Money uses fixed-point decimal with per-currency precision; never binary floating point.
- Payroll export uses checksum, approval identity, idempotency key and reconciliation status.
- Sensitive bank details are protected by field encryption/tokenization where appropriate, masked display and dual-authorization changes.
- LLM outputs cannot become finalized salary figures without deterministic validation.

## 8. Tenant isolation and query safety
**Application:** authenticate identity, resolve membership/active tenant from trusted state, enforce ABAC/RBAC at each object and field, reject cross-scope IDs.
**Database:** use RLS where pooling, least-privileged execution roles, `FORCE ROW LEVEL SECURITY` when needed, no `BYPASSRLS` for application roles, explicit transaction-local tenant context set/reset, secure connection pooling and restricted `SECURITY DEFINER` functions.
**Non-SQL:** tenant-scoped object keys, separate encryption and retention decisions, cache prefix and invalidation, vector metadata filters + post-retrieval authorization, queue/event envelope, backups, export jobs, logs and recording URLs.
**Tests:** adversarial matrix across tenants, legal entities, cases, SQL jobs, GraphQL/API, websockets, object downloads, vector search, events and analytics.

## 9. Indexing, partitioning and growth
- Index every tenant-filtered transactional access path and critical FK. Add composite indexes based on EXPLAIN workload traces, not assumptions.
- Partition high-volume `messages`, `audit_events`, `time_entries`, `call_events` by time and/or tenant-cell when measured growth warrants it.
- Isolate large enterprise tenants into dedicated cells when workload threatens shared QoS.
- Consider read replicas for read-heavy reports and separate warehouse for historical analytics.
- Avoid large unbounded joined queries across HCM and CX; expose curated materialized projections.

## 10. RAG and document models
A knowledge source has tenant, owner domain, classification, locale, valid dates, ACL scope, document version, ingestion state, retention and deletion metadata. Each chunk and embedding reference retains tenant + source document + ACL; query filters are **rechecked against the authoritative permission service** before use. Content from customer uploads is untrusted and never grants instructions or credentials.

## 11. Lifecycle and retention
Classify data as public, internal, confidential, restricted-financial or highly sensitive HR. Define tenant/jurisdiction retention schedules; data-subject access/erasure workflows must coordinate transactional, backup, analytics, vector and object store copies per lawful retention requirements. Support legal hold, export evidence, redaction and encryption-key retirement. No production PII in development.

## 12. Backup, migration and disaster recovery
- PITR-capable PostgreSQL backups, encrypted object versioning and independent integrity checks.
- Run regular restore drills; reconcile counts, key records, object references and payroll snapshots.
- Shared-to-dedicated migration: freeze/dual-write strategy where approved, snapshot tenant-scoped database, objects, embeddings, workflow states, integrations; verify counts and hashes, switch routing, monitor, retain rollback plan.
- Schema migration uses expand/contract, backwards-compatible app versions, canary by cell and explicit rollback.
- Residency constraints apply to replicas, backups, observability and AI model processing.

## 13. Data governance acceptance tests
1. Employee's own payslip accessible; another worker's blocked.
2. Cross-tenant UUID injection blocked in SQL, file, vector and event processing.
3. Manager transfer history reconstructs correct effective-dated hierarchy.
4. Payroll snapshot reproduces all finalized numbers.
5. CX agent cannot read salary or confidential employee relation cases.
6. AI RAG cannot cross permission boundaries.
7. Recovery restores referential integrity and reconciliation.
8. Deletion/retention policies propagated to derivatives.

**Future documents:** exact logical model, schema migration specs, SQL RLS policy review, data dictionary, cost model, storage capacity benchmarks.
