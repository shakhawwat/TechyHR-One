from dataclasses import FrozenInstanceError
from datetime import UTC, datetime, timedelta

import pytest

from app.services.escalation_routing import (
    EscalationRoutingResult,
    EscalationRoutingService,
)


SERVICE = EscalationRoutingService()
TICKET_CREATED_AT = datetime(2026, 7, 15, 12, 0, tzinfo=UTC)
EVALUATED_AT = datetime(2026, 7, 15, 13, 0, tzinfo=UTC)
LATE_EVALUATED_AT = datetime(2026, 7, 15, 14, 30, tzinfo=UTC)


def make_order_context(
    *,
    payment_status: str = "paid",
    total_amount: str = "49.99",
    currency: str = "USD",
) -> list[dict[str, object]]:
    return [
        {
            "order_number": "SO-UNIT-001",
            "status": "confirmed",
            "payment_status": payment_status,
            "fulfillment_status": "fulfilled",
            "currency": currency,
            "total_amount": total_amount,
            "item_count": 1,
            "items": [
                {
                    "product_name": "Test Item",
                    "sku": "SKU-001",
                    "quantity": 1,
                    "unit_price": "49.99",
                    "total_price": "49.99",
                }
            ],
        }
    ]


def make_routing_kwargs(
    *,
    intent: str = "general_support",
    risk_level: str = "low",
    requires_approval: bool = False,
    approval_status: str | None = None,
    ticket_priority: str | None = "normal",
    ticket_created_at: datetime | str | None = TICKET_CREATED_AT,
    evaluated_at: datetime | None = EVALUATED_AT,
    refund_eligibility: dict[str, object] | None = None,
    cancellation_eligibility: dict[str, object] | None = None,
    return_replacement_eligibility: dict[str, object] | None = None,
    payment_issue_analysis: dict[str, object] | None = None,
    order_context: list[dict[str, object]] | None = None,
    triggering_message: str = "Customer message",
) -> dict[str, object]:
    return {
        "intent": intent,
        "risk_level": risk_level,
        "requires_approval": requires_approval,
        "approval_status": approval_status,
        "ticket_priority": ticket_priority,
        "ticket_created_at": ticket_created_at,
        "evaluated_at": evaluated_at,
        "refund_eligibility": refund_eligibility,
        "cancellation_eligibility": cancellation_eligibility,
        "return_replacement_eligibility": (
            return_replacement_eligibility
        ),
        "payment_issue_analysis": payment_issue_analysis,
        "order_context": (
            make_order_context()
            if order_context is None
            else order_context
        ),
        "triggering_message": triggering_message,
    }


def assert_routing(
    result: EscalationRoutingResult,
    *,
    handoff_type: str,
    queue: str,
    priority: str,
    requires_human: bool,
    requires_supervisor: bool,
    sla_minutes: int | None,
) -> None:
    assert result.handoff_type == handoff_type
    assert result.queue == queue
    assert result.priority == priority
    assert result.requires_human is requires_human
    assert result.requires_supervisor is requires_supervisor
    assert result.sla_minutes == sla_minutes


def test_payment_issue_routing_matrix() -> None:
    cases = [
        (
            "unauthorized-charge",
            make_routing_kwargs(
                intent="payment_issue",
                risk_level="high",
                requires_approval=True,
                payment_issue_analysis={
                    "decision": "eligible_for_review",
                    "issue_type": "unauthorized_charge",
                    "reason_codes": ["matched:unauthorized_charge"],
                    "payment_provider_review_required": True,
                    "requires_supervisor": True,
                },
                evaluated_at=TICKET_CREATED_AT + timedelta(minutes=10),
            ),
            {
                "handoff_type": "urgent_handoff",
                "queue": "fraud_review",
                "priority": "urgent",
                "requires_human": True,
                "requires_supervisor": True,
                "sla_minutes": 15,
                "due_at": TICKET_CREATED_AT + timedelta(minutes=15),
                "breached": False,
            },
        ),
        (
            "duplicate-charge",
            make_routing_kwargs(
                intent="payment_issue",
                risk_level="high",
                requires_approval=True,
                payment_issue_analysis={
                    "decision": "eligible_for_review",
                    "issue_type": "duplicate_charge",
                    "reason_codes": ["matched:duplicate_charge"],
                    "payment_provider_review_required": True,
                },
            ),
            {
                "handoff_type": "priority_handoff",
                "queue": "payment_risk",
                "priority": "high",
                "requires_human": True,
                "requires_supervisor": False,
                "sla_minutes": 120,
                "due_at": TICKET_CREATED_AT + timedelta(minutes=120),
                "breached": False,
            },
        ),
        (
            "incorrect-amount",
            make_routing_kwargs(
                intent="payment_issue",
                risk_level="high",
                requires_approval=True,
                payment_issue_analysis={
                    "decision": "eligible_for_review",
                    "issue_type": "incorrect_amount",
                    "reason_codes": ["matched:incorrect_amount"],
                    "payment_provider_review_required": True,
                },
            ),
            {
                "handoff_type": "priority_handoff",
                "queue": "billing_support",
                "priority": "high",
                "requires_human": True,
                "requires_supervisor": False,
                "sla_minutes": 120,
                "due_at": TICKET_CREATED_AT + timedelta(minutes=120),
                "breached": False,
            },
        ),
        (
            "charged-after-cancellation",
            make_routing_kwargs(
                intent="payment_issue",
                risk_level="high",
                requires_approval=True,
                payment_issue_analysis={
                    "decision": "eligible_for_review",
                    "issue_type": "charged_after_cancellation",
                    "reason_codes": ["matched:charged_after_cancellation"],
                    "payment_provider_review_required": True,
                    "requires_supervisor": True,
                },
            ),
            {
                "handoff_type": "priority_handoff",
                "queue": "payment_risk",
                "priority": "high",
                "requires_human": True,
                "requires_supervisor": True,
                "sla_minutes": 120,
                "due_at": TICKET_CREATED_AT + timedelta(minutes=120),
                "breached": False,
            },
        ),
        (
            "payment-failed-provider-review",
            make_routing_kwargs(
                intent="payment_issue",
                risk_level="high",
                requires_approval=True,
                payment_issue_analysis={
                    "decision": "eligible_for_review",
                    "issue_type": "payment_failed",
                    "reason_codes": ["matched:payment_failed"],
                    "payment_provider_review_required": True,
                },
            ),
            {
                "handoff_type": "priority_handoff",
                "queue": "payment_risk",
                "priority": "high",
                "requires_human": True,
                "requires_supervisor": False,
                "sla_minutes": 120,
                "due_at": TICKET_CREATED_AT + timedelta(minutes=120),
                "breached": False,
            },
        ),
        (
            "declined-payment-info-only",
            make_routing_kwargs(
                intent="payment_issue",
                risk_level="low",
                requires_approval=False,
                payment_issue_analysis={
                    "decision": "information_only",
                    "issue_type": "declined_payment",
                    "reason_codes": ["matched:declined_payment"],
                    "payment_provider_review_required": False,
                },
            ),
            {
                "handoff_type": "no_handoff",
                "queue": "billing_support",
                "priority": "normal",
                "requires_human": False,
                "requires_supervisor": False,
                "sla_minutes": None,
                "due_at": None,
                "breached": False,
            },
        ),
        (
            "payment-pending-info-only",
            make_routing_kwargs(
                intent="payment_issue",
                risk_level="low",
                requires_approval=False,
                payment_issue_analysis={
                    "decision": "information_only",
                    "issue_type": "payment_pending",
                    "reason_codes": ["matched:payment_pending"],
                    "payment_provider_review_required": False,
                },
            ),
            {
                "handoff_type": "no_handoff",
                "queue": "billing_support",
                "priority": "normal",
                "requires_human": False,
                "requires_supervisor": False,
                "sla_minutes": None,
                "due_at": None,
                "breached": False,
            },
        ),
        (
            "payment-pending-stale",
            make_routing_kwargs(
                intent="payment_issue",
                risk_level="low",
                requires_approval=False,
                payment_issue_analysis={
                    "decision": "information_only",
                    "issue_type": "payment_pending",
                    "reason_codes": ["matched:payment_pending"],
                    "payment_provider_review_required": False,
                },
                ticket_created_at=TICKET_CREATED_AT,
                evaluated_at=LATE_EVALUATED_AT,
            ),
            {
                "handoff_type": "priority_handoff",
                "queue": "billing_support",
                "priority": "high",
                "requires_human": True,
                "requires_supervisor": False,
                "sla_minutes": 120,
                "due_at": TICKET_CREATED_AT + timedelta(minutes=120),
                "breached": True,
            },
        ),
    ]

    for _, kwargs, expected in cases:
        result = SERVICE.evaluate(**kwargs)
        assert_routing(
            result,
            handoff_type=expected["handoff_type"],
            queue=expected["queue"],
            priority=expected["priority"],
            requires_human=expected["requires_human"],
            requires_supervisor=expected["requires_supervisor"],
            sla_minutes=expected["sla_minutes"],
        )
        assert result.due_at == expected["due_at"]
        assert result.breached is expected["breached"]


def test_refund_cancellation_return_and_shipping_matrix() -> None:
    cases = [
        (
            "refund-eligible",
            make_routing_kwargs(
                intent="refund_request",
                risk_level="high",
                requires_approval=True,
                refund_eligibility={
                    "decision": "eligible",
                    "reason_codes": ["verified_paid_order"],
                },
            ),
            {
                "handoff_type": "standard_handoff",
                "queue": "refund_review",
                "priority": "normal",
                "requires_human": True,
                "requires_supervisor": False,
                "sla_minutes": 240,
            },
        ),
        (
            "refund-ineligible",
            make_routing_kwargs(
                intent="refund_request",
                risk_level="high",
                requires_approval=True,
                refund_eligibility={
                    "decision": "not_eligible",
                    "reason_codes": ["outside_refund_window"],
                },
            ),
            {
                "handoff_type": "standard_handoff",
                "queue": "refund_review",
                "priority": "normal",
                "requires_human": True,
                "requires_supervisor": False,
                "sla_minutes": 240,
            },
        ),
        (
            "refund-manual-review",
            make_routing_kwargs(
                intent="refund_request",
                risk_level="high",
                requires_approval=True,
                refund_eligibility={
                    "decision": "manual_review",
                    "reason_codes": ["missing_refund_policy"],
                },
            ),
            {
                "handoff_type": "supervisor_handoff",
                "queue": "supervisor_review",
                "priority": "high",
                "requires_human": True,
                "requires_supervisor": True,
                "sla_minutes": 60,
            },
        ),
        (
            "cancellation-eligible",
            make_routing_kwargs(
                intent="cancellation_request",
                risk_level="high",
                requires_approval=True,
                cancellation_eligibility={
                    "decision": "eligible",
                    "reason_codes": ["payment_not_captured"],
                },
            ),
            {
                "handoff_type": "standard_handoff",
                "queue": "general_support",
                "priority": "normal",
                "requires_human": True,
                "requires_supervisor": False,
                "sla_minutes": 240,
            },
        ),
        (
            "cancellation-manual-review",
            make_routing_kwargs(
                intent="cancellation_request",
                risk_level="high",
                requires_approval=True,
                cancellation_eligibility={
                    "decision": "manual_review",
                    "reason_codes": ["missing_cancellation_policy"],
                },
            ),
            {
                "handoff_type": "supervisor_handoff",
                "queue": "supervisor_review",
                "priority": "high",
                "requires_human": True,
                "requires_supervisor": True,
                "sla_minutes": 60,
            },
        ),
        (
            "return-eligible",
            make_routing_kwargs(
                intent="return_replacement_request",
                risk_level="high",
                requires_approval=True,
                return_replacement_eligibility={
                    "decision": "eligible",
                    "reason_codes": ["return_replacement_review"],
                },
            ),
            {
                "handoff_type": "standard_handoff",
                "queue": "returns_team",
                "priority": "normal",
                "requires_human": True,
                "requires_supervisor": False,
                "sla_minutes": 240,
            },
        ),
        (
            "return-manual-review",
            make_routing_kwargs(
                intent="return_replacement_request",
                risk_level="high",
                requires_approval=True,
                return_replacement_eligibility={
                    "decision": "manual_review",
                    "reason_codes": ["missing_return_policy"],
                },
            ),
            {
                "handoff_type": "supervisor_handoff",
                "queue": "supervisor_review",
                "priority": "high",
                "requires_human": True,
                "requires_supervisor": True,
                "sla_minutes": 60,
            },
        ),
        (
            "shipping-info-only",
            make_routing_kwargs(
                intent="shipping_issue",
                risk_level="low",
                requires_approval=False,
                order_context=[
                    {
                        "order_number": "SO-UNIT-002",
                        "latest_shipment_event": {
                            "status": "in_transit",
                        },
                        "has_carrier_scan": True,
                    }
                ],
            ),
            {
                "handoff_type": "no_handoff",
                "queue": "shipping_support",
                "priority": "normal",
                "requires_human": False,
                "requires_supervisor": False,
                "sla_minutes": None,
            },
        ),
    ]

    for _, kwargs, expected in cases:
        result = SERVICE.evaluate(**kwargs)
        assert_routing(
            result,
            handoff_type=expected["handoff_type"],
            queue=expected["queue"],
            priority=expected["priority"],
            requires_human=expected["requires_human"],
            requires_supervisor=expected["requires_supervisor"],
            sla_minutes=expected["sla_minutes"],
        )


def test_missing_evidence_and_fallback_matrix() -> None:
    cases = [
        (
            "missing-verified-order",
            make_routing_kwargs(
                intent="payment_issue",
                risk_level="high",
                requires_approval=True,
                order_context=[],
                payment_issue_analysis={
                    "decision": "manual_review",
                    "issue_type": "unknown",
                    "reason_codes": ["missing_verified_order"],
                    "payment_provider_review_required": True,
                },
            ),
            {
                "handoff_type": "priority_handoff",
                "queue": "supervisor_review",
                "priority": "high",
                "requires_human": True,
                "requires_supervisor": True,
                "sla_minutes": 120,
            },
        ),
        (
            "missing-refund-policy",
            make_routing_kwargs(
                intent="refund_request",
                risk_level="high",
                requires_approval=True,
                refund_eligibility={
                    "decision": "manual_review",
                    "reason_codes": ["missing_refund_policy"],
                },
            ),
            {
                "handoff_type": "supervisor_handoff",
                "queue": "supervisor_review",
                "priority": "high",
                "requires_human": True,
                "requires_supervisor": True,
                "sla_minutes": 60,
            },
        ),
        (
            "unreadable-policy",
            make_routing_kwargs(
                intent="cancellation_request",
                risk_level="high",
                requires_approval=True,
                cancellation_eligibility={
                    "decision": "manual_review",
                    "reason_codes": ["policy_not_machine_readable"],
                },
            ),
            {
                "handoff_type": "supervisor_handoff",
                "queue": "supervisor_review",
                "priority": "high",
                "requires_human": True,
                "requires_supervisor": True,
                "sla_minutes": 60,
            },
        ),
        (
            "unmapped-high-risk",
            make_routing_kwargs(
                intent="complaint",
                risk_level="high",
                requires_approval=True,
            ),
            {
                "handoff_type": "priority_handoff",
                "queue": "supervisor_review",
                "priority": "high",
                "requires_human": True,
                "requires_supervisor": True,
                "sla_minutes": 120,
            },
        ),
        (
            "low-risk-information-only",
            make_routing_kwargs(
                intent="general_support",
                risk_level="low",
                requires_approval=False,
            ),
            {
                "handoff_type": "no_handoff",
                "queue": "general_support",
                "priority": "normal",
                "requires_human": False,
                "requires_supervisor": False,
                "sla_minutes": None,
            },
        ),
        (
            "safe-supervisor-fallback",
            make_routing_kwargs(
                intent="general_support",
                risk_level="medium",
                requires_approval=False,
                order_context=[],
            ),
            {
                "handoff_type": "supervisor_handoff",
                "queue": "supervisor_review",
                "priority": "high",
                "requires_human": True,
                "requires_supervisor": True,
                "sla_minutes": 60,
            },
        ),
    ]

    for _, kwargs, expected in cases:
        result = SERVICE.evaluate(**kwargs)
        assert_routing(
            result,
            handoff_type=expected["handoff_type"],
            queue=expected["queue"],
            priority=expected["priority"],
            requires_human=expected["requires_human"],
            requires_supervisor=expected["requires_supervisor"],
            sla_minutes=expected["sla_minutes"],
        )


def test_sla_and_timestamps_matrix() -> None:
    refund_case = make_routing_kwargs(
        intent="refund_request",
        risk_level="high",
        requires_approval=True,
        refund_eligibility={
            "decision": "eligible",
            "reason_codes": ["verified_paid_order"],
        },
    )

    unauthorized_case = make_routing_kwargs(
        intent="payment_issue",
        risk_level="high",
        requires_approval=True,
        ticket_priority="urgent",
        payment_issue_analysis={
            "decision": "eligible_for_review",
            "issue_type": "unauthorized_charge",
            "reason_codes": ["matched:unauthorized_charge"],
            "payment_provider_review_required": True,
            "requires_supervisor": True,
        },
    )

    result = SERVICE.evaluate(**refund_case)
    assert result.due_at == TICKET_CREATED_AT + timedelta(minutes=240)
    assert result.breached is False

    urgent_refund = SERVICE.evaluate(
        **{
            **refund_case,
            "ticket_priority": "urgent",
        }
    )
    assert urgent_refund.handoff_type == "standard_handoff"
    assert urgent_refund.priority == "urgent"
    assert urgent_refund.sla_minutes == 60

    urgent_unauthorized = SERVICE.evaluate(**unauthorized_case)
    assert urgent_unauthorized.handoff_type == "urgent_handoff"
    assert urgent_unauthorized.priority == "urgent"
    assert urgent_unauthorized.sla_minutes == 15
    assert urgent_unauthorized.due_at == (
        TICKET_CREATED_AT + timedelta(minutes=15)
    )

    naive_result = SERVICE.evaluate(
        **{
            **refund_case,
            "ticket_created_at": datetime(2026, 7, 15, 12, 0),
            "evaluated_at": datetime(2026, 7, 15, 13, 0),
        }
    )
    assert naive_result.due_at.tzinfo == UTC

    missing_timestamp = SERVICE.evaluate(
        **{
            **refund_case,
            "ticket_created_at": None,
        }
    )
    assert missing_timestamp.due_at is None
    assert "missing_ticket_timestamp" in missing_timestamp.reason_codes

    before_deadline = SERVICE.evaluate(
        **{
            **refund_case,
            "evaluated_at": datetime(2026, 7, 15, 15, 59, tzinfo=UTC),
        }
    )
    assert before_deadline.breached is False

    after_deadline = SERVICE.evaluate(
        **{
            **refund_case,
            "evaluated_at": datetime(2026, 7, 15, 16, 1, tzinfo=UTC),
        }
    )
    assert after_deadline.breached is True

    no_handoff = SERVICE.evaluate(
            **{
                "intent": "general_support",
                "risk_level": "low",
                "requires_approval": False,
                "approval_status": None,
                "ticket_priority": "normal",
                "ticket_created_at": TICKET_CREATED_AT,
                "evaluated_at": EVALUATED_AT,
            "order_context": [],
            "triggering_message": "Customer message",
        }
    )
    assert no_handoff.sla_minutes is None
    assert no_handoff.due_at is None
    assert no_handoff.breached is False

    assert urgent_unauthorized.due_at == (
        TICKET_CREATED_AT + timedelta(minutes=15)
    )


def test_serialization_immutability_and_repeatability() -> None:
    result = SERVICE.evaluate(
        **make_routing_kwargs(
            intent="refund_request",
            risk_level="high",
            requires_approval=True,
            refund_eligibility={
                "decision": "eligible",
                "reason_codes": ["verified_paid_order"],
            },
        )
    )

    payload = result.to_dict()

    assert isinstance(payload["reason_codes"], list)
    assert isinstance(payload["due_at"], str)

    with pytest.raises(FrozenInstanceError):
        result.handoff_type = "no_handoff"  # type: ignore[misc]

    repeat_one = SERVICE.evaluate(
        **make_routing_kwargs(
            intent="refund_request",
            risk_level="high",
            requires_approval=True,
            refund_eligibility={
                "decision": "eligible",
                "reason_codes": ["verified_paid_order"],
            },
        )
    )
    repeat_two = SERVICE.evaluate(
        **make_routing_kwargs(
            intent="refund_request",
            risk_level="high",
            requires_approval=True,
            refund_eligibility={
                "decision": "eligible",
                "reason_codes": ["verified_paid_order"],
            },
        )
    )

    assert repeat_one == repeat_two
    assert repeat_one.to_dict() == repeat_two.to_dict()


def test_medium_shipping_information_path_requires_no_handoff() -> None:
    service = EscalationRoutingService()

    result = service.evaluate(
        intent="shipping_issue",
        risk_level="medium",
        requires_approval=False,
        approval_status=None,
        ticket_priority="normal",
        ticket_created_at="2026-07-16T08:00:00+00:00",
        evaluated_at=datetime(
            2026,
            7,
            16,
            8,
            30,
            tzinfo=UTC,
        ),
        order_context=[],
    )

    assert result.handoff_type == "no_handoff"
    assert result.queue == "shipping_support"
    assert result.requires_human is False
    assert result.requires_supervisor is False
    assert result.sla_minutes is None
    assert result.due_at is None
    assert result.breached is False
    assert (
        "automated_information_path"
        in result.reason_codes
    )
