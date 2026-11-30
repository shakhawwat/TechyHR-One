import pytest
from pydantic import ValidationError

from app.core.exceptions import BusinessRuleError
from app.schemas.tool_execution import (
    GetOrderToolInput,
    SupportTaskPlan,
    SupportTaskPlanStep,
)
from app.services.planner_lite import PlannerLite
from app.services.tool_registry import (
    DEFAULT_TOOL_REGISTRY,
    DuplicateToolRegistrationError,
    ToolRegistry,
    UnknownToolError,
)


def test_registered_tool_resolves_with_metadata() -> None:
    tool = DEFAULT_TOOL_REGISTRY.get("get_order")

    assert tool.name == "get_order"
    assert tool.requires_order is True
    assert tool.to_read().safe_activity_label == "Looking up your order"


def test_unknown_tool_rejected() -> None:
    with pytest.raises(UnknownToolError):
        DEFAULT_TOOL_REGISTRY.get("run_python")


def test_duplicate_registration_rejected() -> None:
    tool = DEFAULT_TOOL_REGISTRY.get("get_order")
    registry = ToolRegistry([tool])

    with pytest.raises(DuplicateToolRegistrationError):
        registry.register(tool)


def test_strict_tool_input_rejects_unexpected_fields() -> None:
    with pytest.raises(ValidationError):
        GetOrderToolInput.model_validate(
            {
                "order_number": "SO-12345",
                "raw_sql": "select * from orders",
            }
        )


def test_valid_bounded_plan_accepted() -> None:
    plan = PlannerLite().create_plan(
        goal="Resolve refund request",
        action_type="refund_recommendation",
        max_steps=8,
    )

    assert plan.status == "created"
    assert [step.tool_name for step in plan.steps] == [
        "get_ticket_context",
        "get_order",
        "search_knowledge",
        "check_refund_eligibility",
        "request_approval",
        "create_response_draft",
    ]


def test_plan_unknown_tool_rejected() -> None:
    plan = SupportTaskPlan(
        goal="Unsafe action",
        action_type="faq",
        steps=[
            SupportTaskPlanStep(
                id="step-1",
                tool_name="arbitrary_http_request",
                safe_label="Call the internet",
            )
        ],
    )

    with pytest.raises(UnknownToolError):
        PlannerLite().validate_plan(plan, max_steps=3)


def test_plan_maximum_steps_enforced() -> None:
    with pytest.raises(BusinessRuleError):
        PlannerLite().create_plan(
            goal="Resolve refund request",
            action_type="refund_recommendation",
            max_steps=2,
        )


def test_plan_dependency_validation() -> None:
    plan = SupportTaskPlan(
        goal="Broken plan",
        action_type="faq",
        steps=[
            SupportTaskPlanStep(
                id="step-1",
                tool_name="search_knowledge",
                depends_on=["missing-step"],
                safe_label="Searching company policy",
            )
        ],
    )

    with pytest.raises(BusinessRuleError):
        PlannerLite().validate_plan(plan, max_steps=3)
