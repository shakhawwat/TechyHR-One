from __future__ import annotations

from app.core.exceptions import BusinessRuleError
from app.schemas.tool_execution import (
    SupportTaskPlan,
    SupportTaskPlanStatus,
    SupportTaskPlanStep,
    ToolExecutionStatus,
)
from app.services.tool_registry import DEFAULT_TOOL_REGISTRY, ToolRegistry


PLAN_TEMPLATES: dict[str, list[str]] = {
    "refund_recommendation": [
        "get_ticket_context",
        "get_order",
        "search_knowledge",
        "check_refund_eligibility",
        "request_approval",
        "create_response_draft",
    ],
    "cancellation_recommendation": [
        "get_ticket_context",
        "get_order",
        "search_knowledge",
        "check_cancellation_eligibility",
        "request_approval",
        "create_response_draft",
    ],
    "return_replacement_recommendation": [
        "get_ticket_context",
        "get_order",
        "search_knowledge",
        "check_return_replacement_eligibility",
        "request_approval",
        "create_response_draft",
    ],
    "order_tracking": [
        "get_ticket_context",
        "get_order",
        "search_knowledge",
        "create_response_draft",
    ],
    "faq": [
        "get_customer_context",
        "get_ticket_context",
        "search_knowledge",
        "create_response_draft",
    ],
    "draft_review": [
        "get_ticket_context",
        "get_conversation_summary",
        "create_response_draft",
    ],
    "escalation_handoff": [
        "get_ticket_context",
        "request_handoff",
    ],
}


class PlannerLite:
    def __init__(
        self,
        *,
        registry: ToolRegistry | None = None,
    ) -> None:
        self.registry = registry or DEFAULT_TOOL_REGISTRY

    def create_plan(
        self,
        *,
        goal: str,
        action_type: str,
        max_steps: int,
    ) -> SupportTaskPlan:
        if max_steps < 1:
            raise BusinessRuleError("Planner max_steps must be at least 1.")
        tool_names = PLAN_TEMPLATES.get(action_type)
        if tool_names is None:
            raise BusinessRuleError("Unsupported planner action type.")
        if len(tool_names) > max_steps:
            raise BusinessRuleError("Planner step limit exceeded.")
        self.registry.validate_names(tool_names)
        steps: list[SupportTaskPlanStep] = []
        previous_id: str | None = None
        for index, tool_name in enumerate(tool_names, start=1):
            tool = self.registry.get(tool_name)
            step_id = f"step-{index}"
            steps.append(
                SupportTaskPlanStep(
                    id=step_id,
                    tool_name=tool.name,
                    status=ToolExecutionStatus.PLANNED,
                    requires_approval=not tool.supports_autonomous,
                    depends_on=[previous_id] if previous_id else [],
                    safe_label=tool.safe_activity_label,
                )
            )
            previous_id = step_id
        return SupportTaskPlan(
            goal=goal,
            action_type=action_type,
            status=SupportTaskPlanStatus.CREATED,
            steps=steps,
        )

    def validate_plan(
        self,
        plan: SupportTaskPlan,
        *,
        max_steps: int,
    ) -> SupportTaskPlan:
        if len(plan.steps) > max_steps:
            raise BusinessRuleError("Planner step limit exceeded.")
        step_ids = set()
        for step in plan.steps:
            if step.id in step_ids:
                raise BusinessRuleError("Duplicate plan step ID.")
            step_ids.add(step.id)
            self.registry.get(step.tool_name)
        for step in plan.steps:
            missing = [
                dependency
                for dependency in step.depends_on
                if dependency not in step_ids
            ]
            if missing:
                raise BusinessRuleError("Plan dependency is not defined.")
        return plan

    @staticmethod
    def observe_result(
        plan: SupportTaskPlan,
        *,
        step_id: str,
        status: ToolExecutionStatus,
    ) -> SupportTaskPlan:
        for step in plan.steps:
            if step.id == step_id:
                step.status = status
                break
        else:
            raise BusinessRuleError("Plan step not found.")

        if status == ToolExecutionStatus.WAITING_APPROVAL:
            plan.status = SupportTaskPlanStatus.WAITING_APPROVAL
        elif status == ToolExecutionStatus.HANDOFF_REQUIRED:
            plan.status = SupportTaskPlanStatus.WAITING_HUMAN
        elif status == ToolExecutionStatus.FAILED:
            plan.status = SupportTaskPlanStatus.FAILED
        elif all(
            step.status == ToolExecutionStatus.COMPLETED
            for step in plan.steps
        ):
            plan.status = SupportTaskPlanStatus.COMPLETED
        else:
            plan.status = SupportTaskPlanStatus.RUNNING
        return plan
