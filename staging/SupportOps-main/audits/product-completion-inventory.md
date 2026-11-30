# SupportOps AI Product Completion Inventory

Date: 2026-07-27
Mode: product-completion phase, no production deployment or hardening

## Summary

This pass begins the product-completion phase from the verified local recovery baseline. The baseline remains: backend full pytest 354 passed, frontend unit tests 94 passed, frontend E2E 14 passed, attachments verified both directions, and local runtime gates complete.

## Findings

| ID | Severity | Area | Affected role | Finding | Status |
| --- | --- | --- | --- | --- | --- |
| PC-001 | P1 | Role navigation | Support agent | Knowledge/Memory previously looked like a future feature or active route without a strong capability explanation. | Fixed in this slice |
| PC-002 | P1 | Role navigation | Supervisor | Sidebar omitted Overview, Workforce Capacity, and Safety despite those surfaces being implemented and permitted. | Fixed in this slice |
| PC-003 | P1 | Role navigation | Administrator | Sidebar omitted Approvals, SLA, Safety, Knowledge, and Evaluations despite implemented/admin-permitted surfaces. | Fixed in this slice |
| PC-004 | P2 | Navigation active state | Staff | Query-string inbox links could not be marked active because only `pathname` was inspected. | Fixed in this slice |
| PC-005 | P2 | Top navigation | Staff | Disabled “Search unavailable in this slice” looked like a broken product control. | Fixed in this slice |
| PC-006 | P2 | Workspace actions | Staff | “Initiate Action” used a generic label and `alert()` rather than a real product action or explanation. | Fixed in this slice |
| PC-007 | P2 | Order side panel | Staff | “View full order details” used a fake alert instead of a real ERP link or clear limitation. | Fixed in this slice |
| PC-008 | P1 | AI suggestions | Staff | Workspace exposes one customer-safe draft, not 3-5 ranked distinct suggestions with confidence/action metadata. | Open |
| PC-009 | P1 | AI quality | Staff/customer | Deterministic fallback can append policy/source language into customer-safe copy, which is why earlier replies sounded unnatural. | Open |
| PC-010 | P2 | Attachment UX | Customer/staff | Functional upload works, but true upload progress, retry, multi-attachment stress, oversized-file UX, and image dimensions require live completion. | Open |
| PC-011 | P2 | Approvals UX | Supervisor/admin | Backend approve/reject exists, but frontend decision workflow is not yet complete enough for product-complete status. | Open |
| PC-012 | P2 | E2E role coverage | All roles | Existing E2E covers important flows but not explicit full customer/agent/supervisor/admin journeys. | Open |
| PC-013 | P1 | LLM runtime | Staff/customer | Default configured `llama3.2` is not installed locally; existing `qwen2.5:7b` works through Ollama but produced unsafe/weak copy in shipping smoke tests. Prompt grounding and validation now force fallback for known redundant/unsupported patterns; full 20-scenario acceptance remains open. | Partial |
| PC-014 | P1 | AI image boundary | Customer/staff | Attachment workflow must support human review while preventing any implication that AI inspected image contents. | Fixed in suggestion contract; broader UX verification open |
| PC-015 | P2 | DB-backed test harness | Backend | Focused workspace integration appeared to hang only inside the Codex sandbox because localhost DB sockets are blocked. Unsandboxed backend `.venv` DB probe returned `1`, and `tests/integration/test_workspace.py` collected 10 and passed 10 in 4.64s. | Diagnosed; no app fix required |
| PC-016 | P1 | Role isolation | Support agent | Same-browser role switching could leave support agents on stale supervisor/admin surfaces or firing forbidden protected queries such as `/assignments/agents`. | Focused fix applied; live/E2E/full gates open |

## Slice 2 Updates

- PC-008 moved from open design gap to partially implemented: backend now returns authoritative ranked `AISuggestionRead` records in `ai_context.suggestions` and `response_workflow.ai_suggestions`; frontend renders them and inserts only customer-safe text.
- PC-009 partially fixed for deterministic fallback: ticket IDs, source names, source versions, policy text, and `latest_shipment_event` leakage were removed from fallback customer text. Real-LLM quality remains open.
- PC-014 clarified: no multimodal AI functionality was implemented. Suggestions may mention attachment availability for human review only.
- PC-013 updated: the Ollama prompt now presents verified facts before prose/policy context, lists genuinely missing information separately, and explicitly forbids asking for known facts. Validation rejects redundant questions and unsupported future-action promises before drafts reach the workspace.
- PC-015 updated: the DB-backed workspace test hang is a sandbox socket restriction, not a database lock, Redis wait, event-loop ownership issue, or application startup deadlock.
- PC-016 added: login now uses `/auth/me` role for landing, support agents land on `/dashboard/tickets`, role-bound React Query cache is cleared on identity changes, and protected pages deny by default before firing privileged queries.

## Completed Versus Deferred Roadmap Items

| Roadmap item | Current classification | Notes |
| --- | --- | --- |
| Analytics redesign | Partial | Read-only analytics exist; usefulness/role review still needed. |
| Shared customer/agent chat extraction | Mostly complete | Shared chat components and message adapters exist. |
| Human-agent workspace redesign | Partial | Layout, composer, attachments, internal notes, and AI panels exist; suggested action and hierarchy improved in this slice. |
| Responsive/accessibility completion | Partial | Previous viewport checks passed; keyboard/focus audit still needs full role coverage. |
| Screenshot/visual correction | Partial | Previous live screenshots/geometry verified; new before/after screenshots still needed for this phase. |
| Full regression verification | Complete for previous recovery baseline | Must rerun after every product-completion implementation slice. |

## Next Priority Order

1. Close the role-isolation pass with same-browser live verification, dedicated Playwright coverage, and full regression gates.
2. Complete the full 20-scenario AI evaluation for deterministic fallback and real qwen2.5:7b output.
3. Complete supervisor/admin approval decision UX.
4. Add explicit multi-role E2E coverage.
5. Complete attachment UX details: retry/progress/limits/multiple attachment acceptance.
