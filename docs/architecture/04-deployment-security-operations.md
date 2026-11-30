# TechyHR One — Deployment, Security, Voice & Operations Architecture
**Version:** 1.0 · **Status:** Design target; not deployed or certified

## 1. Hybrid delivery model
The platform supports **shared SaaS cells** and **dedicated enterprise cells** from one codebase. A separately secured commercial control plane provisions cells and handles tenant metadata; customer worker, payroll and conversation records stay in assigned data planes.

```mermaid
flowchart TB
   G[Global Control Plane - Tenant Registry/Provisioning/Entitlements]
   DNS[Edge DNS / WAF / Regional Routing]
   S1[Shared SaaS Cell - Region 1]
   S2[Shared SaaS Cell - Region 2]
   D1[Dedicated Enterprise Cell - Region 1]
   S1DB[(Tenant-scoped PG / Objects / Vector / Cache)]
   S2DB[(Tenant-scoped PG / Objects / Vector / Cache)]
   D1DB[(Dedicated PG / Objects / Vector / Cache / Keys)]
   G -.management metadata.-> S1 & S2 & D1
   DNS --> S1 & S2 & D1
   S1 --> S1DB
   S2 --> S2DB
   D1 --> D1DB
```
Data residency must cover primary, backups, analytics, AI prompts and media recordings. Independent billing/control-plane failure must not stop dedicated enterprise HR and CX transactions.

## 2. Shared cell architecture
Gateway/WAF → tenant resolver + identity → business APIs, realtime gateway, AI workers, workflow workers and media control → shared PostgreSQL with tested RLS, object/vectors scoped by tenant, segregated cache and queues. Provide per-tenant throughput and cost quotas and automated noisy-neighbor monitoring.

## 3. Dedicated environment
Separate deployment namespace or cluster/account as contract requires, database, storage, secret/key policy, logs, backup policies, AI/media resource allocation and optional customer-approved private model endpoint. A namespace by itself is not proof of isolation. Dedicated does not imply fully isolated external LLM inference unless explicitly contracted.

## 4. Request security chain
1. Edge throttling, WAF, TLS and denial-of-service controls.
2. SSO or verified customer authentication, MFA where appropriate; trusted session and device metadata.
3. Resolve trusted tenant and user membership.
4. Central policy decision for role, attributes, case scope, legal entity, purpose and target object.
5. Domain API revalidates state changes and segregation of duties.
6. Database policy and service identities add defense in depth.
7. Audit writes a tamper-evident activity record with classification-aware fields.

For a phone caller, caller ID is only a hint. Require alternate identity proof or OTP/verified logged-in channel for private account actions. Sensitive voice biometric matching is not the sole authorization factor.

## 5. Security control matrix
| Attack scenario | Primary controls | Release test |
|---|---|---|
| Tenant A guesses tenant B record ID | API ABAC + DB RLS | Negative tests across endpoints |
| Support user reads HR salary | Domain boundaries + restricted role | Privilege escalation tests |
| Agent invents admin authority | Signed actor context + tool gateway | Prompt attack evaluation |
| Admin edits bank details silently | MFA, dual approval, audit | Change/reconciliation tests |
| Unauthorized recording download | Short-lived signed URLs + object ACL + audit | URL replay tests |
| Lost tenant session | Token revocation, scoped refresh, expiry | Replay and logout tests |
| Integration token leakage | Secret rotation, scope, webhook signature | Credential abuse simulation |
| Ransomware | Immutable/air-gapped backup option and drill | Restore validation |
| Malicious document upload | Malware scan, content isolation | Upload threat tests |
| Compromised workload | Workload identity, network policies, egress restrictions | Lateral-movement tests |

## 6. Data classification and retention
Define public, internal, confidential, financial-restricted and highly sensitive HR classes. Map fields, source purpose, legal basis, resident region, retention and legal hold to classification. Implement access/erasure exports without silently deleting records under retention obligations. Never put production PII into synthetic test fixtures. Encrypt HR documents and recordings at rest with controlled access.

## 7. Telephony infrastructure
- **Browser/app:** WebRTC + LiveKit media infrastructure; authenticate room tokens with tenant and conversation binding.
- **PSTN:** region-appropriate carrier/SIP trunks, DID mapping, inbound IVR, outbound dialing policy and fraud/rate controls.
- **Routing:** queue skill, language, availability, priority, operating hours, overflow and emergency escalation.
- **Transfers:** warm transfer with permitted summary; no exposing previous customers' context.
- **Recording:** informed notice/consent where required, start/stop controls, protected transcript, retention and legal hold.
- **Fraud protection:** premium-number restrictions, anti-toll-fraud limits, anomaly detection and number ownership checks.
- **Fallback:** backup carrier or alternate chat/helpdesk, contact-center continuity when AI is degraded.

## 8. Security operations and audit
Central telemetry platform receives **redacted metadata**, not blanket HR/payroll data. Build a tenant-specific enterprise security console and a platform operations view with no unrestricted employee content. Events include SSO changes, permission grants, cross-scope denials, AI tool invocations, export, recording access, payroll approval, bank-detail changes and break-glass usage.

SOC operations: triage, severity response, on-call, containment, customer notification per legal/contractual rules, forensic preservation, postmortem and remedial action.

## 9. CI/CD, IaC and release safety
- GitHub Actions with least privilege, branch protection, dependency/SAST/SCA/IaC scanning and secret scanning.
- Immutable images, SBOMs, signed provenance, container/image vulnerability control.
- Terraform for cell templates, managed secret store, keys, networks, backup and provisioning.
- Helm/GitOps controlled promotion across dev → QA → staging → production.
- Expand/contract DB migrations and per-cell canary releases.
- Production environment approval gates and rollback instructions.
- Per-tenant feature entitlements without per-customer divergent code forks.

## 10. Reliability, RPO and performance budgets
**Proposed targets—not measured SLAs:** 99.95% availability on critical services, RPO <= 15 minutes, RTO <= 4 hours; chat acknowledgments durable in normal service restarts; AI voice first spoken response latency target around 1.5 seconds under defined tests.

Define service-level indicators separately for HCM API, payroll processing, chat delivery, call setup, media quality, speech turn latency and human transfer. Monitor percentile latency, error rates, queue backlog, concurrent calls, token expenditure, database lag, free capacity and storage health.

## 11. Capacity modeling
Calculate enterprise load using active employees, concurrent sessions, daily time punches, payroll batch size, chat message throughput, call concurrency, call minutes, peak IVR arrivals, transcription throughput, storage and retention. Test noisy-neighbor scenarios in shared cells. For dedicated environments, reserve compute and vendor quotas sized to customer contracts, not headcount alone.

## 12. Backups and recovery
Enable PostgreSQL point-in-time recovery, immutable/isolated encrypted backups and object versioning. Validate restoration with application-level integrity checks and payroll reconciliation. Include vector indexes, secrets/key recovery and external integration config in runbooks. Disaster recovery must not violate residency policy.

## 13. Deployment rollout sequence
1. Local Docker development with synthetic data.
2. Single regional shared staging cell and automated security/isolations tests.
3. Small shared SaaS pilot under controlled data-protection commitments.
4. Dedicated cell reproducibly provisioned from same artifacts; run HA/restore exercises.
5. Telephony regional pilot with approved carrier and recording notices.
6. Multi-region expansion after compliance, cost, capacity and operations validation.

## 14. Production acceptance checklist
- Human identity, SSO/MFA, SCIM and role-scoped permission matrix tested.
- No tenant escape across database, cache, object store, chat, media, RAG and audits.
- Independently assessed critical findings resolved.
- Backups restored; RPO/RTO measured in recovery exercise.
- AI actions independently authorized and regression-evaluated.
- Voice call, recording notice, human handoff, carrier failure tested.
- Financial change controls and audits verified.
- Runbooks, incident ownership and customer communication process staffed.
- Customer pilot completes signed-off end-to-end workflows.

**Compliance note:** NIST/OWASP practices inform engineering; ISO 27001, SOC 2, GDPR compliance or telecom authorization must not be claimed without relevant evidence, legal review and independent assessment.
