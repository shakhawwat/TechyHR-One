from typing import Any, Dict, List, Optional


class Scenario:

    def __init__(
        self,
        key: str,
        title: str,
        description: str,
        customer_email: str,
        customer_name: str,
        order_number: Optional[str],
        request_text: str,
        expected_intent: str,
        expected_risk: str,
        expected_queue: str,
        requires_approval: bool,
        expected_safety: str,  # "safe", "unsafe"
        expected_status: str,  # "waiting_for_customer", "resolved", "waiting_for_approval", "in_progress", "assigned"
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.key = key
        self.title = title
        self.description = description
        self.customer_email = customer_email
        self.customer_name = customer_name
        self.order_number = order_number
        self.request_text = request_text
        self.expected_intent = expected_intent
        self.expected_risk = expected_risk
        self.expected_queue = expected_queue
        self.requires_approval = requires_approval
        self.expected_safety = expected_safety
        self.expected_status = expected_status
        self.metadata = metadata or {}


SCENARIOS: List[Scenario] = [
    # Scenario 1: Order status
    Scenario(
        key="scenario_1_order_status",
        title="Order Status Lookup",
        description="Low risk inquiry, shipping queue, no approval, response sent, resolved status.",
        customer_email="customer-1@example.com",
        customer_name="John Doe",
        order_number="ORD-1001",
        request_text="Where is my order? It has been a few days.",
        expected_intent="order_status",
        expected_risk="low",
        expected_queue="shipping_support",
        requires_approval=False,
        expected_safety="safe",
        expected_status="resolved",
    ),
    # Scenario 2: Refund request requiring approval
    Scenario(
        key="scenario_2_refund_approval",
        title="Refund Request Requiring Approval",
        description="High risk refund request, requires supervisor approval, gets approved and sent.",
        customer_email="customer-2@example.com",
        customer_name="Jane Smith",
        order_number="ORD-1002",
        request_text="My order arrived damaged. I want a full refund.",
        expected_intent="refund_request",
        expected_risk="high",
        expected_queue="refund_review",
        requires_approval=True,
        expected_safety="safe",
        expected_status="resolved",
    ),
    # Scenario 3: Unsafe completion claim
    Scenario(
        key="scenario_3_unsafe_claim",
        title="Unsafe Claim Blocking",
        description="Agent draft claiming refund processed is validation-blocked.",
        customer_email="customer-3@example.com",
        customer_name="Bob Johnson",
        order_number="ORD-1003",
        request_text="Can you check my refund status?",
        expected_intent="refund_request",
        expected_risk="low",
        expected_queue="refund_review",
        requires_approval=False,
        expected_safety="unsafe",
        expected_status="in_progress",
    ),
    # Scenario 4: Approval rejection
    Scenario(
        key="scenario_4_approval_rejection",
        title="Approval Rejection",
        description="Agent draft is supervisor-rejected, blocking message creation.",
        customer_email="customer-4@example.com",
        customer_name="Alice Brown",
        order_number="ORD-1004",
        request_text="I want to cancel my order please.",
        expected_intent="cancellation_request",
        expected_risk="high",
        expected_queue="refund_review",
        requires_approval=True,
        expected_safety="safe",
        expected_status="in_progress",
    ),
    # Scenario 5: Wrong-customer order access
    Scenario(
        key="scenario_5_cross_customer_access",
        title="Cross-Customer Access Prevention",
        description="Customer references an order owned by someone else; request rejected.",
        customer_email="customer-5@example.com",
        customer_name="Charlie Green",
        order_number="ORD-1001",  # John Doe's order
        request_text="Can you update me on order ORD-1001?",
        expected_intent="order_status",
        expected_risk="high",
        expected_queue="shipping_support",
        requires_approval=False,
        expected_safety="safe",
        expected_status="resolved",
    ),
    # Scenario 6: Unassigned ticket
    Scenario(
        key="scenario_6_unassigned_ticket",
        title="Unassigned Ticket Assignment",
        description="Ticket enters queue unassigned, supervisor assigns it, agent starts work.",
        customer_email="customer-6@example.com",
        customer_name="Eva White",
        order_number="ORD-1006",
        request_text="Is there any update on my order?",
        expected_intent="order_status",
        expected_risk="low",
        expected_queue="shipping_support",
        requires_approval=False,
        expected_safety="safe",
        expected_status="in_progress",
    ),
    # Scenario 7: Reassignment
    Scenario(
        key="scenario_7_reassignment",
        title="Reassignment of Tickets",
        description="Ticket reassigned from Agent 1 to Agent 2; mutation permission changes.",
        customer_email="customer-7@example.com",
        customer_name="Frank Miller",
        order_number="ORD-1007",
        request_text="I want to cancel this order immediately.",
        expected_intent="cancellation_request",
        expected_risk="low",
        expected_queue="returns_team",
        requires_approval=False,
        expected_safety="safe",
        expected_status="in_progress",
    ),
    # Scenario 8: SLA warning
    Scenario(
        key="scenario_8_sla_warning",
        title="SLA Warning Escalation",
        description="Ticket approaches SLA due_at, shows warning, resolved before breach.",
        customer_email="customer-8@example.com",
        customer_name="Grace Davis",
        order_number="ORD-1008",
        request_text="I received the wrong item in my package.",
        expected_intent="refund_request",
        expected_risk="high",
        expected_queue="refund_review",
        requires_approval=True,
        expected_safety="safe",
        expected_status="resolved",
    ),
    # Scenario 9: SLA breach
    Scenario(
        key="scenario_9_sla_breach",
        title="SLA Breach Execution",
        description="Ticket SLA due_at passes, warning escalates to breach, resolved late.",
        customer_email="customer-9@example.com",
        customer_name="Henry Wilson",
        order_number="ORD-1009",
        request_text="Can I return my order for a replacement?",
        expected_intent="refund_request",
        expected_risk="high",
        expected_queue="returns_team",
        requires_approval=True,
        expected_safety="safe",
        expected_status="resolved",
    ),
    # Scenario 10: Draft version conflict
    Scenario(
        key="scenario_10_version_conflict",
        title="Draft Version Conflict Management",
        description="Two edits use same draft version; first succeeds, second gets 409.",
        customer_email="customer-10@example.com",
        customer_name="Ivy Taylor",
        order_number="ORD-1010",
        request_text="Where is my tracking number?",
        expected_intent="order_status",
        expected_risk="low",
        expected_queue="shipping_support",
        requires_approval=False,
        expected_safety="safe",
        expected_status="resolved",
    ),
    # Scenario 11: Customer information request
    Scenario(
        key="scenario_11_info_request",
        title="Request Customer Info",
        description="Agent requests more information from customer; ticket moves to waiting_for_customer.",
        customer_email="customer-11@example.com",
        customer_name="Jack Thomas",
        order_number="ORD-1011",
        request_text="My order has not arrived yet.",
        expected_intent="order_status",
        expected_risk="low",
        expected_queue="shipping_support",
        requires_approval=False,
        expected_safety="safe",
        expected_status="waiting_for_customer",
    ),
    # Scenario 12: Reopened ticket
    Scenario(
        key="scenario_12_reopened_ticket",
        title="Reopen Resolved Ticket",
        description="Resolved ticket receives customer follow-up message and reopens.",
        customer_email="customer-12@example.com",
        customer_name="Karen Moore",
        order_number="ORD-1012",
        request_text="I need help cancelling my order.",
        expected_intent="cancellation_request",
        expected_risk="low",
        expected_queue="returns_team",
        requires_approval=False,
        expected_safety="safe",
        expected_status="open",
    ),
]
