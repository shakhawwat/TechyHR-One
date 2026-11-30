from app.services.agent_workflow import AgentWorkflowService


def test_resolve_order_reference_uses_canonical_order_number() -> None:
    current_state = {
        "order_context": [
            {
                "order_number": "SO-refund-aa860a58",
                "tracking_number": "TRK-REFUND-001",
            }
        ],
        "order_lookup_reference_type": "order_number",
        "order_lookup_reference_value": "SO-REFUND-AA860A58",
    }

    assert (
        AgentWorkflowService.resolve_order_reference(current_state)
        == "SO-refund-aa860a58"
    )


def test_resolve_order_reference_uses_canonical_tracking_number() -> None:
    current_state = {
        "order_context": [
            {
                "order_number": "SO-REFUND-aa860a58",
                "tracking_number": "TRK-refund-001",
            }
        ],
        "order_lookup_reference_type": "tracking_number",
        "order_lookup_reference_value": "TRK-REFUND-001",
    }

    assert (
        AgentWorkflowService.resolve_order_reference(current_state)
        == "TRK-refund-001"
    )
