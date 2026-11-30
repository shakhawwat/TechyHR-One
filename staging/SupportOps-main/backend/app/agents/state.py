from typing import Any, TypedDict


class AgentState(TypedDict, total=False):
    agent_run_id: str
    ticket_id: str
    tenant_id: str
    conversation_id: str
    triggering_message_id: str

    ticket_number: str
    ticket_subject: str
    ticket_summary: str | None
    ticket_category: str
    ticket_priority: str
    ticket_status: str
    ticket_created_at: str | None
    assigned_to_id: str | None

    customer_id: str
    customer_user_id: str
    customer_external_id: str | None
    customer_phone: str | None
    customer_risk_flag: bool
    customer_context: dict[str, Any]
    support_context: dict[str, Any]

    triggering_message: str
    conversation_messages: list[dict[str, Any]]
    order_context: list[dict[str, Any]]
    order_lookup_matched: bool
    order_lookup_reference_type: str | None
    order_lookup_reference_value: str | None
    order_lookup_ownership_verified: bool
    order_lookup_reason: str | None
    has_carrier_scan: bool
    latest_shipment_event: dict[str, Any] | None
    refund_eligibility: dict[str, Any] | None
    refund_decision: str | None
    refund_recommended_amount: str | None
    refund_currency: str | None
    refund_reason_codes: list[str]
    payment_issue_analysis: dict[str, Any] | None
    payment_issue_decision: str | None
    payment_issue_type: str | None
    payment_issue_reason_codes: list[str]
    payment_recommended_action: str | None
    payment_provider_review_required: bool | None
    payment_expected_amount: str | None
    payment_reported_amount: str | None
    payment_currency: str | None
    return_replacement_eligibility: dict[str, Any] | None
    return_replacement_decision: str | None
    return_replacement_recommended_resolution: str | None
    return_replacement_reason_codes: list[str]
    return_replacement_issue_type: str | None
    return_replacement_currency: str | None
    return_replacement_estimated_refund_amount: str | None
    return_replacement_days_since_delivery: int | None
    return_replacement_return_window_days: int | None
    return_replacement_refund_may_be_required: bool | None
    return_replacement_replacement_inventory_verified: bool | None
    return_replacement_affected_items: list[dict[str, Any]]
    return_replacement_evidence_requirements: list[str]
    cancellation_eligibility: dict[str, Any] | None
    cancellation_decision: str | None
    cancellation_requires_refund: bool | None
    cancellation_recommended_refund_amount: str | None
    cancellation_currency: str | None
    cancellation_reason_codes: list[str]

    escalation_routing: dict[str, Any] | None
    escalation_handoff_type: str | None
    escalation_queue: str | None
    escalation_priority: str | None
    escalation_reason_codes: list[str]
    escalation_explanation: str | None
    requires_human_handoff: bool | None
    requires_supervisor: bool | None
    required_human_specialty: str | None
    minimum_skill_level: str | None
    sensitive_case: bool | None
    certification_required: bool | None
    sla_minutes: int | None
    sla_due_at: str | None
    sla_breached: bool | None

    knowledge_query_terms: list[str]
    knowledge_context: list[dict[str, Any]]

    intent: str
    confidence: float
    risk_level: str
    risk_reasons: list[str]

    draft_response: str
    draft_model_name: str | None
    draft_provider: str | None
    draft_prompt_version: str | None
    draft_used_fallback: bool
    draft_latency_ms: int
    draft_fallback_reason: str | None
    draft_validation_violations: list[str]
    draft_was_cleaned: bool
    requires_approval: bool
    approval_reason: str | None

    workflow_name: str
    workflow_version: str
    workflow_result_ready: bool
    errors: list[str]
