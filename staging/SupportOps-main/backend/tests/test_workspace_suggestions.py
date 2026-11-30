from types import SimpleNamespace
from uuid import uuid4

from app.models.ticket import TicketStatus
from app.services.workspace import WorkspaceService


def test_ranked_suggestions_acknowledge_attachment_without_image_claims() -> None:
    ticket_id = uuid4()
    ticket = SimpleNamespace(
        id=ticket_id,
        category=SimpleNamespace(value="order"),
        status=TicketStatus.OPEN,
    )
    order = SimpleNamespace(
        order_number="ORD-1006",
        status=SimpleNamespace(value="fulfilled"),
    )
    message = SimpleNamespace(
        sender_type="customer",
        content="The headset arrived damaged.",
        attachments=[SimpleNamespace(file_name="damaged-headset.png")],
    )
    conversation = SimpleNamespace(_ws_messages=[message])
    run = SimpleNamespace(
        intent="return_replacement_request",
        draft_response=(
            "Thank you for contacting us.\n"
            "Policy reference: hidden internal guidance.\n"
            "I can help review the next step."
        ),
        state_json={
            "draft_provider": "deterministic",
            "draft_fallback_reason": "llm_disabled",
        },
        requires_approval=False,
    )

    suggestions = WorkspaceService(None)._build_ai_suggestions(  # type: ignore[arg-type]
        run,
        ticket=ticket,  # type: ignore[arg-type]
        order=order,  # type: ignore[arg-type]
        conversation=conversation,  # type: ignore[arg-type]
        approval=None,
    )

    assert 3 <= len(suggestions) <= 5
    assert suggestions[0].recommended is True
    assert suggestions[0].label == "Review customer attachment"
    combined_reply = " ".join(item.customer_reply.lower() for item in suggestions)
    assert "attaching the file" in combined_reply
    assert "image shows" not in combined_reply
    assert "i can see the damage" not in combined_reply
    assert "policy reference" not in combined_reply
    assert "guidance" not in combined_reply


def test_ranked_suggestions_include_approval_action_when_required() -> None:
    ticket = SimpleNamespace(
        id=uuid4(),
        category=SimpleNamespace(value="refund"),
        status=TicketStatus.WAITING_FOR_APPROVAL,
    )
    conversation = SimpleNamespace(_ws_messages=[])

    suggestions = WorkspaceService(None)._build_ai_suggestions(  # type: ignore[arg-type]
        None,
        ticket=ticket,  # type: ignore[arg-type]
        order=None,
        conversation=conversation,  # type: ignore[arg-type]
        approval={"status": "pending"},
    )

    approval_suggestion = next(
        item for item in suggestions if item.label == "Explain supervisor review"
    )
    assert approval_suggestion.requires_approval is True
    assert "supervisor review" in approval_suggestion.customer_reply.lower()
    assert "refund has been processed" not in approval_suggestion.customer_reply.lower()
