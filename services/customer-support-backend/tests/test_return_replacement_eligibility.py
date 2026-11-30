from datetime import UTC, datetime, timedelta

from app.services.return_replacement_eligibility import (
    ReturnReplacementEligibilityService,
)


NOW = datetime(2026, 7, 16, 12, 0, tzinfo=UTC)


def make_order(
    *,
    age_days: int = 5,
    status: str = "delivered",
    payment_status: str = "paid",
    fulfillment_status: str = "fulfilled",
    delivered_at: str | None = None,
    replacement_inventory_verified: bool = False,
    total_amount: str = "137.98",
) -> dict[str, object]:
    return {
        "id": "order-id",
        "order_number": "SO-RETURN-1001",
        "status": status,
        "payment_status": payment_status,
        "fulfillment_status": fulfillment_status,
        "currency": "USD",
        "total_amount": total_amount,
        "placed_at": (NOW - timedelta(days=age_days + 2)).isoformat(),
        "delivered_at": (
            delivered_at
            or (NOW - timedelta(days=age_days)).isoformat()
        ),
        "items": [
            {
                "product_name": "Blue Hoodie",
                "sku": "SKU-BLUE-HOODIE",
                "quantity": 2,
                "unit_price": "25.00",
                "total_price": "50.00",
            }
        ],
        "replacement_inventory_verified": (
            replacement_inventory_verified
        ),
    }


def make_policy(
    content: str = (
        "Items may be returned or replaced within 30 days of delivery.\n"
        "Damaged items are eligible for return or replacement within 30 days "
        "of delivery.\n"
        "Photo evidence is not required for the initial eligibility "
        "recommendation."
    ),
) -> list[dict[str, object]]:
    return [
        {
            "document_title": "Return Policy",
            "document_version": 1,
            "document_type": "return",
            "content": content,
        }
    ]


def test_damaged_item_is_eligible_for_review() -> None:
    result = ReturnReplacementEligibilityService().evaluate(
        order_context=[make_order()],
        knowledge_context=make_policy(),
        ownership_verified=True,
        customer_message=(
            "I received a damaged item in order SO-RETURN-123."
        ),
        ticket_subject="Damaged item replacement",
        evaluated_at=NOW,
    )

    assert result.decision == "eligible"
    assert result.recommended_resolution == "return_or_replacement"
    assert result.issue_type == "damaged"
    assert result.order_verified is True
    assert result.items_verified is True
    assert result.policy_verified is True
    assert result.return_window_days == 30
    assert result.days_since_delivery == 5
    assert result.refund_may_be_required is True
    assert result.replacement_inventory_verified is False
    assert result.currency == "USD"
    assert str(result.estimated_refund_amount) == "50.00"
    assert "issue_damaged" in result.reason_codes
    assert "replacement_inventory_unverified" in result.reason_codes


def test_inventory_verified_prefers_replacement() -> None:
    result = ReturnReplacementEligibilityService().evaluate(
        order_context=[
            make_order(
                replacement_inventory_verified=True,
            )
        ],
        knowledge_context=make_policy(),
        ownership_verified=True,
        customer_message=(
            "I received the wrong Blue Hoodie in order "
            "SO-RETURN-1001."
        ),
        ticket_subject="Wrong item replacement",
        evaluated_at=NOW,
    )

    assert result.decision == "eligible"
    assert result.recommended_resolution == "replacement"
    assert result.refund_may_be_required is False
    assert result.replacement_inventory_verified is True
    assert "replacement_recommended" in result.reason_codes


def test_change_of_mind_prefers_return() -> None:
    result = ReturnReplacementEligibilityService().evaluate(
        order_context=[make_order()],
        knowledge_context=make_policy(),
        ownership_verified=True,
        customer_message=(
            "I changed my mind and want to return order "
            "SO-RETURN-1001."
        ),
        ticket_subject="Return request",
        evaluated_at=NOW,
    )

    assert result.decision == "eligible"
    assert result.recommended_resolution == "return"
    assert result.issue_type == "change_of_mind"
    assert result.refund_may_be_required is True
    assert "return_recommended" in result.reason_codes


def test_outside_window_is_not_eligible() -> None:
    result = ReturnReplacementEligibilityService().evaluate(
        order_context=[make_order(age_days=45)],
        knowledge_context=make_policy(),
        ownership_verified=True,
        customer_message=(
            "I changed my mind and want to return order "
            "SO-RETURN-1001."
        ),
        ticket_subject="Return request",
        evaluated_at=NOW,
    )

    assert result.decision == "not_eligible"
    assert "outside_return_window" in result.reason_codes


def test_missing_policy_requires_review() -> None:
    result = ReturnReplacementEligibilityService().evaluate(
        order_context=[make_order()],
        knowledge_context=[],
        ownership_verified=True,
        customer_message=(
            "I received a damaged item in order SO-RETURN-1001."
        ),
        ticket_subject="Damaged item replacement",
        evaluated_at=NOW,
    )

    assert result.decision == "manual_review"
    assert "missing_return_policy" in result.reason_codes


def test_unknown_issue_requires_review() -> None:
    result = ReturnReplacementEligibilityService().evaluate(
        order_context=[make_order()],
        knowledge_context=make_policy(),
        ownership_verified=True,
        customer_message="Please help with my order.",
        ticket_subject="Need assistance",
        evaluated_at=NOW,
    )

    assert result.decision == "manual_review"
    assert "issue_not_classified" in result.reason_codes
