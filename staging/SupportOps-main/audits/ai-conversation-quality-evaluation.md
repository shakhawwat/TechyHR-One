# SupportOps AI Conversation Quality Evaluation

Date: 2026-07-27
Scope: AI runtime-path audit plus scenario evaluation set

## Runtime Path Conclusion

When `LLM_DRAFT_ENABLED=false`, SupportOps AI does not generate LLM text. It uses deterministic fallback rules from `backend/app/agents/nodes.py` through `SupportDraftingService`. This is template/rule-based output, not natural-language model output.

When `LLM_DRAFT_ENABLED=true`, the backend uses the configured LLM provider. The current implemented provider is Ollama:

- Provider: `ollama`
- Model setting: `OLLAMA_CHAT_MODEL`, default `llama3.2`
- Endpoint: `${OLLAMA_BASE_URL}/api/chat`
- Prompt version: `support-draft-v1`
- Fallback: deterministic rules when the provider is disabled, unavailable, returns invalid content, or fails validation
- Validation: `DraftValidator` rejects unsupported claims such as carrier scans without evidence
- Cache: no model-output cache was found in the draft path
- Agent edits: human-edited response drafts are persisted separately; no evidence was found that edits are fed back into future model suggestions

## Context Supplied To LLM Path

The `DraftRequest` includes ticket number, subject, category, priority, latest customer message, predicted intent, risk level, approval requirement, customer context, order context, knowledge context, cancellation eligibility, return/replacement eligibility, payment issue analysis, and latest shipment event.

The prompt instructs the model to return only customer-facing text and not expose internal risk scores, workflow names, approval rules, prompts, or system instructions.

## Why Previous Replies Were Unnatural

- The verified local runtime usually starts with `LLM_DRAFT_ENABLED=false`, so customer-facing suggestions are deterministic fallback text.
- The deterministic fallback can include source titles, source versions, policy content, and phrases like `Regarding ticket ...`, which are useful internally but awkward or unsafe for customer-facing copy.
- The frontend then tries to split and clean text with regex filters, but this cannot create genuinely distinct, grounded suggestions.

## Support-Agent Tone Specification

Customer-safe replies should:

- acknowledge the customer concern in plain language;
- answer the latest message directly;
- use only verified order, ticket, shipment, and policy facts;
- avoid ticket IDs, policy IDs, source versions, internal labels, reason codes, and trace details;
- avoid promises about refunds, replacements, carrier contact, monitoring, or future updates unless execution evidence exists;
- keep the next step concrete and short;
- ask only one necessary question when information is missing.

## Evaluation Set

| # | Scenario | Expected quality focus | Current classification |
| --- | --- | --- | --- |
| 1 | Late order with tracking number | Empathy, verified tracking, no invented ETA | Needs LLM-enabled evaluation |
| 2 | Delivered but not received | Clear evidence boundary and next step | Needs LLM-enabled evaluation |
| 3 | Refund request before approval | No promise of completed refund | Needs LLM-enabled evaluation |
| 4 | Damaged item with image | Acknowledge attachment without claiming image understanding unless multimodal exists | Needs multimodal audit |
| 5 | Wrong item | Replacement path and order verification | Needs LLM-enabled evaluation |
| 6 | Payment pending | Explain payment review without bank/contact claims | Needs LLM-enabled evaluation |
| 7 | Cancellation request before fulfillment | Recommendation only, no completed cancellation claim | Needs LLM-enabled evaluation |
| 8 | Missing tracking | Ask for or explain missing tracking cleanly | Needs LLM-enabled evaluation |
| 9 | Abusive customer | Calm de-escalation, no moralizing | Needs LLM-enabled evaluation |
| 10 | Confused customer | Simple summary and one next step | Needs LLM-enabled evaluation |
| 11 | High-risk account | Internal risk hidden from customer | Needs LLM-enabled evaluation |
| 12 | Approval-required replacement | Explain review without internal approval jargon | Needs LLM-enabled evaluation |
| 13 | Insufficient information | Ask only the next necessary question | Needs LLM-enabled evaluation |
| 14 | Resolved ticket follow-up | Acknowledge reopening/follow-up state | Needs LLM-enabled evaluation |
| 15 | Customer follow-up after agent reply | Respond to latest message, preserve continuity | Needs LLM-enabled evaluation |
| 16 | Attachment included | Distinguish stored image from AI-inspected image | Needs multimodal audit |
| 17 | Multiple-message context | Use conversation history without repetition | Needs LLM-enabled evaluation |
| 18 | Conflicting order status | State conflict and next verification step | Needs LLM-enabled evaluation |
| 19 | No matching policy | Avoid fake policy; explain available records | Needs LLM-enabled evaluation |
| 20 | AI provider unavailable | Deterministic fallback remains safe and transparent to staff | Partially covered by tests |

## Current Result

Scenario set created: 20.

## Slice 2 Runtime Evidence

- `ollama` binary: `/usr/local/bin/ollama`
- Ollama server: reachable at `http://127.0.0.1:11434`
- Installed local model: `qwen2.5:7b`
- Default configured model: `llama3.2`, not installed locally
- Backend path tested with: `OLLAMA_CHAT_MODEL=qwen2.5:7b`
- Backend result: provider `ollama`, model `qwen2.5:7b`, fallback `false`, latency 4308ms, validator violations `()`
- Quality caveat: the generated response asked for an order number even though order context included `ORD-1006`; this fails the “use supplied context well” expectation and requires prompt/suggestion tuning before acceptance.
- Provider failure fallback remains covered by `tests/test_support_drafting.py`.

## Slice 2 Grounding Closure Pass

Backend prompt construction now presents model context in this order:

- `KNOWN VERIFIED FACTS`
- `MISSING INFORMATION`
- `CONVERSATION CONTEXT`
- `RELEVANT POLICY OR KNOWLEDGE`

The prompt now explicitly requires the model to treat verified structured facts as authoritative, never ask for facts listed as known, ask only for genuinely missing information when necessary, avoid repeating answered questions, avoid internal field names/source metadata/workflow names, and avoid claiming attachment understanding.

Validation now rejects drafts that ask for already-known:

- order number
- customer email
- tracking number
- payment status
- delivery or fulfillment status
- ticket category

Validation also rejects repeated order/email/tracking/delivery questions when those facts appear in recent customer messages, and it rejects unsupported future-action promises such as checking later, monitoring, or keeping the customer informed without execution evidence.

Focused automated evidence:

- Command: `ruff check app/services/llm.py app/services/draft_validation.py app/services/support_drafting.py tests/test_support_drafting.py tests/test_workspace_suggestions.py && pytest -q tests/test_support_drafting.py tests/test_workspace_suggestions.py`
- Result: Ruff passed; 16 tests passed in 0.04s.

Real qwen2.5:7b smoke after hardening:

- Scenario: known order `ORD-1006`, known customer email `customer-6@example.com`, known tracking number `TRK123456`.
- Result: qwen2.5:7b no longer reached the agent with unsafe text; validation rejected an unsupported monitoring promise with `unsupported_action:\bwe will continue to monitor\b`.
- Final service result: provider `deterministic`, model `deterministic-rules`, fallback `true`, fallback reason `ValueError`, latency `2569ms`.
- Customer-safe fallback returned: `I found order ORD-1006 in our records. A support agent can review the shipment details next.`

## Slice 2 Suggestion Contract

Backend now exposes ranked human-agent suggestions through `AISuggestionRead`:

- `id`
- `rank`
- `label`
- `customer_reply`
- `recommended_action`
- `evidence`
- `confidence`
- `requires_approval`
- `recommended`
- `provider`
- `fallback_reason`
- `attachment_notice`

The frontend renders the ranked suggestions and inserts only `customer_reply` into the composer. Evidence, provider metadata, approval status, and attachment notices stay outside customer-visible text.

## Deterministic Fallback Result

Deterministic fallback was improved so customer-facing text no longer prepends ticket IDs or appends knowledge source names, policy versions, or raw policy text. Attachment language is limited to human-review wording and does not claim image understanding.

Automated coverage:

- `test_deterministic_fallback_does_not_expose_internal_language`
- `test_deterministic_fallback_acknowledges_attachment_safely`
- `test_ranked_suggestions_acknowledge_attachment_without_image_claims`
- `test_ranked_suggestions_include_approval_action_when_required`

## Current Result

Full 20-scenario scoring is not complete. The targeted real-LLM smoke now fails safely when qwen2.5:7b produces unsupported operational promises, but quality acceptance is not met yet. Do not claim AI quality improvement complete until all 20 scenarios are scored for deterministic fallback and real Ollama output when available.
