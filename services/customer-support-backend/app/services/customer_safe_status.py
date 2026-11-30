from app.models.ticket import TicketCategory, TicketStatus


SAFE_STATUS_LABELS = {
    TicketStatus.OPEN: ("open", "Open"),
    TicketStatus.TRIAGED: ("open", "Open"),
    TicketStatus.ASSIGNED: ("open", "Open"),
    TicketStatus.IN_PROGRESS: ("in_progress", "In progress"),
    TicketStatus.WAITING_FOR_CUSTOMER: ("waiting_for_you", "Waiting for you"),
    TicketStatus.WAITING_FOR_APPROVAL: ("in_progress", "In progress"),
    TicketStatus.RESOLVED: ("resolved", "Resolved"),
    TicketStatus.CLOSED: ("closed", "Closed"),
}


class CustomerSafeStatusService:
    @staticmethod
    def map_status(status: TicketStatus, feedback_state: str | None = None) -> tuple[str, str]:
        if status == TicketStatus.RESOLVED and feedback_state == "eligible":
            return "resolution_proposed", "Resolution proposed"
        return SAFE_STATUS_LABELS[status]

    @staticmethod
    def category_label(category: TicketCategory) -> str:
        return category.value.replace("_", " ").title()
