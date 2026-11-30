# TechyHR One

**AI-Native Enterprise Human Capital Management & Customer Experience Platform**

**A product of Techy Fellow Limited**

> **Project status:** Architecture and product planning. This repository is the starting point for implementation. Features, APIs, integrations, production deployments, certifications, uptime targets and compliance claims described below are **planned requirements**, not existing or verified capabilities.

**Tagline:** One Platform. People, Service & Intelligence.

---

## Contents

1. Vision and product scope
2. Product pillars and editions
3. User experiences and personas
4. Enterprise HCM modules
5. Customer support, CRM and contact center modules
6. Shared AI agent platform
7. End-to-end business workflows
8. High-level system architecture
9. Domain boundaries and canonical data model
10. Technology decisions
11. Hybrid SaaS and dedicated enterprise deployment
12. Security, privacy and AI governance
13. Communication infrastructure
14. Reliability, performance and observability
15. Integrations and extensibility
16. UX, localization and accessibility
17. Proposed repository organization
18. Engineering and release roadmap
19. Test strategy and acceptance gates
20. Business model and product boundaries
21. Development principles and contribution guidance
22. Current status and next steps

---

## Official product UI/UX design

**Selected:** Modern Enterprise Light UI with Techy Cyan `#16C2FF`. The [Enterprise UI/UX Design System](docs/design/01-enterprise-ui-design-system.md) defines the visual tokens, layout rules, HRMS/CX/AI workspaces, responsive behavior, accessibility, component library and implementation acceptance criteria.

---

## Easy Company Onboarding: Integrations & HR Policies

**Approved no-code product requirements:** TechyHR One must make company onboarding practical for administrators without coding expertise.

| Module | Default user journey | Engineering specification |
| --- | --- | --- |
| Enterprise Integration Hub | Choose App → Authorize → Choose Data → Preview/Test → Activate | [No-Code Enterprise Integration Hub](docs/architecture/05-no-code-integration-hub.md) |
| Company Policy Hub | Upload/Create Policy → Set Audience → Review/Approve → Publish → Employees Ask AI | [Company Policy Hub](docs/product/01-company-policy-hub.md) |

- **Integration Hub:** supported connectors for existing HRMS/payroll/ERP/CRM/e-commerce/SSO/communications, a guided configuration wizard, safe read-only defaults, field mapping, reconciliation, monitoring and optional custom API/CSV paths. One-click authorization depends on vendor support and enterprise approvals.
- **Company Policy Hub:** every enterprise can upload PDF/DOCX/TXT or write policies, select audience/legal entity/locale, manage approval and effective-dated versions, track acknowledgments and enable permission-scoped source-cited AI policy answers.
- **Critical distinction:** AI may use an approved policy as knowledge, but uploading a policy **does not** automatically change executable leave, pay or employment rules. Such changes require separately reviewed deterministic configuration.
- **AI operations:** the adaptive Master/Executor/Verifier design routes simple policy questions through Agent 1 only, and engages additional agents for multistep actions or verification as needed; sensitive cases escalate to authorized humans.
- These are product specifications, **not implemented integrations or policy features**.

---

## Detailed architecture documentation

The following versioned engineering blueprints expand this overview and define **proposed** system boundaries, data models, agent execution and deployment controls:

| Architecture document | Coverage |
| --- | --- |
| [Full System Architecture](docs/architecture/01-system-architecture.md) | HCM + CX platform topology, bounded contexts, APIs, events, workflows, tenant-to-contact-center integration |
| [Database & Data Governance](docs/architecture/02-database-architecture.md) | PostgreSQL topology, conceptual schemas, ER diagrams, effective dating, payroll integrity, RLS, RAG isolation, backup |
| [AI Agent Architecture](docs/architecture/03-ai-agent-architecture.md) | Agent catalog, orchestration, tool permissions, human approval, voice AI, RAG, threat model, evaluation |
| [Deployment, Security & Operations](docs/architecture/04-deployment-security-operations.md) | Shared/dedicated cells, zero trust, SIP/WebRTC, CI/CD, monitoring, SLOs, disaster recovery, release gates |
| [No-Code Integration Hub](docs/architecture/05-no-code-integration-hub.md) | Supported connectors, secure guided setup, mapping, synchronization, authority and reconciliation |

All architecture diagrams are Mermaid in Markdown and should render on GitHub. **These documents describe designs to implement; they do not mean the services are already running.**

---

## 1. Vision and product scope

**TechyHR One** is a unified, enterprise-oriented software-as-a-service platform combining:

- **Human Capital Management (HCM / HRMS):** the full worker lifecycle, organizational administration, time and absence, compensation and payroll integration, recruiting, onboarding, performance, learning, benefits, employee relations and workforce analytics.
- **Customer Experience (CX):** external customer service, customer records, omnichannel support, chat, cases/tickets, SLA management, live calling, phone helplines, IVR, knowledge management, quality assurance and service analytics.
- **Agentic AI:** HR assistants, customer support chat and voice agents, task routing, retrieval-augmented generation, governed tool execution, human escalation and evaluation.
- **Enterprise Foundation:** secure identity, data isolation, workflow automation, event delivery, audit, observability, integrations, regional deployment and subscription administration.

**The product is not just an HR chatbot or an internal HR helpdesk.** A subscribing enterprise can operate a full HR system **and** provide customer support to its own **external customers**. An employee HR helpdesk is also supported as a separately scoped service capability.

### Product goals

1. Provide a coherent enterprise workspace instead of disconnected HR and CX applications.
2. Use one governed employee identity and authorization foundation without merging confidential HR and customer datasets.
3. Make AI useful for real, authorized tasks—not only question answering.
4. Support shared SaaS and dedicated enterprise environments from one versioned product.
5. Preserve deterministic, auditable handling for payroll, approvals, identity and financial operations.
6. Build country-specific compliance through validated localization packages, not generic legal assumptions.

### Target customers

- Large companies and multinational organizations.
- Companies with internal HR, payroll, workforce planning and recruitment operations.
- Enterprises operating customer support teams, service desks and contact centers.
- Organizations needing SSO, audit trails, segregation of duties, configurable workflows or data isolation.

The architecture may be designed for high employee counts, but actual scale, service-level guarantees and security assurance must be proven through testing and independent review.

---

## 2. Product pillars and editions

| Pillar | Product area | Primary responsibility |
| --- | --- | --- |
| People | TechyHR One HCM | Workforce records, HR operations and talent |
| Service | TechyHR One CX | External customers, cases and service operations |
| Voice | TechyHR One Voice | WebRTC calls, SIP/PSTN integration, IVR and contact center |
| Agents | TechyHR One Agents | Multi-agent orchestration, tools, RAG and governance |
| Flow | TechyHR One Flow | Business processes, approvals and integrations |
| Insights | TechyHR One Insights | Workforce and service reporting |

These names describe **planned capabilities or licensing entitlements**, not separately released products.

### Commercial deployment profiles

- **Shared SaaS:** multiple enterprise tenants in isolated logical environments with pooled compute.
- **Dedicated Enterprise:** separate application, database, storage and worker infrastructure for an enterprise.
- **Potential later option — Dedicated Data:** shared application services with separate tenant data resources.

One product codebase and set of tested release artifacts should support the different infrastructure profiles.

---

## 3. User experiences and personas

### Application surfaces

| Experience | Users | Responsibilities |
| --- | --- | --- |
| SaaS Control Plane | Platform operators | Tenant registry, subscriptions, entitlements, provisioning and deployment health |
| Enterprise Administration | Tenant administrators | Legal entities, configuration, roles, SSO, policies and integrations |
| HCM Workspace | HR, payroll, managers and executives | Employee lifecycle and workforce operations |
| CX Workspace | Support agents, team leads and supervisors | Customer conversations, tickets, calling and queue operations |
| Employee Self-Service | Employees | Profile, attendance, shifts, leave, payslips, requests, AI assistant |
| Customer Help Center | External customers | Help articles, chat, case creation, status and calling where enabled |
| Careers Portal | Applicants and recruiters | Vacancies, applications, interviews and hiring workflows |

### Representative roles

**Platform:** platform operator, platform security administrator, support engineer, SaaS billing administrator, deployment operator, auditor.

**HCM:** enterprise owner, organization administrator, HR administrator, recruiter, HR business partner, employee, line manager, payroll officer, compensation specialist, benefits manager, executive, compliance officer.

**CX:** customer, support representative, support supervisor, contact center manager, quality analyst, knowledge manager, routing administrator, customer support administrator.

**AI:** agent service identity, AI operations administrator, model/policy reviewer, human approver.

Role labels do not grant unrestricted access by themselves. Authorization is evaluated against tenant, legal entity, reporting scope, case sensitivity, operation and other attributes.

---

## 4. Enterprise HCM functional requirements

| Domain | Proposed capabilities | Example AI assistance |
| --- | --- | --- |
| Organization | Tenant, legal entity, business unit, cost center, department, location, position, job | Organization analytics |
| Core HR | Person and worker records, employment, contracts, lifecycle events | Guided worker transactions |
| Recruitment | Requisitions, candidate portal, ATS stages, interviews, offers | Job description drafts and recruiter-reviewed summaries |
| Onboarding | Document collection, checklists, training and provisioning | Onboarding coordinator |
| Time & Attendance | Time capture, timesheets, exceptions, overtime, devices | Attendance anomaly triage |
| Workforce Scheduling | Shift templates, rosters, coverage, approved availability | Staffing recommendations |
| Leave & Absence | Leave eligibility, accrual, calendars, approval and balances | Policy-aware leave requests |
| Compensation | Salary plans, grades, revisions, effective dates | Proposed compensation analysis |
| Payroll | Country-adapted calculation or provider integration, reconciliation, payslips | Exception explanation and draft reports |
| Benefits | Eligibility, enrollment, policy lifecycle | Benefits Q&A |
| Performance | Goals, feedback, reviews, calibrations | Review preparation |
| Learning | Skills, courses, compliance training | Training recommendations |
| Employee Relations | Confidential cases and grievances | Controlled case intake |
| Analytics | Headcount, staffing, turnover, workforce costs | Explainable authorized reports |

### HCM modeling rules

- Separate **Person**, **User**, **Worker**, **Employment**, **Job Profile** and **Position**.
- Support multiple legal entities, assignments and reporting relationships.
- Maintain effective-dated history for salary, manager, role, job and organizational changes.
- Record policy version and authorization outcome with critical transactions.
- Keep payroll calculation deterministic; AI may explain, investigate or draft, but not invent pay results.
- Final hiring, firing, disciplinary and compensation decisions belong to accountable people.

### Payroll scope

Plan a **country-adapter architecture**. Initially integrate an established payroll processor where statutory rules are not yet implemented. Introduce native payroll only for a jurisdiction after domain review, reference-calculation comparison, statutory validation, reconciliation and controlled pilot approval.

---

## 5. Customer support, CRM and contact center requirements

This domain serves **external customers of each subscribing enterprise**. It is not restricted to employee HR support.

| Module | Proposed functionality |
| --- | --- |
| Customer CRM | Customer accounts, contacts, support history and consent preferences |
| Omnichannel Inbox | Unified conversations across enabled chat, email and messaging channels |
| Live Chat | Website widget, Flutter integration, messages, attachments and handoff |
| Cases / Tickets | Issue lifecycle, assignment, categories, priority, related interactions |
| SLA Management | Business hours, response/resolution deadlines, escalations and breaches |
| Knowledge Base | Versioned articles, visibility, approvals and customer self-service |
| Voice Contact Center | Agent softphone, inbound/outbound calls, hold, transfer and voicemail |
| IVR & Queues | Language, skills, business hours, priority and overflow routing |
| AI Customer Agent | Answers, authorized lookups, troubleshooting, case creation |
| AI Voice Agent | Streaming conversation, interruptions and escalation |
| Support Staffing | Agent eligibility, presence, queue allocation, staffing requirements |
| Quality & Feedback | Customer satisfaction, sampled reviews, coaching and issue patterns |
| Analytics | Queue volume, response times, abandonment, resolution and AI handoff |
| Administration | Channels, phone-number assignments, recording and retention policies |

### Canonical support concepts

- **Customer:** an external organization or individual receiving service.
- **Contact:** a communication identity associated with a customer.
- **Conversation:** one chat, call, email or messaging interaction.
- **Case / Ticket:** a durable record of an issue spanning multiple conversations.
- **Support Agent:** a tenant-authorized worker allowed to handle assigned cases.
- **Queue:** a routing destination with membership, skills, policies and capacity.
- **Call Session:** media, participants, state and permitted recording metadata.
- **SLA Policy:** deadlines, calendars and escalation logic.

A case can have multiple conversations. Agents can transfer interactions while retaining approved case context.

### Two distinct support operations

1. **SaaS platform support:** Techy Fellow Limited's own helpdesk for product customers, implementations, subscriptions and integration incidents.
2. **Tenant CX support:** Each enterprise's customer service center for **its own external customers**.

A separate optional internal employee HR service desk can reuse the case and communication technology under stronger HR-specific access rules. These operations must not share unrestricted conversation data.

---

## 6. Shared AI agent platform — Adaptive Multi-Agent Orchestration (AMAO)

**Current decision:** The system supports **up to three reusable agents**, activated according to task complexity, sensitivity, uncertainty and cost. All HRMS and external customer support AI tasks begin with **Agent 1 (Master Controller)**. Agent 1 may complete straightforward tasks alone; it invokes Agent 2 and/or Agent 3 only when justified by a validated routing policy.

| Mode | Active agents | Use case |
| --- | --- | --- |
| M1 — Simple | Agent 1: Master Controller | Approved FAQ, policy lookup, own leave balance |
| M2 — Moderate | Agent 1 + Agent 2: Execution Specialist | Leave submission, ticket creation, multistep authorized workflow |
| M3 — Complex | Agent 1 + Agent 2 + Agent 3: Verification Specialist | Complex payroll discrepancy analysis, evidence-heavy HR/CX requests |
| HUMAN — Critical | Direct human route, with no additional model calls | Explicit human request, sensitive grievance, safety or security incident |

**Agent roles are functional, not departmental.** Agent 2 is not permanently an HR agent, and Agent 3 is not permanently a CX agent; both are reusable across HCM and customer service by using permitted tools and domain-specific knowledge.

### Adaptive execution lifecycle

1. Authenticate requester and resolve trusted enterprise tenant and permissions.
2. Master classifies intent, complexity, criticality, applicable rules and model budget.
3. Mandatory policy decides minimum allowed route and any human approval requirement; the Master cannot downgrade it.
4. M1: Master handles directly with approved retrieval and business rules; M2: Master delegates to Executor; M3: Executor works and Verifier independently checks evidence.
5. All tools pass independent backend authorization, schema validation and business-rule checks.
6. Master confirms actual success using trusted receipts, requests a bounded repair or escalates to a human.
7. Log actual actions, cost, latency, denial outcomes and verified completion.

### Enterprise cost strategy

- Avoid needless model calls: simple tasks default to one economical model or deterministic response, and explicit human routing can use no model.
- Verify routine actions through API receipts and deterministic checks, not a second LLM.
- Use concise structured task context, permission-safe FAQ caching and small ACL-filtered RAG excerpts.
- Define per-task, per-tenant and per-channel token/model-call budgets, bounded retries, and approved model-routing rules.
- Measure **cost per successfully verified task**, not just cost per token; evaluate routing quality regularly.
- Never lower security, financial controls or mandatory human review merely to reduce inference costs.

### Human handover and AI governance

A customer or employee can request a human at any time. Critical safety, payroll approval, confidential HR complaints, account compromise and uncertain high-impact situations route through secure human escalation. Preserve a case reference, masked factual summary and accurate state (queued versus accepted). Human handover must still work when AI inference is unavailable.

**Non-negotiable:** the Master controls orchestration, not authorization. AI agents have no blanket production database access, cannot elevate their own privileges, and cannot independently make final hiring, firing, disciplinary, salary or financial-release decisions.

### AI infrastructure and data handling

LangGraph orchestrates adaptive roles, the model gateway enforces approved providers and cost budgets, FastAPI exposes authorized HR/CX tools, Temporal manages durable approvals, and tenant-scoped RAG supplies approved knowledge. Conversations, retrieval, logs and tool credentials remain tenant-isolated. Documents, CVs, transcripts and customer messages are untrusted content.

**Detailed design:** [Adaptive AI Agent Architecture](docs/architecture/03-ai-agent-architecture.md).

---

## 7. End-to-end enterprise workflows

### A. Recruit and onboard a customer support representative

Recruiter opens requisition → approvals → candidate review and human hiring decision → offer → onboarding → employee and user identity provisioning → support-agent role and skill assignment → shift eligibility → controlled queue activation.

### B. External customer case

Customer contacts through chat/phone → identification and routing → AI/human handling → permitted customer context retrieval → case creation or case linkage → SLA evaluation → resolution/escalation → feedback and audit.

### C. Leave affects contact-center staffing

Employee submits leave → HR validates policy → manager approves → absence event published → support workforce schedule recalculated → impacted queue coverage reevaluated → supervisor notified of staffing gaps.

**Privacy boundary:** CX receives only required scheduling/availability attributes, not full leave reasons, medical information or unrestricted HR records.

### D. Payroll discrepancy

Employee requests help → identity verified → authorized payroll record retrieved → agent explains known components or prepares a restricted case → payroll officer investigates → approved correction process → audit and employee update.

### E. AI voice escalation

Customer calls enterprise phone number → SIP ingress/IVR → language and identity checks → AI voice agent handles routine inquiry → low confidence, sensitive action or customer request triggers human transfer → agent receives scoped summary → case retains contact history.

### F. SaaS production incident

Tenant administrator reports failure → platform support case → incident severity classification → approved diagnostic access → incident response / status updates → fix and post-incident review. Platform support never has implicit access to customer HR or CX data.

---

## 8. High-level system architecture

### Logical stack

| Layer | Components |
| --- | --- |
| Experience | React enterprise web, Flutter employee mobile, customer web widget/help portal |
| Edge | DNS, TLS, WAF, API gateway, throttling, regional request routing |
| Identity | SSO/OIDC/SAML, MFA, SCIM, tenant membership, user sessions |
| Authorization | RBAC + ABAC, field/case/legal-entity scopes, policy evaluation |
| HCM | Organization, people, recruiting, time, leave, compensation, payroll, talent |
| CX | Customer records, chat, cases, routing, voice, knowledge, service analytics |
| AI | Supervisor, specialized agents, RAG, model gateway, evaluations, tool policy |
| Processes | Workflow definitions, approvals, timers, notifications, durable workers |
| Integration | Versioned APIs, webhooks, event bus, mapping and enterprise connectors |
| Data | Transactional PostgreSQL, object store, cache, vector indexes, reporting |
| Operations | Audit, telemetry, secrets, backup, recovery, deployment automation |

### Architectural responsibilities

- Domain APIs own business validation and updates.
- AI invokes APIs; it does not become the system of record.
- Long-running business procedures use durable workflow orchestration.
- Domain events share minimal approved facts across HR and CX.
- Chat, media and AI workers scale independently from payroll and core HR APIs.
- Analytics uses read models or warehouse projections to avoid burdening live payroll.
- Platform control plane is separated from tenant data planes.

---

## 9. Data architecture and boundaries

### Core business entities

**Platform:** Tenant, Subscription, DeploymentCell, Environment, LegalEntity, Membership, Role, Permission, Policy, AuditEvent, IntegrationCredentialReference.

**HCM:** Person, User, Worker, Employment, Contract, JobProfile, Position, Assignment, OrganizationUnit, CostCenter, TimeEntry, Shift, LeaveRequest, CompensationPlan, PayPeriod, PayrollRun, Candidate, Requisition, Review.

**CX:** Customer, CustomerContact, SupportAgent, Queue, Skill, Conversation, Message, CallSession, Case, SLA, KnowledgeArticle, Feedback, RoutingRule.

**Shared technical:** WorkflowInstance, ApprovalRequest, EventEnvelope, DocumentReference, Notification, AgentRun, ToolInvocation, SecurityDecision.

### Data boundaries

- Separate domain ownership for HCM and CX, with explicit service contracts.
- Tenant context is mandatory on business resources and authorization paths.
- Customer accounts are not implicitly employee records.
- Worker-to-support-agent references expose only permitted operational attributes.
- Protect sensitive information using restricted fields, classification and encryption.
- Use effective dating for HR history and finalized immutable calculation snapshots for payroll.
- Use an outbox or equivalent reliable event-publication strategy and idempotent consumers.
- Restrict private document access; scan uploaded files and apply lifecycle rules.
- Use tenant-safe cache keys, queue metadata, vector retrieval filters and backups.

### Persistence approach

**PostgreSQL** is the canonical transactional store, with **Redis** for ephemeral cache/presence, **S3-compatible object storage** for documents and recordings, **pgvector** for initial retrieval, and separated analytics read models. Expand to a dedicated analytics warehouse when justified.

---

## 10. Reference technology stack

These are architecture **selections to validate by proof of concept**, not evidence that libraries or infrastructure have been installed.

| Area | Preferred technology |
| --- | --- |
| Enterprise web | React + TypeScript + Tailwind CSS |
| Mobile | Flutter |
| HCM/CX business backend | Python FastAPI |
| Database | PostgreSQL |
| Cache / presence | Redis |
| Messaging and asynchronous event backbone | NATS JetStream |
| Durable workflow orchestration | Temporal |
| AI orchestration | LangGraph |
| LLM routing | Provider-agnostic model gateway |
| RAG | PostgreSQL + pgvector |
| Real-time chat | WebSocket-based messaging gateway |
| Web/app voice | WebRTC via LiveKit |
| PSTN telephony | SIP carrier adapter / regional telecom provider |
| Document and recording storage | Encrypted S3-compatible object storage |
| Enterprise authentication | OIDC/SAML-capable identity provider + MFA |
| Provisioning | SCIM |
| Infrastructure | AWS reference environment; portable containerized services |
| Containers / orchestration | Docker; Kubernetes for production cells |
| Infrastructure as code | Terraform |
| CI/CD | GitHub Actions plus controlled GitOps delivery |
| Telemetry | OpenTelemetry, centralized logs, metrics and traces |

**Implementation approach:** begin with a strongly modular backend for transactional HR/CX services and deploy independently scalable real-time messaging, media, AI and background worker components. Avoid premature decomposition into dozens of microservices.

---

## 11. Hybrid SaaS and dedicated deployment

### Shared SaaS profile

Multiple customer tenants share an application cell but have strict isolation for:

- API requests and service execution context;
- PostgreSQL rows/schemas and connection roles;
- object storage and backups;
- caches and queue/event messages;
- conversation history, AI retrieval, embeddings and checkpoints;
- call rooms, media credentials, recordings and transcripts;
- monitoring, data exports and support access.

Database row-level security may provide defense in depth alongside mandatory application-level authorization. Database owner, bypass-role and privileged access exceptions must be tested.

### Dedicated enterprise profile

A dedicated cell may provide its own application workloads, PostgreSQL instance or cluster, object storage, AI/media worker pools, secrets, networking, observability boundaries and controlled release windows. The underlying cloud account and model-inference boundary should be specified contractually.

### Control plane versus data plane

**Control plane:** tenant registry, subscriptions, provisioning, deployment mapping, licensing and fleet health. Store only minimum metadata.

**Data plane:** real employee, payroll, customer, case, conversation, voice and AI processing data in the assigned tenant environment.

Dedicated tenant business operations should not require the commercial control plane to be continuously online.

### Deployment principles

- Same versioned software artifacts across shared and dedicated profiles.
- Region/cell placement based on contractual requirements.
- Reproducible infrastructure and migrations.
- Tenant-aware resource quotas and no-neighbor-impact controls.
- Tested shared-to-dedicated migration with reconciliation, cutover and rollback.
- Country/region data residency must be explicitly validated, not assumed.

---

## 12. Security, privacy and AI governance

Security is a foundational product requirement.

### Identity and authorization

- Enterprise SSO using OIDC/SAML, strong MFA and configurable session policies.
- SCIM-based user provisioning and deprovisioning.
- Least privilege, just-in-time privileged access, delegated authority and separation of duties.
- RBAC plus ABAC using tenant, legal entity, department, manager scope, record sensitivity and operation.
- Object-level and field-level authorization at APIs and business services.
- Independent policy authorization for every AI tool call.
- Break-glass procedures with approval, expiry and audit.

### Sensitive transactions

- Payroll preparation, approval and release performed by segregated roles.
- Step-up authentication and independent verification for bank detail changes.
- No autonomous termination, hiring, disciplinary or compensation approvals.
- Immutable finalized payroll outputs and tamper-evident audit events.
- HR grievances, medical information and protected reports in restricted case spaces.
- Public or customer-facing AI cannot read HR records without independently validated access.

### Application and infrastructure

- TLS in transit, managed encryption at rest and customer-specific keys where contracted.
- WAF, API rate limiting, request validation and abuse detection.
- Secrets manager, secret rotation, workload identities and hardened containers.
- Network segregation, supply-chain controls and signed release artifacts.
- Vulnerability management, code review, dependency scanning and penetration testing.
- Malware scanning of uploads and careful handling of external links.
- Tenant-isolation testing across REST, WebSocket, queue, cache, storage and vector search.

### Voice and customer privacy

- Caller ID or voice similarity alone is never sufficient authentication.
- Call recording and transcription governed by applicable notice/consent rules.
- Strict recording access, retention, deletion and transcript redaction.
- Restrict support agents' access by case, purpose, assignment and customer scope.
- Preserve alternate human support channels if AI fails or the user requests them.

### Standards and assurance targets

Design with reference to NIST Zero Trust, OWASP ASVS, OWASP API Security, OWASP GenAI/LLM guidance and applicable privacy rules. Pursue formal ISO 27001 / SOC 2 assurance only after controls exist and are independently evaluated. Do **not** claim certification or universal legal compliance without evidence.

---

## 13. Communications and contact center design

### Channels

- Website-embedded live chat.
- Flutter in-app messaging.
- Email-to-case connector.
- Approved messaging provider adapters.
- WebRTC browser/app calls.
- PSTN/SIP inbound and outbound calls.
- IVR, queues, transfer, hold, voicemail and optional recording.
- Configurable AI-first, human-first or direct-to-specialist routing.

### Reference call path

External phone caller → carrier/SIP trunk → media/SIP gateway → tenant telephone-number routing → IVR and verification → AI voice or human queue → authorized case context → case resolution, recording/retention controls and analytics.

### Operational requirements

- Tenant-specific phone numbers, carrier settings, routing rules and operating calendars.
- Concurrent-call and agent-capacity limits with admission control.
- Media observability: packet loss, jitter, setup failures, disconnects and latency.
- Transfer continuity with scoped conversation summary.
- Graceful degradation to human handling or alternate channels during AI outages.
- Local telecom numbering and call-recording rules validated in every launch market.

---

## 14. Reliability, performance and observability

**Proposed engineering targets—not validated guarantees:**

| Area | Preliminary objective |
| --- | --- |
| Critical service availability | Design toward 99.95% |
| Recovery point | 15 minutes or better |
| Recovery time | 4 hours or better |
| Text chat | Sub-second delivery in defined normal-load scenarios |
| AI voice responsiveness | Target approximately 1.5 seconds per turn in validated scenarios |
| Data integrity | No acknowledged message lost in ordinary controlled restart testing |
| Scaling | Capacity-tested shared cells and dedicated enterprise environments |

Targets require cost analysis, benchmark methodology, load testing, operations review and contractual approval.

### SRE operations

- Metrics, logs and distributed traces with sensitive-data redaction.
- Per-tenant resource consumption, quotas and cost attribution.
- Incident severity levels, runbooks, escalation and on-call ownership.
- Backup verification, disaster recovery exercises and restore evidence.
- Controlled deployments, feature flags, rollback and schema migration plans.
- AI evaluation drift tracking, tool-call failure analysis and model-cost alerts.
- Separate business metrics from sensitive raw conversation/payroll content.

---

## 15. Integrations and extensibility

### External systems

- Identity: Microsoft Entra ID, Okta and other compatible SSO/SCIM providers.
- Finance and ERP: accounting, general ledger and cost center systems.
- Payroll: country-specific providers, bank/payment file adapters.
- Attendance: approved clock terminal and biometric vendor integrations.
- Communications: SIP providers, email, messaging and calendar connectors.
- Recruitment: job boards, scheduling and assessment providers.
- Automation: enterprise webhooks, approved third-party apps and API clients.

### Integration principles

Use versioned REST APIs and webhooks; typed contracts; scoped credentials; replay protection; idempotency keys; retries with dead-letter handling; mapping rules; integration logs; and explicit data-sharing permissions. Avoid a general-purpose unrestricted database integration interface.

---

## 16. UX, localization and accessibility

**Official UI decision: Modern Enterprise Light UI**. Use white and cool-neutral backgrounds, the Techy Fellow brand cyan **#16C2FF** as a controlled accent, accessible darker action/text colors, a collapsible left navigation, dense enterprise data tables, and a contextual AI assistant. Avoid black-dominant interfaces, excessive glass effects, oversized cards and distracting animations.

- **HRMS:** role-based workforce dashboard, employee directory, recruitment, attendance, leave approvals and restricted payroll workflows.
- **CX:** efficient three-column agent console with queue, live interaction and verified customer context; integrated chat, tickets and softphone.
- **AI Control Center:** adaptive M1/M2/M3 routing visibility, cost/tokens, tool permissions, audit outcomes, human handover states and agent evaluations.
- **Employee mobile:** Flutter native self-service for attendance, leave, shifts, payslips, tasks and AI assistance.
- **Customer help portal:** tenant-brandable knowledge, case status, verified chat/voice and human escalation.
- **Enterprise admin/control plane:** separate tenant/company administration and platform operator workspaces with appropriate access boundaries.
- **Design stack:** React + TypeScript + Tailwind + shadcn/ui/Radix + TanStack Table + React Hook Form/Zod + Lucide; Flutter Material 3 customization for mobile; Figma as the proposed design source of truth.
- **International UX:** WCAG-oriented accessible components, multilingual typography, keyboard navigation, locale-specific dates/currency/time zones and responsive layouts.
- **Trust UX:** clearly distinguish AI draft, pending approval, completed action and human queued/accepted; never report unverified execution as success.

- **Company onboarding:** no-code Integration Hub and Policy Hub with clear guided setup, upload/create actions, permission configuration, preview, approval, sync and accessible status indicators.

**Detailed specification:** [Enterprise UI/UX Design System](docs/design/01-enterprise-ui-design-system.md).

---

## 17. Proposed repository organization

This repository is currently an architectural starting point; the following layout is **proposed**, not yet created.

| Path | Responsibility |
| --- | --- |
| apps/web | Enterprise web application, HR and support workspaces |
| apps/mobile | Flutter employee/mobile application |
| apps/customer-portal | External customer help center and support portal |
| services/api | Modular HCM and CX business APIs |
| services/realtime | Durable messaging and WebSocket gateway |
| services/voice | SIP/WebRTC signaling and voice orchestration integration |
| services/ai | Agent orchestration, RAG, tools, model gateway |
| services/workers | Event consumers and background processing |
| packages/contracts | Shared API and event schemas |
| packages/design-system | UI tokens and reusable components |
| infra | Infrastructure as code, deployment profiles and environment templates |
| docs/architecture | Architecture diagrams, decision records and threat models |
| docs/product | Requirements, journeys, user roles, release scope |
| docs/security | Policies, data classification, verification plans |
| tests | Integration, contract, end-to-end, isolation and load tests |

Do not include live credentials, production datasets, customer recordings or personal employee records in the repository.

---

## 18. Delivery roadmap

| Release | Scope | Acceptance demonstration |
| --- | --- | --- |
| R0 — Architecture | SRS, ADRs, threat models, domain boundaries, UX prototypes | Signed-off technical and product baseline |
| R1 — Enterprise Foundation | Tenancy, identity, SSO, organization, worker master, audit and deployment profiles | Tested tenant isolation and worker lifecycle |
| R2 — Core HCM | Time, attendance, scheduling, leave, compensation records, self-service | End-to-end workforce transactions |
| R3 — CX Core | Customer records, live chat, inbox, cases, SLA, support console and portal | External customer case resolved by human agent |
| R4 — Agent Platform | HR/CX agents, RAG, scoped tools, workflow actions, evaluation | Safe authorized execution and human escalation |
| R5 — Voice Center | WebRTC, SIP/PSTN, IVR, queues, transfers and AI voice | Tested call, transfer, identity, failure recovery |
| R6 — Enterprise Expansion | Payroll localization/integration, recruiting, learning, benefits, advanced analytics | Validated enterprise pilot with reconciled outcomes |

These are **planned milestones**, not release dates.

### Initial vertical slice

The first implementation should prove: tenant creation → enterprise SSO → legal entity and department setup → worker onboarding → support-agent authorization → customer case intake → permission-checked assignment → auditable end-to-end workflow.

This tests the shared platform value before broad feature expansion.

---

## 19. Test and release gates

### Engineering validation

- Unit and property tests for business and payroll rules.
- API contract, integration, workflow replay and idempotency tests.
- End-to-end HR and CX user journeys.
- Cross-tenant authorization tests for HTTP, WebSocket, queues, storage and RAG.
- Agent prompt-injection, unsafe tool, impersonation and data leakage evaluations.
- Chat delivery, call signaling, transfer and media-quality load tests.
- Restore tests, failover simulations and disaster recovery exercises.
- Accessibility testing, localization checks and mobile compatibility.
- Security reviews and independent assessment before real enterprise data onboarding.

### Minimum enterprise go-live gates

1. Tenant isolation is verified across all required resources.
2. Sensitive-data access and role permissions match the approved matrix.
3. AI agents cannot bypass authorization, and high-risk actions require human approval.
4. Critical business calculations and downstream events reconcile.
5. Chat and case handoff preserve durable records and correct ownership.
6. Voice channels meet defined reliability, verification and privacy requirements.
7. Backup restore, incident response and monitoring are operational.
8. An enterprise pilot satisfies agreed functional and security acceptance criteria.

---

## 20. Commercial model and product boundaries

The planned commercial offering is enterprise subscription licensing with possible entitlements for:

- HCM Core and talent-related modules;
- CX support and case management;
- AI chat automation;
- Voice/contact center functionality;
- Advanced analytics and integrations;
- Dedicated environment, residency and contractual support.

Telephony minutes, phone numbers, transcription, AI inference, dedicated compute and enterprise implementation services have real variable costs and should be priced explicitly.

**Not in initial scope:** a universal multi-country payroll engine, sales CRM automation, marketing campaigns, a self-built telecommunications carrier, or unreviewed autonomous employment decisions.

---

## 21. Engineering principles and contribution guidance

- **Security first:** threat-model features before granting access to personal or financial data.
- **Domain ownership:** HCM, CX, platform, communications and AI each own their records and APIs.
- **Deterministic business logic:** payroll and approvals belong to tested services.
- **AI is governed:** delegated credentials, validated tools, approvals and execution audit.
- **One source of truth:** no silent duplicate employee or customer master records.
- **Observable by design:** every critical workflow must be traceable.
- **Tenant-aware by default:** isolation is an invariant, never a filter added later.
- **No false maturity claims:** differentiate proposed, experimental, pilot and production capabilities.
- **Document decisions:** substantial changes require architecture decision records and updated security reviews.
- **Protect secrets:** never commit credentials, production PII or private customer media.

### Suggested contribution process

Before implementing a module, define a functional specification, data ownership, permission matrix, API/event contracts, test plan, threat scenarios and rollout plan. Use reviewed pull requests and maintain release notes.

No specific open-source license is granted by this README. A separate LICENSE file is required if the project owner chooses to publish one.

---

## 22. Current status and next steps

**As of November 2026:** The name, strategic architecture and proposed technical stack have been defined through product planning. The repository is being initialized with this README. **No functioning HRMS, support system, AI agent or production deployment is implied by this documentation.**

Recommended next documentation deliverables:

1. Software Requirements Specification (SRS) for HCM, CX and shared platform.
2. Architecture Decision Records for data, tenancy, AI, telephony and workflow.
3. Enterprise roles/permission matrix and sensitive-data classification.
4. Domain model and effective-dated worker/payroll event design.
5. Threat model and privacy impact analysis.
6. Release R1 user stories and acceptance tests.
7. Local development setup and CI/CD baseline once implementation begins.

---

## Ownership

**Product:** TechyHR One  
**Organization:** Techy Fellow Limited  
**Repository:** https://github.com/techyfellow/TechyHR-One  
**Brand accent:** #16C2FF  
**Document:** Master Product & System Architecture Overview, v1.0 (planning baseline)

*Workday, Oracle, SAP, Salesforce, Zendesk, Five9, and other vendor names are used for industry context only. TechyHR One is an independent planned product and is not affiliated with these vendors.*
