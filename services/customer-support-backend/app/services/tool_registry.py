from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from app.schemas.tool_execution import (
    ApprovalRequestToolInput,
    ConversationSummaryToolInput,
    EligibilityToolInput,
    GetCustomerContextToolInput,
    GetOrderToolInput,
    HandoffToolInput,
    KnowledgeSearchToolInput,
    ResponseDraftToolInput,
    StrictToolInput,
    TicketContextToolInput,
    ToolDefinitionRead,
    ToolMutationType,
    ToolRiskLevel,
)


class ToolRegistryError(ValueError):
    pass


class UnknownToolError(ToolRegistryError):
    pass


class DuplicateToolRegistrationError(ToolRegistryError):
    pass


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str
    category: str
    action_type: str
    input_model: type[StrictToolInput]
    risk_level: ToolRiskLevel
    mutation: ToolMutationType
    required_permission: str
    requires_customer: bool = False
    requires_order: bool = False
    requires_ticket: bool = False
    requires_conversation: bool = False
    supports_autonomous: bool = False
    supports_copilot_when_human_owned: bool = True
    safe_activity_label: str = "SupGent AI is working"

    def validate_input(self, value: dict[str, Any]) -> StrictToolInput:
        try:
            return self.input_model.model_validate(value)
        except ValidationError:
            raise

    def to_read(self) -> ToolDefinitionRead:
        return ToolDefinitionRead(
            name=self.name,
            description=self.description,
            category=self.category,
            action_type=self.action_type,
            risk_level=self.risk_level,
            mutation=self.mutation,
            required_permission=self.required_permission,
            requires_customer=self.requires_customer,
            requires_order=self.requires_order,
            requires_ticket=self.requires_ticket,
            requires_conversation=self.requires_conversation,
            supports_autonomous=self.supports_autonomous,
            supports_copilot_when_human_owned=(
                self.supports_copilot_when_human_owned
            ),
            safe_activity_label=self.safe_activity_label,
        )


class ToolRegistry:
    def __init__(
        self,
        tools: list[ToolDefinition] | None = None,
    ) -> None:
        self._tools: dict[str, ToolDefinition] = {}
        for tool in tools or []:
            self.register(tool)

    def register(self, tool: ToolDefinition) -> None:
        if tool.name in self._tools:
            raise DuplicateToolRegistrationError(
                f"Tool already registered: {tool.name}"
            )
        self._tools[tool.name] = tool

    def get(self, name: str) -> ToolDefinition:
        tool = self._tools.get(name)
        if tool is None:
            raise UnknownToolError(f"Unknown tool: {name}")
        return tool

    def list(self) -> list[ToolDefinition]:
        return [
            self._tools[name]
            for name in sorted(self._tools)
        ]

    def catalog(self) -> list[ToolDefinitionRead]:
        return [
            tool.to_read()
            for tool in self.list()
        ]

    def validate_names(self, names: list[str]) -> None:
        for name in names:
            self.get(name)


def tool(
    *,
    name: str,
    description: str,
    category: str,
    action_type: str,
    input_model: type[StrictToolInput],
    risk_level: ToolRiskLevel,
    mutation: ToolMutationType = ToolMutationType.NONE,
    required_permission: str = "ai:tool:read",
    requires_customer: bool = False,
    requires_order: bool = False,
    requires_ticket: bool = False,
    requires_conversation: bool = False,
    supports_autonomous: bool = False,
    supports_copilot_when_human_owned: bool = True,
    safe_activity_label: str,
) -> ToolDefinition:
    return ToolDefinition(
        name=name,
        description=description,
        category=category,
        action_type=action_type,
        input_model=input_model,
        risk_level=risk_level,
        mutation=mutation,
        required_permission=required_permission,
        requires_customer=requires_customer,
        requires_order=requires_order,
        requires_ticket=requires_ticket,
        requires_conversation=requires_conversation,
        supports_autonomous=supports_autonomous,
        supports_copilot_when_human_owned=supports_copilot_when_human_owned,
        safe_activity_label=safe_activity_label,
    )


def default_tool_registry() -> ToolRegistry:
    return ToolRegistry(
        [
            tool(
                name="get_customer_context",
                description="Read redacted support context for a tenant-owned customer.",
                category="customer",
                action_type="faq",
                input_model=GetCustomerContextToolInput,
                risk_level=ToolRiskLevel.READ_ONLY,
                required_permission="ai:tool:customer_context:read",
                requires_customer=True,
                supports_autonomous=True,
                safe_activity_label="Checking customer context",
            ),
            tool(
                name="get_order",
                description="Read a tenant-owned order by ID or order number.",
                category="order",
                action_type="order_tracking",
                input_model=GetOrderToolInput,
                risk_level=ToolRiskLevel.READ_ONLY,
                required_permission="ai:tool:order:read",
                requires_order=True,
                supports_autonomous=True,
                safe_activity_label="Looking up your order",
            ),
            tool(
                name="search_knowledge",
                description="Search active tenant knowledge using existing retrieval.",
                category="knowledge",
                action_type="faq",
                input_model=KnowledgeSearchToolInput,
                risk_level=ToolRiskLevel.READ_ONLY,
                required_permission="ai:tool:knowledge:read",
                supports_autonomous=True,
                safe_activity_label="Searching company policy",
            ),
            tool(
                name="get_ticket_context",
                description="Read redacted support context for a tenant-owned ticket.",
                category="ticket",
                action_type="faq",
                input_model=TicketContextToolInput,
                risk_level=ToolRiskLevel.READ_ONLY,
                required_permission="ai:tool:ticket_context:read",
                requires_ticket=True,
                supports_autonomous=True,
                safe_activity_label="Checking ticket context",
            ),
            tool(
                name="get_conversation_summary",
                description="Read the current summary for a tenant-owned conversation.",
                category="conversation",
                action_type="faq",
                input_model=ConversationSummaryToolInput,
                risk_level=ToolRiskLevel.READ_ONLY,
                required_permission="ai:tool:conversation_summary:read",
                requires_conversation=True,
                supports_autonomous=True,
                safe_activity_label="Reviewing conversation summary",
            ),
            tool(
                name="check_refund_eligibility",
                description="Evaluate refund eligibility using verified order and policy context.",
                category="refund",
                action_type="refund_recommendation",
                input_model=EligibilityToolInput,
                risk_level=ToolRiskLevel.LOW,
                required_permission="ai:tool:refund_eligibility:read",
                requires_order=True,
                supports_autonomous=True,
                safe_activity_label="Checking refund eligibility",
            ),
            tool(
                name="check_cancellation_eligibility",
                description="Evaluate cancellation eligibility using verified order and policy context.",
                category="cancellation",
                action_type="cancellation_recommendation",
                input_model=EligibilityToolInput,
                risk_level=ToolRiskLevel.LOW,
                required_permission="ai:tool:cancellation_eligibility:read",
                requires_order=True,
                supports_autonomous=True,
                safe_activity_label="Checking cancellation eligibility",
            ),
            tool(
                name="check_return_replacement_eligibility",
                description="Evaluate return or replacement eligibility using verified order and policy context.",
                category="return_replacement",
                action_type="return_replacement_recommendation",
                input_model=EligibilityToolInput,
                risk_level=ToolRiskLevel.LOW,
                required_permission="ai:tool:return_replacement_eligibility:read",
                requires_order=True,
                supports_autonomous=True,
                safe_activity_label="Checking return eligibility",
            ),
            tool(
                name="request_handoff",
                description="Request a human handoff through the existing conversation runtime.",
                category="handoff",
                action_type="escalation_handoff",
                input_model=HandoffToolInput,
                risk_level=ToolRiskLevel.MEDIUM,
                mutation=ToolMutationType.BUSINESS_STATE,
                required_permission="ai:tool:handoff:request",
                requires_ticket=True,
                requires_conversation=True,
                supports_autonomous=False,
                safe_activity_label="Handing this conversation to a specialist",
            ),
            tool(
                name="create_response_draft",
                description="Create a validated draft response rather than sending a customer message.",
                category="draft",
                action_type="draft_review",
                input_model=ResponseDraftToolInput,
                risk_level=ToolRiskLevel.MEDIUM,
                mutation=ToolMutationType.DRAFT,
                required_permission="ai:tool:draft:create",
                requires_ticket=True,
                supports_autonomous=False,
                safe_activity_label="Drafting a response",
            ),
            tool(
                name="request_approval",
                description="Request supervisor approval through the existing approval system.",
                category="approval",
                action_type="draft_review",
                input_model=ApprovalRequestToolInput,
                risk_level=ToolRiskLevel.MEDIUM,
                mutation=ToolMutationType.BUSINESS_STATE,
                required_permission="ai:tool:approval:request",
                requires_ticket=True,
                supports_autonomous=False,
                safe_activity_label="Waiting for supervisor approval",
            ),
        ]
    )


DEFAULT_TOOL_REGISTRY = default_tool_registry()
