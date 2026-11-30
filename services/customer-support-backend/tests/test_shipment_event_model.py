from datetime import UTC, datetime

from app.models.shipment_event import ShipmentEvent


def test_shipment_event_model_fields() -> None:
    occurred_at = datetime(
        2026,
        7,
        14,
        12,
        30,
        tzinfo=UTC,
    )

    event = ShipmentEvent(
        tracking_number="TRK-TEST-1001",
        carrier="Test Carrier",
        event_code="IN_TRANSIT",
        event_status="in_transit",
        event_description=(
            "Package departed the sorting facility."
        ),
        event_location="Dhaka",
        occurred_at=occurred_at,
        source="manual",
    )

    assert event.tracking_number == "TRK-TEST-1001"
    assert event.carrier == "Test Carrier"
    assert event.event_status == "in_transit"
    assert event.occurred_at == occurred_at
    assert event.source == "manual"
