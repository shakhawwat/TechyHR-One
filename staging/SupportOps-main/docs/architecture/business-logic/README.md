# SupportOps AI — Business Logic Architecture Index

This directory decomposes SupportOps into 18 business-logic architectures. Each document traces the implemented path from **actor → frontend → API → backend service → database tables**, and includes a Mermaid ER diagram using physical table names and source-backed columns.

## Verification contract

- Branch audited: `firebase-auth-frontend`.
- ORM source of truth: `backend/app/models/*`.
- HTTP source of truth: `backend/app/api/v1/*` and existing frontend/API audit documents.
- Shared ORM mixins add `id` to `UUIDPrimaryKeyMixin` models and `created_at` / `updated_at` to `TimestampMixin` models.
- A table is not invented merely to make a diagram look complete.
- Architectures 16–18 explicitly document **current partial boundaries / gaps** where the repository has no first-class persistence model.
- These files describe source-level architecture. A live database introspection should still be used before a production schema handover if the deployed database may differ from the branch migrations.

## 18 architectures

| # | Domain | Current classification | Physical tables represented |
|---:|---|---|---:|
| 01 | [Tenant & Workspace Management](01-tenant-workspace-management.md) | Implemented | 3 |
| 02 | [User & RBAC Management](02-user-rbac-management.md) | Implemented | 4 |
| 03 | [Customer Management](03-customer-management.md) | Implemented | 3 |
| 04 | [Order & Commerce Context](04-order-commerce-context.md) | Implemented | 5 |
| 05 | [Support Intake](05-support-intake.md) | Implemented | 9 |
| 06 | [Ticket Management](06-ticket-management.md) | Implemented | 8 |
| 07 | [Conversation & Messaging](07-conversation-messaging.md) | Implemented | 6 |
| 08 | [Ticket Lifecycle](08-ticket-lifecycle.md) | Implemented | 4 |
| 09 | [Queue Management](09-queue-management.md) | Implemented | 5 |
| 10 | [Workforce & Assignment](10-workforce-assignment.md) | Implemented | 7 |
| 11 | [SLA Management](11-sla-management.md) | Implemented without a dedicated SLA table | 5 |
| 12 | [Knowledge & Memory](12-knowledge-memory.md) | Implemented | 7 |
| 13 | [AI Reasoning & Drafting](13-ai-reasoning-drafting.md) | Implemented / provider quality still evolving | 9 |
| 14 | [Approval & Governance](14-approval-governance.md) | Implemented | 5 |
| 15 | [Evaluation & AI Quality](15-evaluation-ai-quality.md) | Implemented | 7 |
| 16 | [Action Execution](16-action-execution.md) | Partial primitives; no dedicated execution model | 6 supporting tables |
| 17 | [Automation & Rule Engine](17-automation-rule-engine.md) | Rule-like services exist; no generic automation model | 5 supporting tables |
| 18 | [External Integrations](18-external-integrations.md) | Limited current adapters; no integration configuration table | 6 supporting tables |

## How to read each document

Every architecture uses the same review pattern:

1. **Scope and actors** — who uses the domain and why.
2. **Frontend ↔ backend contract** — routes, client calls, routers, authorization and services.
3. **Annotated component diagram** — runtime ownership and read/write direction.
4. **Database inventory** — physical table names and purpose.
5. **Column-level ER diagram** — exact source-backed database fields for the tables shown.
6. **Sequence diagram** — request/decision lifecycle.
7. **Cross-domain dependencies and limitations** — what the domain relies on and what is not implemented.

## Whole-system dependency map

```mermaid
flowchart LR
    D01[01 Tenant] --> D02[02 Users/RBAC]
    D02 --> D03[03 Customers]
    D03 --> D04[04 Orders]
    D03 --> D05[05 Intake]
    D04 --> D05
    D05 --> D06[06 Tickets]
    D06 --> D07[07 Conversation]
    D06 --> D08[08 Lifecycle]
    D06 --> D09[09 Queues]
    D09 --> D10[10 Workforce]
    D06 --> D11[11 SLA]
    D07 --> D12[12 Knowledge/Memory]
    D12 --> D13[13 AI]
    D07 --> D13
    D13 --> D14[14 Approvals]
    D13 --> D15[15 Evaluation]
    D14 --> D16[16 Action Execution]
    D08 --> D17[17 Automation Rules]
    D10 --> D17
    D16 --> D18[18 External Integrations]
```

The design principle is: **identity and tenant context authorize the request; domain services decide; PostgreSQL stores authoritative business state; AI proposes; approval governs privileged outcomes; external execution must remain typed and auditable.**
