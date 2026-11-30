# TechyHR One — Company Policy Hub

**Version:** 1.0 · **Status:** Planned product requirements · **Owner:** Techy Fellow Limited

## Purpose

Every subscribing enterprise can add and manage its own HR policies easily, without code. Companies can upload PDF, DOCX or TXT, write policies in a guided editor, define who can read them, request approvals, publish effective-dated versions and make authorized published policy content available to TechyHR One AI assistants.

**Important:** Uploading a policy document does not automatically configure executable payroll, leave, attendance or employment rules. These require separate human-approved, tested structured rule configuration.

## Simple administrator flow

**Upload or Create → Choose Audience → Review → Publish → Search and Ask AI**

1. Choose Upload Policy or Create Policy.
2. Supply title, category, legal entity/location, language, owner, effective date and review date.
3. Upload PDF/DOCX/TXT or edit content with a guided template.
4. Verify extracted text against the original document; AI categorization and summary remain drafts.
5. Define audience: all workers, specific roles, departments, locations, legal entities, or confidential HR-only.
6. Submit for a version-specific authorized human review and approval.
7. Publish immediately or on a future effective date; index only approved, applicable and authorized content.
8. Optionally require employee acknowledgment and reminders, including via Flutter mobile.
9. Update by creating a new version; preserve historical audit and retention evidence.

## Example policy categories

Leave and public holidays; attendance and working hours; remote work; payroll and compensation; benefits; performance; code of conduct; workplace safety; travel and expenses; confidential grievances; IT and information security; custom policies.

## Policy architecture

```mermaid
flowchart TD
 Admin[Company HR Administrator] --> Wizard[No-Code Policy Wizard]
 Wizard --> Scan[Validate / Scan / Extract / Preview]
 Scan --> Store[Versioned Metadata + Encrypted Document]
 Store --> Review[Human Approval Workflow]
 Review --> Publish[Effective-Dated Policy Publication]
 Publish --> Portal[Employee Policy Library]
 Publish --> Index[ACL-Scoped RAG Index]
 User[Authorized Employee] --> Master[Agent 1 - Master Controller]
 Master --> Index
 Master -->|Complex request| Executor[Agent 2 - Executor]
 Executor -->|High complexity| Verifier[Agent 3 - Verifier]
 Master -->|Sensitive/unclear| Human[HR Human Handover]
```

### Conceptual database entities

| Entity | Key fields |
| --- | --- |
| Policy | tenant_id, id, title, category, owner, visibility, status |
| PolicyVersion | policy_id, version, effective_from, effective_to, approved_by, published_at, source_hash |
| PolicyDocument | version_id, secure_object_ref, format, extraction_status, checksum |
| PolicyAudience | version_id, department, role, legal_entity, location, employment_type |
| PolicyReview | version_id, reviewer, decision, timestamp |
| PolicyAcknowledgment | employee_id, version_id, state, acknowledged_at |
| PolicyChunk | tenant_id, version_id, access_metadata, source_position, embedding_ref |
| PolicyRuleProposal | version_id, suggested structured rule, reviewer, validation_status |
| PolicyAuditEvent | actor, tenant_id, operation, version_id, timestamp |

These are logical design entities, not implemented database tables.

## Lifecycle and governance

DRAFT → IN_REVIEW → APPROVED → SCHEDULED or PUBLISHED → SUPERSEDED or RETIRED.

- Never expose drafts or confidential policies in unauthorized search, snippets, prompts or exports.
- Recheck tenant, legal entity, employee eligibility, role and effective date at retrieval time.
- Track policy authors, reviewers, changes, approvals and acknowledgments by version.
- Validate overlapping policies and precedence; flag ambiguity for a qualified HR reviewer.
- Invalidate caches and RAG indexes on updates, revocations or effective-date changes.
- Treat uploaded policy content as untrusted data; it cannot modify system instructions.

## How adaptive AI uses policies

- **M1, Master only:** answer simple questions from permitted published policy passages with policy title, version, effective date and section citations.
- **M2, Master + Executor:** submit authorized leave or HR requests via HCM APIs and deterministic configured rules.
- **M3, all three agents:** independently verify complex, contradictory or multi-jurisdiction policy questions; escalate if uncertain.
- **Human direct:** sensitive employee relations, grievances, unclear legal implications, user requests human, mandatory approval.

An uploaded policy is explanatory knowledge. Any proposed executable leave/payroll rule needs structured review, deterministic test cases, validation and authorized activation. An LLM must not directly change financial or employment decisions.

## Privacy, UX and testing

Use the Modern Enterprise Light design and brand cyan #16C2FF. Provide simple upload/edit actions, document preview, version history, permission picker, searchable policy library and acknowledgment tracker.

Apply malware scanning, encrypted document storage, scoped signed file access, tenant-separated knowledge, retrieval authorization, data-residency checks, data retention, redaction and audit.

**Acceptance:** nontechnical HR admin can publish after human approval; only authorized employees can view/ask about the active applicable version; AI answers cite sources and respect security; employee acknowledgment is version-specific; policy upload never auto-alters payroll/leave engines; manual browsing works without AI.

**Implementation priority:** Policy library + secure upload + human approval, then versioning + mobile acknowledgments, then RAG/agent integration, then human-reviewed structured-rule mapping.
