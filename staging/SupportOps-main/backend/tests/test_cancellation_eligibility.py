from datetime import UTC, datetime

from app.services.cancellation_eligibility import (
    CancellationEligibilityService,
)


NOW = datetime(2026, 7, 16, 12, 0, tzinfo=UTC)


def make_order(
    *,
    status: str = "pending",
    payment_status: str = "pending",
    fulfillment_status: str = "unfulfilled",
    has_carrier_scan: bool = False,
    latest_shipment_event: dict[str, object] | None = None,
    shipped_at: str | None = None,
    delivered_at: str | None = None,
    cancelled_at: str | None = None,
    total_amount: str = "137.98",
) -> dict[str, object]:
    return {
        "id": "order-id",
        "order_number": "SO-CANCEL-1001",
        "status": status,
        "payment_status": payment_status,
        "fulfillment_status": fulfillment_status,
        "currency": "USD",
        "total_amount": total_amount,
        "placed_at": NOW.isoformat(),
        "shipped_at": shipped_at,
        "delivered_at": delivered_at,
        "cancelled_at": cancelled_at,
        "has_carrier_scan": has_carrier_scan,
        "latest_shipment_event": latest_shipment_event,
    }


def make_policy(content: str) -> list[dict[str, object]]:
    return [
        {
            "document_title": "Cancellation Policy",
            "document_version": 1,
            "document_type": "cancellation",
            "content": content,
        }
    ]


def test_missing_verified_order_requires_manual_review() -> None:
    result = CancellationEligibilityService().evaluate(
        order_context=[],
        knowledge_context=[],
        ownership_verified=False,
        evaluated_at=NOW,
    )

    assert result.decision == "manual_review"
    assert "missing_verified_order" in result.reason_codes
    assert result.order_verified is False


def test_already_cancelled_is_not_eligible() -> None:
    result = CancellationEligibilityService().evaluate(
        order_context=[
            make_order(
                status="cancelled",
                fulfillment_status="cancelled",
                payment_status="paid",
            )
        ],
        knowledge_context=[],
        ownership_verified=True,
        evaluated_at=NOW,
    )

    assert result.decision == "not_eligible"
    assert "already_cancelled" in result.reason_codes


def test_already_refunded_is_not_eligible() -> None:
    result = CancellationEligibilityService().evaluate(
        order_context=[
            make_order(
                status="refunded",
                payment_status="refunded",
            )
        ],
        knowledge_context=[],
        ownership_verified=True,
        evaluated_at=NOW,
    )

    assert result.decision == "not_eligible"
    assert "already_refunded" in result.reason_codes


def test_delivered_is_not_eligible() -> None:
    result = CancellationEligibilityService().evaluate(
        order_context=[
            make_order(
                status="delivered",
                delivered_at=NOW.isoformat(),
                payment_status="paid",
            )
        ],
        knowledge_context=[],
        ownership_verified=True,
        evaluated_at=NOW,
    )

    assert result.decision == "not_eligible"
    assert "already_delivered" in result.reason_codes


def test_shipped_is_not_eligible() -> None:
    result = CancellationEligibilityService().evaluate(
        order_context=[
            make_order(
                status="shipped",
                shipped_at=NOW.isoformat(),
                payment_status="paid",
            )
        ],
        knowledge_context=[],
        ownership_verified=True,
        evaluated_at=NOW,
    )

    assert result.decision == "not_eligible"
    assert "shipment_already_started" in result.reason_codes


def test_carrier_scan_present_is_not_eligible() -> None:
    result = CancellationEligibilityService().evaluate(
        order_context=[
            make_order(
                payment_status="paid",
                has_carrier_scan=True,
                latest_shipment_event={
                    "event_code": "PICKED_UP",
                },
            )
        ],
        knowledge_context=[],
        ownership_verified=True,
        evaluated_at=NOW,
    )

    assert result.decision == "not_eligible"
    assert "shipment_already_started" in result.reason_codes


def test_pending_unpaid_pre_fulfillment_is_eligible() -> None:
    result = CancellationEligibilityService().evaluate(
        order_context=[
            make_order(
                status="pending",
                payment_status="pending",
            )
        ],
        knowledge_context=[],
        ownership_verified=True,
        evaluated_at=NOW,
    )

    assert result.decision == "eligible"
    assert result.cancellation_requires_refund is False
    assert result.recommended_refund_amount is None
    assert "pre_fulfillment" in result.reason_codes
    assert "payment_not_captured" in result.reason_codes
    assert result.requires_approval is True


def test_authorized_pre_fulfillment_is_eligible() -> None:
    result = CancellationEligibilityService().evaluate(
        order_context=[
            make_order(
                status="confirmed",
                payment_status="authorized",
            )
        ],
        knowledge_context=[],
        ownership_verified=True,
        evaluated_at=NOW,
    )

    assert result.decision == "eligible"
    assert result.cancellation_requires_refund is True
    assert str(result.recommended_refund_amount) == "137.98"
    assert result.currency == "USD"
    assert "authorized_payment_release_required" in result.reason_codes


def test_paid_pre_fulfillment_is_eligible() -> None:
    result = CancellationEligibilityService().evaluate(
        order_context=[
            make_order(
                status="confirmed",
                payment_status="paid",
            )
        ],
        knowledge_context=[],
        ownership_verified=True,
        evaluated_at=NOW,
    )

    assert result.decision == "eligible"
    assert result.cancellation_requires_refund is True
    assert str(result.recommended_refund_amount) == "137.98"
    assert result.currency == "USD"
    assert "captured_payment_refund_required" in result.reason_codes


def test_failed_payment_pre_fulfillment_is_eligible() -> None:
    result = CancellationEligibilityService().evaluate(
        order_context=[
            make_order(
                status="pending",
                payment_status="failed",
            )
        ],
        knowledge_context=[],
        ownership_verified=True,
        evaluated_at=NOW,
    )

    assert result.decision == "eligible"
    assert result.cancellation_requires_refund is False
    assert "payment_failed" in result.reason_codes
    assert "pre_fulfillment" in result.reason_codes


def test_fulfillment_in_progress_requires_manual_review() -> None:
    result = CancellationEligibilityService().evaluate(
        order_context=[
            make_order(
                payment_status="paid",
                fulfillment_status="processing",
            )
        ],
        knowledge_context=[],
        ownership_verified=True,
        evaluated_at=NOW,
    )

    assert result.decision == "manual_review"
    assert "fulfillment_in_progress" in result.reason_codes


def test_missing_policy_requires_manual_review_when_needed() -> None:
    result = CancellationEligibilityService().evaluate(
        order_context=[
            make_order(
                payment_status="paid",
                fulfillment_status="processing",
            )
        ],
        knowledge_context=[],
        ownership_verified=True,
        evaluated_at=NOW,
    )

    assert result.decision == "manual_review"
    assert "missing_cancellation_policy" in result.reason_codes


def test_unreadable_policy_requires_manual_review() -> None:
    result = CancellationEligibilityService().evaluate(
        order_context=[
            make_order(
                payment_status="paid",
                fulfillment_status="processing",
            )
        ],
        knowledge_context=make_policy(
            "Support team review applies to this request."
        ),
        ownership_verified=True,
        evaluated_at=NOW,
    )

    assert result.decision == "manual_review"
    assert "policy_not_machine_readable" in result.reason_codes
    assert result.policy_verified is True


def test_to_dict_serializes_json_safe_values() -> None:
    result = CancellationEligibilityService().evaluate(
        order_context=[
            make_order(
                status="confirmed",
                payment_status="paid",
            )
        ],
        knowledge_context=[],
        ownership_verified=True,
        evaluated_at=NOW,
    )

    payload = result.to_dict()

    assert payload["decision"] == "eligible"
    assert payload["reason_codes"] == [
        "verified_order",
        "pre_fulfillment",
        "captured_payment_refund_required",
    ]
    assert payload["recommended_refund_amount"] == "137.98"
    assert payload["currency"] == "USD"


def test_every_eligible_result_requires_approval() -> None:
    scenarios = [
        make_order(
            status="pending",
            payment_status="pending",
        ),
        make_order(
            status="confirmed",
            payment_status="authorized",
        ),
        make_order(
            status="confirmed",
            payment_status="paid",
        ),
        make_order(
            status="pending",
            payment_status="failed",
        ),
    ]

    for order in scenarios:
        result = CancellationEligibilityService().evaluate(
            order_context=[order],
            knowledge_context=[],
            ownership_verified=True,
            evaluated_at=NOW,
        )

        assert result.decision == "eligible"
        assert result.requires_approval is True
