from __future__ import annotations

from sqlalchemy import String, case, cast

from app.models.approval_request import ApprovalRequest


APPROVAL_ACTION_TYPE_ALIASES: dict[str, str] = {
    "payment_issue_review": "payment_issue_recommendation",
    "escalation_recommendation": "escalation_handoff",
}

CANONICAL_APPROVAL_ACTION_TYPES = {
    "refund_recommendation",
    "return_replacement_recommendation",
    "payment_issue_recommendation",
    "cancellation_recommendation",
    "escalation_handoff",
    "draft_review",
}


def normalize_approval_action_type(
    value: object,
) -> str | None:
    if not isinstance(value, str):
        return None
    normalized = APPROVAL_ACTION_TYPE_ALIASES.get(value, value)
    return normalized


def approval_action_type_expression():
    raw_value = ApprovalRequest.approval_metadata["action_type"].as_string()
    return case(
        *[
            (raw_value == legacy, canonical)
            for legacy, canonical in APPROVAL_ACTION_TYPE_ALIASES.items()
        ],
        else_=cast(raw_value, String),
    )
