# TechyHR One — No-Code Enterprise Integration Hub

**Version:** 1.0 · **Status:** Planned architecture and approved UX requirement

## Product objective

Companies should be able to connect their existing HRMS, payroll, ERP, CRM, e-commerce, identity and communications systems without writing code for **supported** integrations. TechyHR One can operate standalone, connected alongside existing systems, or as part of a controlled migration.

**Primary onboarding workflow:** Select App → Authorize → Choose Data → Preview & Test → Activate.

True one-click setup is not universal. Provider API entitlements, administrator approvals, on-premise network requirements and complex mapping may require guided extra steps. Never claim an unbuilt connector works.

## Simple no-code Integration Hub

1. **Choose app:** catalog organized by HR, payroll, ERP, CRM, commerce, SSO, attendance and communication.
2. **Connect account:** provider-supported OAuth where possible or guided secure service credentials/certificate setup. Store secrets server-side, never in browser/local logs.
3. **Choose data:** supported objects, import/export direction and read-only default; show permissions clearly.
4. **Review mapping:** suggest field matching, entity authority, employee/customer unique IDs, required-field validation and duplicate detection.
5. **Test:** connectivity, permission scope, mapping preview, sample records, rate limits and dry-run reconciliation.
6. **Activate:** choose webhook/event, scheduled or manual sync; show Connected / Syncing / Needs Attention / Disconnected, last success, diagnostics and retry.
7. **Manage:** pause, reauthorize, disconnect, resync and audit history with minimal technical jargon.

Provide advanced options only when required. Custom API/webhook and safe CSV import should be available as guided alternatives.

## Architecture

```mermaid
flowchart TD
  Admin[Company Admin UI] --> Catalog[Connector Catalog]
  Catalog --> Auth[Connection Authorization]
  Auth --> Secrets[Managed Secret References]
  Catalog --> Map[No-Code Field Mapping]
  Map --> Preview[Preview + Test + Reconciliation]
  Preview --> Sync[Sync Orchestrator / Temporal]
  Sync --> Adapter[Provider-Specific Adapter]
  Adapter --> External[Company Existing Application]
  External --> Webhook[Verified Webhooks / Scheduled Pull]
  Webhook --> Events[Event Processing / Deduplication]
  Events --> Domain[Authorized HCM and CX Domain APIs]
  Sync --> Monitor[Health Dashboard / Audit / Retry]
  Domain --> Monitor
```

### Integration service responsibilities

**Connector Registry:** provider capabilities, auth types, schema versions, read/write scopes, vendor API limits and support status.

**Connection Manager:** tenant isolation, account binding, credential references, refresh/revocation, authorization and connection test.

**Mapping Engine:** source-to-canonical mappings, format conversion, reference reconciliation, dry-run, versioned transformations.

**Synchronization Engine:** scheduled/event-driven sync, cursors, checkpoints, idempotency, retries, dead letters, event loop prevention, drift detection and reconciliation.

**Integration Monitoring:** status, safe errors, last run, accepted/rejected/duplicate records, retry controls and operator alerts.

**On-premise Agent (later):** approved outbound-only connector for company-private systems, with restricted permissions, signed distribution and secure updates.

## Target integration families

| Family | Potential systems | Planned purpose |
| --- | --- | --- |
| Identity | Microsoft Entra ID, Okta, OIDC/SAML/SCIM | SSO and provisioning |
| HRMS | Workday, SAP SuccessFactors | Employee and organization sync |
| Payroll | ADP, country-specific providers | Controlled payroll exchange |
| ERP / Accounting | SAP, Oracle, NetSuite, QuickBooks, Xero | Permitted finance reference records |
| CRM | Salesforce, HubSpot | Customer records / service context |
| E-commerce | Shopify, WooCommerce | Authorized order/customer lookup |
| Attendance | Supported terminals/biometric vendor APIs | Attendance events |
| Communication | Email, messaging APIs, SIP/PSTN | Support channels and calling |
| Custom | REST APIs, webhooks, CSV/SFTP | Guided custom integrations |

Vendor names are **candidate targets only**; actual compatibility and rights must be independently verified.

## Source-of-truth model

Each tenant configures authoritative ownership by entity or field.

| Entity | Example authoritative source | TechyHR One use |
| --- | --- | --- |
| Worker / employment | Existing HRMS | Approved sync or later migration |
| Salary and payroll | Existing payroll system | Restricted reference/reconciliation |
| Customer order | E-commerce system | Read permitted order status |
| CX support case | TechyHR One | Own ticket lifecycle |
| Agent execution audit | TechyHR One | Own task receipts and review history |

Bidirectional writeback requires explicit field authority, version/conflict management, approval and loop protection. Never write payroll or bank fields just because a general sync is enabled.

## Conceptual data entities

- IntegrationProvider: supported auth methods, capability catalog and version.
- TenantConnection: tenant, provider, authorization status, scopes, credential reference, health.
- DataMapping: source and target entity/field maps, transformations, mapping version.
- SyncJob: trigger, schedule, cursor, retry budget, status.
- SyncRun: counts, latency, rejected records, reconciliation and errors.
- SyncConflict: record IDs, differing values, resolution owner and status.
- WebhookSubscription: signing/validation configuration and allowed events.
- ConnectionAudit: action, actor, tenant, permission decision and timestamp.

These are proposed models, **not database migrations**.

## Security and operational requirements

- Tenant-scoped least-privilege credentials, encryption and rotation.
- Never expose vendor tokens to LLMs or log them.
- Vendor tools exposed to AI only through typed, authorized backend operations.
- Verify webhook signatures and replay windows; validate schemas and origin assumptions.
- Constrain custom endpoint egress to prevent SSRF and exfiltration.
- Separate connector job execution by tenant limits; rate limit, backoff and safe retry.
- Outbox/inbox deduplication and reliable checkpoints.
- Record audit with safe field classification; honor residency, retention and consent.
- Reevaluate field-level authorization before importing, exporting or modifying data.
- On failure, surface understandable messages and human assistance.

## Priority delivery

**I1:** connector catalog, configuration wizard, connection records, secrets references, safe CSV import and mapping preview.

**I2:** one validated pilot provider connector, webhooks, scheduled sync and reconciliation dashboard.

**I3:** additional enterprise identity, HR, CRM and commerce adapters driven by actual customers.

**I4:** advanced bidirectional synchronization and optional private-network connector after security validation.

**Acceptance tests:** nontechnical admin can configure supported integration with clear consent; preview and test show authoritative ownership, mapping and permission errors; failed/duplicate events recover; cross-tenant data cannot leak; revoking credentials disables integration cleanly.

**Status disclaimer:** this file specifies future behavior. No integrations have been implemented or tested merely by creating this document.
