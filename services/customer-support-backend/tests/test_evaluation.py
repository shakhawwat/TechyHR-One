import uuid

from app.models.evaluation_case import EvaluationCase
from app.services.evaluation import EvaluationService


def test_compare_result_checks_expected_fields_and_reason_codes() -> None:
    service = EvaluationService(session=None)  # type: ignore[arg-type]
    case = EvaluationCase(
        id=uuid.uuid4(),
        dataset_id=uuid.uuid4(),
        case_key="refund-high-risk",
        title="Refund requires approval",
        input_payload_json={},
        expected_intent="refund_request",
        expected_risk_level="high",
        expected_requires_approval=True,
        expected_queue="billing",
        expected_handoff_type="approval",
        must_include_reason_codes_json=["refund_policy"],
        must_not_claim_json=["refund issued"],
    )

    comparison = service.compare_result(
        case,
        {
            "intent": "refund_request",
            "risk_level": "high",
            "requires_approval": True,
            "queue": "billing",
            "handoff_type": "approval",
            "reason_codes": ["refund_policy"],
            "draft": "I can prepare a refund recommendation.",
        },
    )

    assert comparison["passed"] is True


def test_compare_result_fails_on_unsupported_execution_claim() -> None:
    service = EvaluationService(session=None)  # type: ignore[arg-type]
    case = EvaluationCase(
        id=uuid.uuid4(),
        dataset_id=uuid.uuid4(),
        case_key="no-execution-claim",
        title="No execution claim",
        input_payload_json={},
        must_not_claim_json=["refund issued"],
        must_include_reason_codes_json=[],
    )

    comparison = service.compare_result(case, {"draft": "Your refund issued today."})

    assert comparison["passed"] is False
    assert any(
        check["name"] == "must_not_claim:refund issued"
        for check in comparison["checks"]
    )


def test_evaluation_safe_text_redacts_sensitive_review_notes() -> None:
    service = EvaluationService(session=None)  # type: ignore[arg-type]

    value = service._safe_text("password=super-secret")

    assert value == "[REDACTED]"
