from app.services.order_lookup import (
    OrderLookupService,
)


def test_extracts_order_number() -> None:
    result = OrderLookupService.extract_reference(
        "Please check order SO-TERM-1001."
    )

    assert result is not None
    assert result.reference_type == "order_number"
    assert result.value == "SO-TERM-1001"


def test_extracts_tracking_number() -> None:
    result = OrderLookupService.extract_reference(
        "Tracking number is trk-obs-2001."
    )

    assert result is not None
    assert result.reference_type == "tracking_number"
    assert result.value == "TRK-OBS-2001"


def test_returns_none_without_reference() -> None:
    result = OrderLookupService.extract_reference(
        "My package has not arrived."
    )

    assert result is None


def test_order_number_has_priority() -> None:
    result = OrderLookupService.extract_reference(
        (
            "Order SO-TERM-1001 uses tracking "
            "TRK-OBS-2001."
        )
    )

    assert result is not None
    assert result.reference_type == "order_number"
    assert result.value == "SO-TERM-1001"


def test_serialized_order_includes_latest_shipment_event() -> None:
    from datetime import UTC, datetime
    from decimal import Decimal
    from types import SimpleNamespace
    from uuid import uuid4

    older_event = SimpleNamespace(
        carrier="Carrier A",
        event_code="PICKED_UP",
        event_status="picked_up",
        event_description="Package collected.",
        event_location="Warehouse",
        occurred_at=datetime(
            2026,
            7,
            13,
            9,
            0,
            tzinfo=UTC,
        ),
        source="test",
        retrieved_at=None,
    )

    latest_event = SimpleNamespace(
        carrier="Carrier A",
        event_code="IN_TRANSIT",
        event_status="in_transit",
        event_description=(
            "Package departed the sorting facility."
        ),
        event_location="Dhaka",
        occurred_at=datetime(
            2026,
            7,
            14,
            10,
            30,
            tzinfo=UTC,
        ),
        source="test",
        retrieved_at=None,
    )

    order = SimpleNamespace(
        id=uuid4(),
        order_number="SO-TEST-1001",
        tracking_number="TRK-TEST-1001",
        status=SimpleNamespace(value="shipped"),
        payment_status=SimpleNamespace(value="paid"),
        fulfillment_status=SimpleNamespace(
            value="fulfilled"
        ),
        currency="USD",
        subtotal_amount=Decimal("100.00"),
        shipping_amount=Decimal("5.00"),
        tax_amount=Decimal("10.00"),
        total_amount=Decimal("115.00"),
        placed_at=None,
        shipped_at=None,
        delivered_at=None,
        cancelled_at=None,
        items=[],
        shipment_events=[
            latest_event,
            older_event,
        ],
    )

    result = OrderLookupService.serialize_order(order)

    assert result["has_carrier_scan"] is True

    latest = result["latest_shipment_event"]

    assert latest is not None
    assert latest["event_code"] == "IN_TRANSIT"
    assert latest["location"] == "Dhaka"


def test_serialized_order_without_events_has_no_scan() -> None:
    from decimal import Decimal
    from types import SimpleNamespace
    from uuid import uuid4

    order = SimpleNamespace(
        id=uuid4(),
        order_number="SO-TEST-2001",
        tracking_number="TRK-TEST-2001",
        status=SimpleNamespace(value="shipped"),
        payment_status=SimpleNamespace(value="paid"),
        fulfillment_status=SimpleNamespace(
            value="fulfilled"
        ),
        currency="USD",
        subtotal_amount=Decimal("50.00"),
        shipping_amount=Decimal("5.00"),
        tax_amount=Decimal("5.00"),
        total_amount=Decimal("60.00"),
        placed_at=None,
        shipped_at=None,
        delivered_at=None,
        cancelled_at=None,
        items=[],
        shipment_events=[],
    )

    result = OrderLookupService.serialize_order(order)

    assert result["has_carrier_scan"] is False
    assert result["latest_shipment_event"] is None


def test_serialized_order_includes_item_prices() -> None:
    from decimal import Decimal
    from types import SimpleNamespace
    from uuid import uuid4

    order = SimpleNamespace(
        id=uuid4(),
        order_number="SO-TEST-3001",
        tracking_number="TRK-TEST-3001",
        status=SimpleNamespace(value="delivered"),
        payment_status=SimpleNamespace(value="paid"),
        fulfillment_status=SimpleNamespace(value="fulfilled"),
        currency="USD",
        subtotal_amount=Decimal("50.00"),
        shipping_amount=Decimal("5.00"),
        tax_amount=Decimal("5.00"),
        total_amount=Decimal("60.00"),
        placed_at=None,
        shipped_at=None,
        delivered_at=None,
        cancelled_at=None,
        items=[
            SimpleNamespace(
                product_name="Test Product",
                sku="SKU-TEST-3001",
                quantity=2,
                unit_price=Decimal("25.00"),
                total_price=Decimal("50.00"),
            )
        ],
        shipment_events=[],
    )

    result = OrderLookupService.serialize_order(order)

    assert result["items"][0]["unit_price"] == "25.00"
    assert result["items"][0]["total_price"] == "50.00"
