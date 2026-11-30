# Backend Baseline Regression Isolation

Date: July 18, 2026
Project root: `/home/mithon-hossain/projects/supportops-ai`
Mode: baseline recovery only

## Simulation SLA Regression

Test:
`tests/integration/test_simulations.py::test_full_simulation_run`

Isolated result:
- Failed when run alone

Observed failure:
- Scenario `SLA Warning Escalation` expected `warnings_created >= 1`
- Focused direct reproduction through the real support-request path showed the SLA scan can create a real warning for the scenario ticket

Suspected shared state:
- The scenario currently asserts on the scanner's global `warnings_created` aggregate
- The simulation database contains many pre-existing waiting-for-approval runs, so the aggregate is noisy and not ticket-specific

## Support Request Idempotency Regression

Test:
`tests/integration/test_support_requests.py::test_support_request_is_idempotent_by_header`

Isolated result:
- Failed in one focused run
- Passed in later focused reruns

Failing-order result:
- `test_support_request_creates_real_workflow`
- `test_support_request_is_idempotent_by_header`
- Passed

Reverse-order result:
- `test_support_request_is_idempotent_by_header`
- `test_support_request_creates_real_workflow`
- Passed

Additional predecessor check:
- `tests/integration/test_simulations.py::test_full_simulation_run`
- `tests/integration/test_support_requests.py::test_support_request_is_idempotent_by_header`
- Passed after the simulation failure

Stress reproducer:
- Ran a bounded 20-iteration support-request fingerprint loop
- Each iteration used a fresh customer email, order number, and idempotency key
- Each iteration submitted the same request twice
- Every iteration produced exactly:
  - 1 message linked to the idempotency key
  - 1 conversation
  - 1 ticket
  - 1 agent run
  - 1 approval chain
- No per-key duplicate workflow graph was reproduced

Transaction / task findings so far:
- No reachable `asyncio.create_task`, `BackgroundTasks`, `TaskGroup`, or SQLAlchemy session event listener was found on the support-request path
- `SupportRequestService.submit_request()` is fully awaited and executes:
  - idempotency lookup
  - customer lookup/create
  - order lookup
  - ticket create
  - conversation create
  - message create
  - agent workflow run
  - response serialization
- The workflow does not appear to detach work into an untracked background task

Last known clean count:
- No stable contaminating predecessor identified yet

First changed count:
- Focused failure showed `conversations` increased by `+3` instead of `+1`

Suspected shared state:
- nondeterministic request-lifecycle or transactional leakage
- possible late workflow side effects not yet tied to a single predecessor

## Trace / Context Read-Only Regression

Test:
`tests/integration/test_ticket_trace_context.py::test_ticket_context_and_timeline_reads_do_not_mutate_memory_or_approvals`

Isolated result:
- Passed when run alone

Failing-order result:
- `tests/integration/test_ticket_response_draft.py::test_send_response_draft_rolls_back_when_summary_invalidation_fails`
- `tests/integration/test_ticket_trace_context.py::test_ticket_context_and_timeline_reads_do_not_mutate_memory_or_approvals`
- Failed

Reverse-order result:
- Not yet run for the cross-file predecessor

Nearest in-file predecessor result:
- `tests/integration/test_ticket_context_approval_id_resolves_to_approval_detail`
- `tests/integration/test_ticket_context_and_timeline_reads_do_not_mutate_memory_or_approvals`
- Passed

Last known clean count:
- `approvals = 1486`

First changed count:
- `approvals = 1487`

Suspected shared state:
- rollback leakage or delayed side effect from the response-draft send failure path
- not a direct mutation from the nearest in-file read endpoints

Rollback-path diagnostics:
- Searched for detached tasks and SQLAlchemy event listeners reachable from:
  - response draft send
  - conversation memory invalidation
  - approvals
  - notifications
- No raw detached task creation or transaction event listener was found on this path

Transaction sequence for `send_draft()`:
- load draft in request-scoped session
- validate content
- optional approval-status check on source agent run
- load ticket and conversations
- create support-agent message with repository `flush()`
- mark draft `sent`, assign `sent_message_id`, increment version
- call `ConversationMemoryService.mark_summary_stale()` in the same session
- optionally call `TicketLifecycleService.handle_approval_reviewed(..., commit=False)`
- final `session.commit()`
- on any exception: `session.rollback()` and re-raise

Bounded rollback diagnostic loop:
- Ran 24 observed iterations of the forced summary-invalidation failure path
- Collected approval counts:
  - before send attempt
  - inside forced failure before rollback
  - immediately after rollback
  - after `await asyncio.sleep(0)` event-loop checkpoint
- Approval counts stayed flat across all observed iterations
- Draft state remained:
  - `status = draft`
  - `sent_message_id = None`
  - `version` unchanged
- Summary state remained current and not invalidated
- No draft-originated message row was persisted

Interpretation:
- The rollback path itself has not yet reproduced a direct approval leak in isolation
- The previously observed `+1 approval` remains consistent with flaky cross-test contamination rather than a deterministic write during the rollback failure

## Cross-Test Slice Narrowing

Full-suite target positions:
- `tests/integration/test_support_requests.py::test_support_request_is_idempotent_by_header`
  - position `123`
- `tests/integration/test_ticket_trace_context.py::test_ticket_context_and_timeline_reads_do_not_mutate_memory_or_approvals`
  - position `139`

Nearest 20 tests before support-request target:
- `103` `tests/integration/test_notifications.py::test_customer_cannot_list_notifications`
- `104` `tests/integration/test_notifications.py::test_staff_can_list_own_notifications`
- `105` `tests/integration/test_notifications.py::test_unread_count`
- `106` `tests/integration/test_notifications.py::test_supervisor_can_run_sla_scan`
- `107` `tests/integration/test_notifications.py::test_staff_cannot_run_sla_scan`
- `108` `tests/integration/test_orders.py::test_create_get_list_and_update_order`
- `109` `tests/integration/test_orders.py::test_duplicate_order_number_returns_409`
- `110` `tests/integration/test_orders.py::test_order_for_missing_customer_returns_404`
- `111` `tests/integration/test_orders.py::test_create_and_get_order_with_tracking_number`
- `112` `tests/integration/test_orders.py::test_order_number_lookup_is_case_insensitive`
- `113` `tests/integration/test_simulations.py::test_simulation_endpoints_role_gating`
- `114` `tests/integration/test_simulations.py::test_simulation_disabled_when_mode_off`
- `115` `tests/integration/test_simulations.py::test_full_simulation_run`
- `116` `tests/integration/test_sla_alerts.py::test_sla_scan_creates_warning_once_for_eligible_ticket`
- `117` `tests/integration/test_sla_alerts.py::test_sla_scan_skips_noneligible_ticket`
- `118` `tests/integration/test_support_authorization.py::test_customer_reads_own_ticket_but_cannot_update`
- `119` `tests/integration/test_support_authorization.py::test_customer_cannot_create_ticket_for_another_customer`
- `120` `tests/integration/test_support_authorization.py::test_support_agent_updates_ONLY_ASSIGNED_TICKET`
- `121` `tests/integration/test_support_authorization.py::test_support_agent_cannot_assign_ticket`
- `122` `tests/integration/test_support_requests.py::test_support_request_creates_real_workflow`

Nearest 20 tests before trace/context target:
- `119` `tests/integration/test_support_authorization.py::test_customer_cannot_create_ticket_for_another_customer`
- `120` `tests/integration/test_support_authorization.py::test_support_agent_updates_only_assigned_ticket`
- `121` `tests/integration/test_support_authorization.py::test_support_agent_cannot_assign_ticket`
- `122` `tests/integration/test_support_requests.py::test_support_request_creates_real_workflow`
- `123` `tests/integration/test_support_requests.py::test_support_request_is_idempotent_by_header`
- `124` `tests/integration/test_support_requests.py::test_support_request_rejects_foreign_order`
- `125` `tests/integration/test_ticket_lifecycle.py::test_supervisor_can_triage_ticket`
- `126` `tests/integration/test_ticket_lifecycle.py::test_customer_cannot_triage_ticket`
- `127` `tests/integration/test_ticket_lifecycle.py::test_open_ticket_cannot_move_directly_to_in_progress_without_policy`
- `128` `tests/integration/test_ticket_lifecycle.py::test_supervisor_can_resolve_close_and_reopen_ticket`
- `129` `tests/integration/test_ticket_lifecycle.py::test_customer_cannot_read_internal_history`
- `130` `tests/integration/test_ticket_list.py::test_admin_can_list_tickets`
- `131` `tests/integration/test_ticket_list.py::test_ticket_list_caps_page_size`
- `132` `tests/integration/test_ticket_list.py::test_ticket_list_response_omits_sensitive_content`
- `133` `tests/integration/test_ticket_list.py::test_ticket_list_populates_sla_states`
- `134` `tests/integration/test_ticket_list.py::test_ticket_list_pagination_and_filters_remain_stable_with_sla_fields`
- `135` `tests/integration/test_ticket_response_draft.py::test_send_response_draft_invalidates_current_summary`
- `136` `tests/integration/test_ticket_response_draft.py::test_send_response_draft_rolls_back_when_summary_invalidation_fails`
- `137` `tests/integration/test_ticket_trace_context.py::test_ticket_timeline_returns_real_operational_events`
- `138` `tests/integration/test_ticket_trace_context.py::test_ticket_context_approval_id_resolves_to_approval_detail`

Slice run:
- Command:
  - `pytest -vv -s -o faulthandler_timeout=120` with suite-order positions `103-122` plus `tests/integration/test_support_requests.py::test_support_request_is_idempotent_by_header`
- Test order:
  - notifications `103-107`
  - orders `108-112`
  - simulations `113-115`
  - sla alerts `116-117`
  - support authorization `118-121`
  - support request create-real-workflow `122`
  - target `123`
- Result: passed
- Failure assertion: none
- Database count before: not sampled in this slice
- Database count after: not sampled in this slice
- New row IDs: not captured because no failure occurred
- Elapsed time: `136.96s`

Slice run:
- Command:
  - `for i in 1 2 3 4 5; do pytest -q tests/integration/test_ticket_response_draft.py tests/integration/test_ticket_trace_context.py::test_ticket_context_and_timeline_reads_do_not_mutate_memory_or_approvals || break; done`
- Test order:
  - all tests in `test_ticket_response_draft.py`
  - target trace/context test
- Result: passed `5/5` runs
- Failure assertion: none
- Database count before: not sampled in this slice
- Database count after: not sampled in this slice
- New row IDs: not captured because no failure occurred
- Elapsed time:
  - run 1 `4.11s`
  - run 2 `3.57s`
  - run 3 `3.52s`
  - run 4 `3.57s`
  - run 5 `3.72s`
