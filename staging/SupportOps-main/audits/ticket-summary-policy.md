# Ticket Summary Policy

Last updated: 2026-08-11.

## Evidence vs Derived Summaries

- Original customer evidence is authoritative and must not be overwritten:
  ticket `description`, customer-visible messages, attachments, verified order
  records, lifecycle events, approvals, and assignment history.
- Conversation memory summary is a versioned, deterministic memory artifact for
  continuity across messages. It summarizes conversation turns and can become
  stale when messages or ticket state change.
- `Ticket.customer_facing_summary` is a short, derived, customer-safe summary
  of what SupportOps understands about the request.
- `Ticket.internal_ai_summary` is a derived operational summary for human
  support staff.

## Source Context

Ticket summaries are generated from structured backend-owned context:

- ticket subject, description, category, subcategory, priority, status;
- bounded recent customer messages;
- current conversation summary when present;
- verified order link when `Ticket.order_id` resolves to an order;
- current assignment/queue;
- latest approval and agent-run state;
- resolution/reopen timestamps.

The LLM may phrase a summary, but it is not allowed to discover facts beyond
the structured context supplied by the backend.

## Customer-Facing Summary

Customer summaries must be concise, neutral, fact-based, and 1-3 sentences.
They must not expose:

- internal routing scores or risk flags;
- fraud/risk classifications;
- confidence values;
- model/provider details;
- hidden policy IDs;
- internal notes;
- assignment scoring or internal failure reasons.

## Internal Operational Summary

Internal summaries are short operational lines for staff. They may include:

- intent;
- category/status/priority;
- verification state;
- issue and requested resolution;
- queue/assignment context;
- approval state;
- open questions;
- next recommended human action.

They must not claim verified order, approval, refund, cancellation, replacement,
or completed actions unless those facts are present in structured evidence.

## Validation and Fallback

All generated summaries pass backend validation. Customer validation rejects
internal markers, unsupported promises, false verification claims, and long
customer-facing output. Internal validation rejects false verification/approval
claims and unsupported completed-action claims.

If LLM generation fails or validation rejects the LLM text, the backend uses a
deterministic fallback. If even fallback validation fails, an existing valid
summary is preserved and the ticket operation continues.

## Freshness and Versioning

`ticket_summary_snapshots` records summary type, version, generated time,
source version, provider/model/prompt version, fallback flag, validation
result, violations, and current/stale state.

Summaries refresh or become stale for meaningful source changes:

- ticket creation/update;
- new customer, support, AI, or system message;
- assignment/queue change;
- approval/lifecycle state change;
- resolution;
- reopen.

Summaries are not regenerated for unrelated reads or incidental metadata.

## API Privacy

- Customer APIs expose only `customer_facing_summary`.
- Customer access through generic ticket APIs clears `internal_ai_summary`.
- Staff workspace receives original description, customer-facing summary,
  internal operational summary, and summary freshness metadata.
