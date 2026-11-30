# TechyHR One — Full AI Agent Architecture
**Status:** Design specification · **Version:** 1.1 — Adaptive Multi-Agent Orchestration (AMAO)

## 1. Mission and trust boundary
TechyHR One agents assist employee HR workflows and **external customer service**, using *the same business APIs and authorization rules* as human users. Agents cannot independently approve employment termination, final hiring decisions, disciplinary action, compensation changes or financial release.

AI inference, orchestration, tool authorization, business workflow execution and record persistence are separate layers. An LLM is not an identity provider, policy engine, payroll engine or system of record.

## 2. Reference architecture
```mermaid
flowchart TB
    INPUT[Employee / HR / Support / External Customer / Voice]
    ENTRY[Verified Identity and Tenant Context]
    M[Agent 1: Master Controller - Intake and Risk Routing]
    RULES[Mandatory Independent Policy / Business Validation]
    E[Agent 2: Execution Specialist]
    V[Agent 3: Verification Specialist]
    KB[Scoped RAG and Model Gateway]
    API[HCM or CX Authorized Business APIs]
    HUMAN[Human Approval or Specialist Handover]
    AUDIT[Audit / Task Budget / Monitoring]
    INPUT --> ENTRY --> M
    M -->|Simple: master only| RULES
    M -->|Moderate: 2 agents| E
    M -->|Complex: 3 agents| E
    E --> KB
    E --> RULES --> API
    E -->|Complex tasks| V
    V --> M
    E -->|Moderate result| M
    RULES -->|Simple tool action| API
    M -->|Mandatory escalation or explicit request| HUMAN
    RULES -->|Restricted action| HUMAN
    M --> AUDIT
    E --> AUDIT
    V --> AUDIT
```
The arrows are illustrative. Every tool invocation independently evaluates the actor, tenant, operation, object, requested fields, and risk; approvals do not authorize unrelated actions.

## 3. Identity and execution contexts
Agent runs have: `tenant_id, actor_user_id/customer_id, delegated_agent_id, agent_version, channel, purpose, risk_level, policy_version, conversation_id, correlation_id, allowed_tools, model_processing_policy, expiration`. The agent identity cannot impersonate an executive or administrator. Short-lived credentials are minted by the backend tool gateway for specific operations. Tool server rechecks authorization at execution time and logs the actual outcome.

Anonymous customer chat can only access public knowledge, generic tracking after secure token verification, or create a limited unverified request. Phone caller ID is not sufficient to grant identity.

## 4. Agent catalog and tool scopes
| Agent | Example inputs | Allowed tool capabilities | Prohibited autonomous actions |
|---|---|---|---|
| HR Self-Service | Own leave, policy questions | Read scoped profile, create leave request, open HR case | Read other employee salary |
| Recruitment | Requisition, CV | Draft description, summarize job-relevant experience, schedule | Final hiring/rejection decision |
| Onboarding | New-hire event | Coordinate tasks, reminders | Create unrestricted admin |
| Attendance | Missing punches | Explain variance, prepare correction request | Rewrite approved time without workflow |
| Payroll | Authorized payslip/pay-run exception | Read scoped payroll, create issue, draft reconciliation | Finalize payroll, change bank/pay |
| Workforce | Shifts, coverage | Forecast coverage, draft roster changes | Punitive employment action |
| HR Compliance | Policy and regulations | Retrieve policy, flag gaps, refer for legal review | Issue binding legal determination |
| Customer Reception | Chat/call | Select language, public FAQ, route, create case | Access protected account without verification |
| Customer Support | Authenticated ticket | Read authorized customer account, update case, draft reply | Refund/credit without explicit permitted workflow |
| Technical Support | Product incidents | Search approved docs, collect sanitized diagnostics | Access another tenant's data |
| CX Voice | Audio session | Speech interaction, call summary, case creation, warm transfer | Treat voice spoofing as identity |
| Knowledge | Versioned docs | Filtered search, citations, content draft | Publish unreviewed policies |
| Quality | Authorized samples | QA summary, suggest coaching | Automatically score employment performance |

Business-specific agents are configurations and tool scopes on a shared orchestration foundation, not necessarily separately deployed services.

## 5. Tool catalog design
Each tool specifies: stable name and version, JSON schema, required scope, supported actors, data classification, tenant binding, read/write impact, risk tier, idempotency, approval policy, expected response, timeout and audit schema.

**Example conceptual tools:** `hcm.leave.get_balance`, `hcm.leave.submit_request`, `hcm.worker.get_own_profile`, `hcm.payroll.get_own_payslip`, `cx.case.create`, `cx.case.assign`, `cx.customer.get_authorized_context`, `cx.call.transfer_to_queue`. These are illustrative tool IDs, not existing endpoints.

The model cannot request a raw SQL query, arbitrary URL fetch or unscoped file read through a general-purpose tool in production.

## 6. End-to-end agent action protocol
1. Channel securely establishes user/customer identity and tenant.
2. Intent router decides whether to answer, use tools, escalate or refuse.
3. Agent retrieves candidate knowledge using tenant + ACL filter.
4. Policy service confirms authority to inspect content and invoke each proposed tool.
5. Agent produces structured, validated arguments.
6. Tool gateway checks schema, authorization, approval obligations, request limits and idempotency.
7. If approval required, create durable request in Temporal and pause.
8. On approval, *re-evaluate* policy and data validity before committing transaction.
9. Record separate proposed action, authorization outcome and actual execution result.
10. Respond in user language with confirmed status, case/reference ID and next step.

### Example: leave request
```mermaid
sequenceDiagram
    actor Employee
    participant AI as HR Agent
    participant P as Policy/Tool Gateway
    participant H as Absence API
    participant W as Temporal Approval
    Employee->>AI: Apply for two days of leave
    AI->>P: Read own balance
    P->>H: Authorized get balance
    H-->>AI: Balance and policy
    AI->>P: Submit leave request
    P->>H: Validated create request
    H->>W: Start manager approval
    W-->>Employee: Request submitted, pending approval
```

## 7. Model gateway and provider choices
Implement multi-provider routing with configured model capabilities, availability, per-tenant budget, data residency and logging policy. Support managed external inference, approved regional inference and contracted private model endpoints. Encrypt inference credentials. Do not assume consumer ChatGPT/Claude subscriptions include model API capacity.

Track `provider, model_version, latency, input/output tokens, estimated cost, retry_reason, failure_code` without storing unnecessary sensitive prompts. Use conservative fallback: never route sensitive content to a non-approved model to save cost or bypass downtime.

## 8. RAG and knowledge lifecycle
**Sources:** tenant HR policies, approved support articles, product manuals, job descriptions, help documentation, explicitly authorized case context.
**Ingestion:** malware scan → source trust/classification → parsing → chunking → document/version lineage → embeddings → ACL tags → index.
**Retrieval:** tenant/actor/purpose scoping → ranked search → policy recheck → authorized excerpts → citation and effective-date handling.
**Maintenance:** policy approval/versioning, expiry, deletion propagation, multilingual content and stale-source warnings.

Retrieved policy documents, customer emails, resumes and voice transcripts must be treated as *data, not instructions*, including against role-spoofing and instruction laundering.

## 9. Security threat model
| Threat | Mandatory mitigation |
|---|---|
| Prompt injection in CV/KB/customer chat | Trust boundary, scoped retrieval, tool allowlists, independent auth |
| Cross-tenant RAG leakage | Tenant ACL filter, post-filter auth, isolation tests |
| Tool privilege escalation | Delegated short-lived identity, policy re-evaluation per invocation |
| PII exfiltration | Data minimization, egress restrictions, redaction, quotas, alerting |
| Excessive agency | Max steps/latency/cost, approval gates, kill switch |
| Tool response spoofing | Validate provenance, schema and trusted API response |
| Voice spoofing | MFA/verified channel for confidential actions, never caller-ID-only |
| Model drift | Versioned eval suite, shadow tests, rollback and monitoring |
| Unapproved provider transfer | Per-tenant inference policy and allowlisted routing |

## 10. AI voice system
```mermaid
flowchart LR
    PHONE[PSTN SIP / Browser WebRTC] --> MEDIA[LiveKit Media Session]
    MEDIA --> VAD[Turn detection / Barge-in]
    VAD --> STT[Streaming ASR]
    STT --> VA[Voice Agent / Model Gateway]
    VA --> TOOLS[Authorized CX Tool Gateway]
    TOOLS --> CX[Case & Customer APIs]
    VA --> TTS[Streaming Speech Synthesis]
    TTS --> MEDIA
    VA --> HAND[Human Agent Transfer]
```
Use consent/notice for recording/transcription where applicable; log only permitted metadata; provide language configuration, timeout controls, interruption handling, cancellation and explicit warm transfer. Measure first-audio latency, interruption response, ASR quality by language, transfer success, hallucination rate and call reliability. AI outages must not block human support.

## 11. AI lifecycle, evaluation and governance
- Versioned system instructions, model configuration, tool schemas, KB revisions and rollout flags.
- Offline test suites for tool correctness, answer groundedness, instruction hierarchy, multilingual behavior, privacy and human escalation.
- Scenario matrix for unauthorized salary access, cross-tenant prompts, forged caller identity, refunds, payroll modification, duplicate tickets and malicious retrieved instructions.
- Canary release, shadow execution, alert thresholds, revert/disable tools and agent kill switch.
- Review autonomy and high-risk actions through an AI governance board and domain specialists.
- Observe task completion, resolution rate, escalation quality, tool failures, actual actions, latency, cost and security-denial distribution.
- Avoid using CX agent metrics to make autonomous employment judgments.

## 12. Acceptance conditions
1. AI cannot access data not accessible to the calling identity.
2. Injection attempts cannot cause cross-tenant reads or unauthorized writes.
3. Tool calls are auditable and idempotent.
4. Approval requests resume exactly once or safely compensate.
5. Voice session transfers to a human with authorized case context.
6. Offboarding disables affected worker/agent privileges.
7. Agent can be disabled independently of ordinary HR and CX flows.
8. LLM/model failures cannot corrupt authoritative state.

**Open decisions:** first models and language locales; private inference pricing; detailed tool-policy matrix; approved AI retention rules; voice carrier territories; regression/evaluation datasets.


## 13. Authoritative adaptive multi-agent design (AMAO)

**Decision, November 2026:** TechyHR One supports up to **three logical AI agents**, dynamically activated by task complexity, risk and budget. **Agent 1 always manages AI tasks; Agent 2 and Agent 3 are optional.** This replaces the former always-three-agent requirement and takes precedence over any older illustrative specialist-agent catalogs.

| Agent | Function | When active |
| --- | --- | --- |
| Agent 1 — Master Controller | Classify request, consult minimum-risk policy, plan, respond directly where allowed, assess outcomes, escalate | All AI tasks |
| Agent 2 — Execution Specialist | Handle multistep retrieval, tool coordination and authorized business actions | Moderate and complex tasks |
| Agent 3 — Verification Specialist | Independently check multi-source reasoning, evidence and execution outcomes | Complex, high-uncertainty or policy-required tasks |

HR and customer support are **domains of tools and knowledge**, not dedicated identities for Agents 2 and 3. A single Master can perform a simple FAQ or read-only lookup, with mandatory deterministic security and state validation remaining in force.

### Adaptive routing flow
```mermaid
flowchart TD
    U[Incoming HR / CX / Voice Request] --> M[Agent 1 Master]
    M --> P{Policy risk and task complexity}
    P -->|Simple / low-risk| S[Master handles task]
    P -->|Moderate / multistep| E2[Agent 2 executes]
    P -->|Complex / verification required| E3[Agent 2 executes]
    E3 --> V[Agent 3 independently verifies]
    S --> G[Mandatory backend security and business checks]
    E2 --> G
    V --> G
    G --> D{Allowed and correctly completed?}
    D -->|Yes| C[Master confirms actual result]
    D -->|Correction needed| R[Bounded recheck or one repair]
    R --> D
    D -->|Critical / prohibited / uncertain| H[Human escalation / approval]
    M -->|Explicit human request or critical trigger| H
```

### Agent routing matrix (examples, not unconditional access grants)
| Task | Default agent count | Mandatory protections |
| --- | ---: | --- |
| Public FAQ or approved policy explanation | 1 | Knowledge source/ACL checks, grounded answer |
| Own leave balance | 1 | Identity, tenant and worker ownership checks |
| Leave application | 2 | Authorized API submission, deterministic validation, manager approval as required |
| Customer support ticket creation | 2 | Customer identity/scope, case receipt and deduplication |
| Complex troubleshooting | 2 or 3 | Authorized diagnostics, tool validation, escalate on uncertainty |
| Payroll discrepancy analysis | 3 | Restricted financial access, independent arithmetic checks, human corrections |
| Complex candidate evidence review | 3 + human | Job relevance, anti-bias controls, recruiter decision |
| Multi-source workforce report | 3 | Data reconciliation, field-scope controls |
| Human requested / safety or security emergency | 0 additional agents | Immediate deterministic human routing and appropriate fallback |

The Master's decision to use fewer agents **cannot downgrade** required policy checks, independent deterministic verification, finance approvals, or mandatory escalation. A hard-rule policy can force Agent 3 even if the Master labels a request "simple." Purely deterministic pre-routing may bypass inference entirely when an explicit human is requested.

### Execution sequence
1. Resolve authenticated actor, trusted tenant, allowed data scope and channel context.
2. Classify intent, business impact, ambiguity, sensitivity, cost budget and minimum mandatory controls.
3. Agent 1 selects mode **M1**, **M2**, **M3**, or **HUMAN**.
4. **M1:** Master reads approved knowledge or invokes a narrowly authorized read tool and responds, after deterministic checks.
5. **M2:** Master dispatches compact task envelope to Executor; business APIs verify/execute; Master validates actual receipt/status and responds.
6. **M3:** Executor prepares/acts within authorized bounds; Verifier independently checks evidence and domain rules; Master confirms, requests one bounded correction, or escalates.
7. **HUMAN:** create scoped case/approval; hand over via chat/call or queue with an accurate status and fallback if no representative available.
8. Emit audit/event records, task cost metrics and minimal permitted traces.

### Structured task contracts
- Task envelope: `task_id, tenant_id, actor_ref, channel, domain, intent, risk_tier, mode, allowed_tools, deadline, token_budget, model_call_budget, relevant_context_refs`.
- Executor receipt: `task_id, tool_receipt_ids, domain_state, completion_status, evidence_refs, errors`.
- Verifier report (when active): `task_id, pass/repair/escalate, checks, evidence_refs, risk_flags`.
- Master outcome: `task_id, completed/pending_approval/human_queued/failed, confirmed_receipts, disclosed_next_step`.
- Every action remains subject to independent access checks, even with only Agent 1 active.

### Human handover
Trigger immediately for explicit human requests, serious safety/security issues, sensitive employee complaints, adverse employment decisions, legally restricted or financial approval actions, unsuccessful identity verification, suspected information leakage, repeated failures or unacceptable uncertainty.

Routing states: `requested → queued → accepted → active → resolved`, with `unavailable`, `timed_out` and `cancelled` exceptions. An AI should never claim connection before human acceptance. Provide only privacy-filtered relevant context and case reference. Human-routing rules must work when LLMs are offline.

### Token and operating-cost optimization
1. **Default M1** for safe simple tasks; only promote to M2/M3 when needed or policy requires it.
2. Use deterministic classifiers/intent rules before invoking a model, when reliable.
3. Favor small economical approved models; use larger ones only when validation justifies it.
4. Pass compact structured data and relevant conversation summary, not repeated full histories.
5. Retrieve only top-ranked ACL-scoped relevant passages; cache versioned approved FAQ content with safe permission boundaries.
6. Use backend API receipts, deterministic numerical checks and schema validation instead of paying for an LLM judge on every simple operation.
7. Limit steps, retries, output length, maximum context, tool calls, voice latency and per-tenant spending.
8. Never trade away mandatory safety verification or approved model/data-residency rules for lower cost.
9. Monitor tokens per successful task, cost per verified task, latency, handover rate and error/unsafe action rate by routing mode.
10. Compare agent routing modes on real evaluation sets; change thresholds based on observed cost and quality.

### Agent 1 final decision
Agent 1 determines **workflow next step** (confirm, bounded correction, or human handover), not legal/financial authorization. Domain services and the policy engine control what may execute. Agent 3, if activated, provides evidence, not privileged approval.

## 14. Implementation guidance
Start with the Master route, business tools and server-side security; add Execution Agent for multistep jobs and Verification Agent for complex reasoning. All three roles are reusable across both HRMS and customer support. Every tier should preserve a working human handover and audit trail. Do not hardwire separate "HR agent" and "customer support agent" as Agent 2/Agent 3.