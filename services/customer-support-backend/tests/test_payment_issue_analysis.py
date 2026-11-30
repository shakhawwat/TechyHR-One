from app.services.payment_issue_analysis import (
    PaymentIssueAnalysisService,
)


def make_order_context(
    *,
    payment_status: str = "paid",
    total_amount: str = "49.99",
    currency: str = "USD",
) -> list[dict[str, object]]:
    return [
        {
            "order_number": "SO-PAY-001",
            "status": "paid",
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


def test_duplicate_charge_is_eligible_for_review() -> None:
    result = PaymentIssueAnalysisService().evaluate(
        order_context=make_order_context(),
        knowledge_context=[],
        ownership_verified=True,
        customer_message=(
            "I was charged twice for order SO-PAY-001."
        ),
        ticket_subject="Duplicate charge",
        ticket_summary=None,
    )

    assert result.decision == "eligible_for_review"
    assert result.issue_type == "duplicate_charge"
    assert result.payment_provider_review_required is True
    assert result.payment_currency == "USD"
    assert str(result.payment_expected_amount) == "49.99"
    assert result.payment_reported_amount is None


def test_payment_pending_is_information_only() -> None:
    result = PaymentIssueAnalysisService().evaluate(
        order_context=make_order_context(payment_status="pending"),
        knowledge_context=[],
        ownership_verified=True,
        customer_message=(
            "My payment is still pending for order SO-PAY-001."
        ),
        ticket_subject="Payment pending",
        ticket_summary=None,
    )

    assert result.decision == "information_only"
    assert result.issue_type == "payment_pending"
    assert result.payment_provider_review_required is False


def test_chargeback_request_is_not_supported() -> None:
    result = PaymentIssueAnalysisService().evaluate(
        order_context=[],
        knowledge_context=[],
        ownership_verified=False,
        customer_message=(
            "Please file a chargeback and reverse the payment."
        ),
        ticket_subject="Chargeback request",
        ticket_summary=None,
    )

    assert result.decision == "not_supported"
    assert result.issue_type == "unknown"
    assert result.payment_provider_review_required is False
