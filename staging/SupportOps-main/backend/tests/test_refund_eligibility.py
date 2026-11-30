from datetime import UTC, datetime, timedelta

from app.services.refund_eligibility import (
    RefundEligibilityService,
)


NOW = datetime(
    2026,
    7,
    15,
    12,
    0,
    tzinfo=UTC,
)


def make_order(
    *,
    age_days: int = 10,
    payment_status: str = "paid",
    status: str = "delivered",
) -> dict[str, object]:
    return {
        "id": "order-id",
        "order_number": "SO-REFUND-1001",
        "status": status,
        "payment_status": payment_status,
        "currency": "USD",
        "total_amount": "137.98",
        "placed_at": (
            NOW - timedelta(days=age_days)
        ).isoformat(),
    }


def make_policy(
    content: str = (
        "Customers may request a refund within "
        "30 days of purchase."
    ),
) -> list[dict[str, object]]:
    return [
        {
            "document_title": "Refund Policy",
            "document_version": 1,
            "content": content,
        }
    ]


def test_eligible_paid_order_within_window() -> None:
    result = RefundEligibilityService().evaluate(
        order_context=[make_order()],
        knowledge_context=make_policy(),
        ownership_verified=True,
        evaluated_at=NOW,
    )

    assert result.decision == "eligible"
    assert str(result.recommended_amount) == "137.98"
    assert result.currency == "USD"
    assert result.requires_approval is True
    assert result.order_verified is True
    assert result.policy_verified is True


def test_order_outside_window_is_not_eligible() -> None:
    result = RefundEligibilityService().evaluate(
        order_context=[
            make_order(age_days=45)
        ],
        knowledge_context=make_policy(),
        ownership_verified=True,
        evaluated_at=NOW,
    )

    assert result.decision == "not_eligible"
    assert "outside_refund_window" in (
        result.reason_codes
    )


def test_missing_verified_order_requires_review() -> None:
    result = RefundEligibilityService().evaluate(
        order_context=[],
        knowledge_context=make_policy(),
        ownership_verified=False,
        evaluated_at=NOW,
    )

    assert result.decision == "manual_review"
    assert "missing_verified_order" in (
        result.reason_codes
    )


def test_missing_policy_requires_review() -> None:
    result = RefundEligibilityService().evaluate(
        order_context=[make_order()],
        knowledge_context=[],
        ownership_verified=True,
        evaluated_at=NOW,
    )

    assert result.decision == "manual_review"
    assert "missing_refund_policy" in (
        result.reason_codes
    )


def test_pending_payment_is_not_eligible() -> None:
    result = RefundEligibilityService().evaluate(
        order_context=[
            make_order(payment_status="pending")
        ],
        knowledge_context=make_policy(),
        ownership_verified=True,
        evaluated_at=NOW,
    )

    assert result.decision == "not_eligible"
    assert "payment_not_captured" in result.reason_codes


def test_already_refunded_is_not_eligible() -> None:
    result = RefundEligibilityService().evaluate(
        order_context=[
            make_order(
                payment_status="refunded",
                status="refunded",
            )
        ],
        knowledge_context=make_policy(),
        ownership_verified=True,
        evaluated_at=NOW,
    )

    assert result.decision == "not_eligible"
    assert "already_refunded" in (
        result.reason_codes
    )


def test_partially_refunded_requires_review() -> None:
    result = RefundEligibilityService().evaluate(
        order_context=[
            make_order(
                payment_status=(
                    "partially_refunded"
                )
            )
        ],
        knowledge_context=make_policy(),
        ownership_verified=True,
        evaluated_at=NOW,
    )

    assert result.decision == "manual_review"
    assert "remaining_balance_unknown" in (
        result.reason_codes
    )
