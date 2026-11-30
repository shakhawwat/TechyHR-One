from app.models.ticket import TicketStatus
from app.services.customer_safe_status import CustomerSafeStatusService


def test_resolved_eligible_maps_to_resolution_proposed_for_customers() -> None:
    assert CustomerSafeStatusService.map_status(
        TicketStatus.RESOLVED,
        "eligible",
    ) == ("resolution_proposed", "Resolution proposed")
    assert CustomerSafeStatusService.map_status(
        TicketStatus.RESOLVED,
        "requested",
    ) == ("resolved", "Resolved")
