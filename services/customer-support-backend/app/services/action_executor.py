from __future__ import annotations

import uuid
from datetime import UTC, datetime
from time import perf_counter
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import (
    BusinessRuleError,
    ResourceNotFoundError,
)
from app.models.action_execution import ActionExecution, ActionExecutionStatus
from app.models.agent_run import AgentRun, AgentRunStatus
from app.models.agent_step import AgentStep, AgentStepStatus
from app.models.approval_request import ApprovalStatus
from app.models.conversation import Conversation, ConversationOwnerType
from app.models.order import Order
from app.models.support_queue import SupportQueue
from app.models.tenant import Tenant
from app.models.ticket import Ticket
from app.repositories.agent_step import AgentStepRepository
from app.repositories.approval_request import ApprovalRequestRepository
from app.repositories.customer import CustomerRepository
from app.repositories.order import OrderRepository
from app.repositories.ticket import TicketRepository
from app.schemas.tool_execution import (
    ApprovalRequestToolInput,
    ConversationSummaryToolInput,
    EligibilityToolInput,
    GetCustomerContextToolInput,
    GetOrderToolInput,
    HandoffToolInput,
    KnowledgeSearchToolInput,
    ResponseDraftToolInput,
    TicketContextToolInput,
    ToolExecutionContext,
    ToolExecutionErrorCode,
    ToolExecutionResult,
    ToolExecutionStatus,
    ToolMutationType,
)
from app.services.action_execution import TERMINAL_STATUSES, ActionExecutionService
from app.services.cancellation_eligibility import CancellationEligibilityService
from app.services.conversation_memory import ConversationMemoryService
from app.services.conversation_runtime import ConversationRuntimeService
from app.services.draft_validation import DraftEvidence, DraftValidator
from app.services.knowledge_retrieval import KnowledgeRetrievalService
from app.services.order_lookup import OrderLookupService
from app.services.realtime import RealtimeEventPublisher
from app.services.refund_eligibility import RefundEligibilityService
from app.services.return_replacement_eligibility import (
    ReturnReplacementEligibilityService,
)
from app.services.support_context import SupportContextService
from app.services.support_runtime import SupportRuntimeDecisionService
from app.services.tool_registry import (
    DEFAULT_TOOL_REGISTRY,
    ToolDefinition,
    ToolRegistry,
    UnknownToolError,
)


class ActionExecutor:
    def __init__(
        self,
        session: AsyncSession,
        *,
        registry: ToolRegistry | None = None,
        publisher: RealtimeEventPublisher | None = None,
    ) -> None:
        self.session = session
        self.registry = registry or DEFAULT_TOOL_REGISTRY
        self.publisher = publisher or RealtimeEventPublisher()
        self.step_repository = AgentStepRepository(session)

    async def execute(
        self,
        *,
        tool_name: str,
        input: dict[str, Any],
        context: ToolExecutionContext,
        approved_execution: ActionExecution | None = None,
    ) -> ToolExecutionResult:
        started_at = datetime.now(UTC)
        started_counter = perf_counter()
        tool: ToolDefinition | None = None
        execution: ActionExecution | None = approved_execution
        execution_service = ActionExecutionService(self.session)
        try:
            tool = self.registry.get(tool_name)
            validated_input = tool.validate_input(input)
            if execution is None:
                execution, created = await execution_service.resolve_or_create(
                    tenant_id=context.tenant_id,
                    tool_name=tool.name,
                    action_type=tool.action_type,
                    idempotency_key=self._execution_idempotency_key(
                        tool=tool,
                        context=context,
                    ),
                    input_snapshot=self._input_snapshot(
                        tool_input=validated_input,
                        context=context,
                    ),
                    agent_run_id=context.agent_run_id,
                    conversation_id=context.conversation_id,
                    ticket_id=context.ticket_id,
                )
                if (
                    not created
                    and execution.status in TERMINAL_STATUSES
                    and execution.result_snapshot
                ):
                    return self._execution_result_from_snapshot(execution)
                if (
                    not created
                    and execution.status
                    in {
                        ActionExecutionStatus.WAITING_APPROVAL,
                        ActionExecutionStatus.WAITING_HUMAN,
                    }
                    and execution.result_snapshot
                ):
                    return self._execution_result_from_snapshot(execution)

            await execution_service.transition(
                execution,
                ActionExecutionStatus.RUNNING,
            )

            tenant = await self._tenant(context.tenant_id)
            resources = await self._validate_resources(
                tool=tool,
                context=context,
                input=validated_input,
            )

            if self._human_owned_autonomous_mutation(resources, context, tool):
                return await self._blocked(
                    tool=tool,
                    context=context,
                    status=ToolExecutionStatus.BLOCKED,
                    error_code=ToolExecutionErrorCode.PERMISSION_DENIED,
                    safe_summary=(
                        "Human ownership blocks autonomous customer-facing action."
                    ),
                    started_at=started_at,
                    latency_ms=self._latency_ms(started_counter),
                    execution=execution,
                )

            runtime_decision = await SupportRuntimeDecisionService(
                self.session
            ).decide(
                tenant=tenant,
                action_type=tool.action_type,
                channel=resources.get("support_channel"),
                queue=resources.get("queue"),
            )

            if runtime_decision.handoff_required:
                result = await self._handoff(
                    tool=tool,
                    context=context,
                    reason=runtime_decision.handoff_reason
                    or runtime_decision.blocking_reason
                    or "handoff_required",
                    target_queue_id=runtime_decision.target_queue_id,
                    started_at=started_at,
                    latency_ms=self._latency_ms(started_counter),
                    execution=execution,
                )
                return result

            if not runtime_decision.ai_allowed:
                return await self._blocked(
                    tool=tool,
                    context=context,
                    status=ToolExecutionStatus.BLOCKED,
                    error_code=ToolExecutionErrorCode.POLICY_BLOCKED,
                    safe_summary=(
                        runtime_decision.blocking_reason
                        or "AI policy blocked this action."
                    ),
                    result={
                        "blocking_reason": runtime_decision.blocking_reason,
                    },
                    started_at=started_at,
                    latency_ms=self._latency_ms(started_counter),
                    execution=execution,
                )

            if tool.name == "request_handoff" and not context.autonomous:
                assert isinstance(validated_input, HandoffToolInput)
                return await self._handoff(
                    tool=tool,
                    context=context,
                    reason=validated_input.reason,
                    target_queue_id=validated_input.target_queue_id,
                    started_at=started_at,
                    latency_ms=self._latency_ms(started_counter),
                    execution=execution,
                )

            if (
                approved_execution is None
                and context.autonomous
                and not tool.supports_autonomous
                and tool.mutation != ToolMutationType.NONE
            ):
                return await self._approval_required(
                    tool=tool,
                    context=context,
                    input=validated_input,
                    reason="Supervisor approval is required before this action.",
                    started_at=started_at,
                    latency_ms=self._latency_ms(started_counter),
                    execution=execution,
                )

            if (
                approved_execution is None
                and runtime_decision.requires_approval
                and tool.mutation != ToolMutationType.NONE
            ):
                return await self._approval_required(
                    tool=tool,
                    context=context,
                    input=validated_input,
                    reason="Autonomy policy requires supervisor approval.",
                    started_at=started_at,
                    latency_ms=self._latency_ms(started_counter),
                    execution=execution,
                )

            result_payload = await self._run_tool(
                tool=tool,
                input=validated_input,
                context=context,
                resources=resources,
            )
            result = ToolExecutionResult(
                tool=tool.name,
                status=ToolExecutionStatus.COMPLETED,
                executed=True,
                requires_approval=False,
                handoff_required=False,
                result=result_payload,
                safe_summary=self._completed_summary(tool),
                execution_id=execution.id,
            )
            step = await self._record_step(
                tool=tool,
                context=context,
                status=AgentStepStatus.COMPLETED,
                result=result,
                started_at=started_at,
                latency_ms=self._latency_ms(started_counter),
            )
            result.agent_step_id = step.id if step is not None else None
            await execution_service.transition(
                execution,
                ActionExecutionStatus.COMPLETED,
            )
            await execution_service.record_result(
                execution,
                result,
                agent_step_id=result.agent_step_id,
            )
            await self._publish_activity(tool, context, result)
            await self.session.commit()
            return result
        except ValidationError as exc:
            return await self._failed_validation(
                tool_name=tool_name,
                context=context,
                error=str(exc.errors()[0].get("msg") if exc.errors() else exc),
                started_at=started_at,
                latency_ms=self._latency_ms(started_counter),
                execution=execution,
            )
        except UnknownToolError:
            return ToolExecutionResult(
                tool=tool_name,
                status=ToolExecutionStatus.BLOCKED,
                executed=False,
                safe_summary="Unknown tool rejected.",
                error_code=ToolExecutionErrorCode.VALIDATION_ERROR,
            )
        except ResourceNotFoundError as exc:
            return await self._blocked(
                tool=tool,
                context=context,
                status=ToolExecutionStatus.BLOCKED,
                error_code=ToolExecutionErrorCode.NOT_FOUND,
                safe_summary=str(exc),
                started_at=started_at,
                latency_ms=self._latency_ms(started_counter),
                execution=execution,
            )
        except BusinessRuleError as exc:
            return await self._blocked(
                tool=tool,
                context=context,
                status=ToolExecutionStatus.BLOCKED,
                error_code=(
                    ToolExecutionErrorCode.IDEMPOTENCY_CONFLICT
                    if str(exc) == "idempotency_conflict"
                    else ToolExecutionErrorCode.POLICY_BLOCKED
                ),
                safe_summary=str(exc),
                started_at=started_at,
                latency_ms=self._latency_ms(started_counter),
                execution=execution,
            )
        except Exception as exc:
            return await self._tool_failure(
                tool=tool,
                context=context,
                error_type=type(exc).__name__,
                started_at=started_at,
                latency_ms=self._latency_ms(started_counter),
                execution=execution,
            )

    async def resume_execution(
        self,
        execution: ActionExecution,
        *,
        resumed_by_id: uuid.UUID | None = None,
    ) -> ToolExecutionResult:
        if execution.status != ActionExecutionStatus.WAITING_APPROVAL:
            raise BusinessRuleError("stale_execution")
        if (
            execution.approval_request is None
            or execution.approval_request.status != ApprovalStatus.APPROVED
        ):
            raise BusinessRuleError("approval_required")

        snapshot = dict(execution.input_snapshot or {})
        context_snapshot = dict(snapshot.get("context") or {})
        context = ToolExecutionContext(
            **{
                **context_snapshot,
                "tenant_id": execution.tenant_id,
                "user_id": resumed_by_id or context_snapshot.get("user_id"),
                "conversation_id": execution.conversation_id,
                "ticket_id": execution.ticket_id,
                "agent_run_id": execution.agent_run_id,
                "autonomous": True,
                "idempotency_key": execution.idempotency_key,
            }
        )
        return await self.execute(
            tool_name=execution.tool_name,
            input=dict(snapshot.get("tool_input") or {}),
            context=context,
            approved_execution=execution,
        )

    async def _run_tool(
        self,
        *,
        tool: ToolDefinition,
        input: Any,
        context: ToolExecutionContext,
        resources: dict[str, Any],
    ) -> dict[str, Any]:
        if tool.name == "get_customer_context":
            customer_id = self._customer_id(context, input)
            return await SupportContextService(self.session).build_customer_context(
                customer_id
            )

        if tool.name == "get_order":
            order = await self._order_from_input(input, context)
            return {
                "order": OrderLookupService.serialize_order(order),
            }

        if tool.name == "search_knowledge":
            assert isinstance(input, KnowledgeSearchToolInput)
            terms, matches = await KnowledgeRetrievalService(self.session).retrieve(
                intent=input.intent,
                ticket_subject=input.query,
                ticket_summary=None,
                triggering_message=input.query,
                tenant_id=context.tenant_id,
                limit=input.limit,
            )
            return {
                "query_terms": terms,
                "matches": self._safe_knowledge(matches),
            }

        if tool.name == "get_ticket_context":
            ticket_id = self._ticket_id(context, input)
            return await SupportContextService(self.session).build_ticket_context(
                ticket_id
            )

        if tool.name == "get_conversation_summary":
            assert isinstance(input, ConversationSummaryToolInput)
            conversation_id = input.conversation_id or context.conversation_id
            if conversation_id is None:
                raise ResourceNotFoundError("Conversation not found.")
            summary = await ConversationMemoryService(
                self.session
            ).get_current_summary(
                conversation_id,
                allow_missing=True,
            )
            if summary is None:
                return {"summary": None, "available": False}
            return {
                "available": True,
                "summary": {
                    "summary_text": summary.summary_text,
                    "customer_request_summary": (
                        summary.customer_request_summary
                    ),
                    "open_questions": summary.open_questions,
                    "message_count": summary.message_count,
                    "summary_version": summary.summary_version,
                },
            }

        if tool.name == "check_refund_eligibility":
            assert isinstance(input, EligibilityToolInput)
            return {
                "eligibility": RefundEligibilityService()
                .evaluate(
                    order_context=[OrderLookupService.serialize_order(resources["order"])],
                    knowledge_context=await self._eligibility_knowledge(
                        input=input,
                        context=context,
                        intent="refund_request",
                    ),
                    ownership_verified=True,
                )
                .to_dict()
            }

        if tool.name == "check_cancellation_eligibility":
            assert isinstance(input, EligibilityToolInput)
            return {
                "eligibility": CancellationEligibilityService()
                .evaluate(
                    order_context=[OrderLookupService.serialize_order(resources["order"])],
                    knowledge_context=await self._eligibility_knowledge(
                        input=input,
                        context=context,
                        intent="cancellation_request",
                    ),
                    ownership_verified=True,
                )
                .to_dict()
            }

        if tool.name == "check_return_replacement_eligibility":
            assert isinstance(input, EligibilityToolInput)
            return {
                "eligibility": ReturnReplacementEligibilityService()
                .evaluate(
                    customer_message=input.customer_message or "",
                    order_context=[OrderLookupService.serialize_order(resources["order"])],
                    knowledge_context=await self._eligibility_knowledge(
                        input=input,
                        context=context,
                        intent="return_replacement_request",
                    ),
                    ownership_verified=True,
                )
                .to_dict()
            }

        if tool.name == "create_response_draft":
            assert isinstance(input, ResponseDraftToolInput)
            validation = DraftValidator().validate(
                input.draft_text,
                evidence=DraftEvidence(),
            )
            return {
                "draft_text": validation.content,
                "validated": validation.is_valid,
                "violations": validation.violations,
            }

        raise BusinessRuleError("Tool execution is not implemented.")

    async def _eligibility_knowledge(
        self,
        *,
        input: EligibilityToolInput,
        context: ToolExecutionContext,
        intent: str,
    ) -> list[dict[str, Any]]:
        query = input.knowledge_query or input.customer_message or intent
        _, matches = await KnowledgeRetrievalService(self.session).retrieve(
            intent=intent,
            ticket_subject=query,
            ticket_summary=None,
            triggering_message=query,
            tenant_id=context.tenant_id,
            limit=3,
        )
        return matches

    async def _validate_resources(
        self,
        *,
        tool: ToolDefinition,
        context: ToolExecutionContext,
        input: Any,
    ) -> dict[str, Any]:
        resources: dict[str, Any] = {}

        if context.ticket_id is not None or tool.requires_ticket:
            ticket_id = self._ticket_id(context, input)
            ticket = await TicketRepository(self.session).get_by_id_for_tenant(
                ticket_id=ticket_id,
                tenant_id=context.tenant_id,
            )
            if ticket is None:
                raise ResourceNotFoundError("Ticket not found.")
            resources["ticket"] = ticket
            resources["customer_id"] = ticket.customer_id

        if context.conversation_id is not None or tool.requires_conversation:
            conversation = await self._conversation(context)
            resources["conversation"] = conversation
            if "ticket" not in resources:
                ticket = await TicketRepository(self.session).get_by_id_for_tenant(
                    ticket_id=conversation.ticket_id,
                    tenant_id=context.tenant_id,
                )
                if ticket is None:
                    raise ResourceNotFoundError("Ticket not found.")
                resources["ticket"] = ticket
                resources["customer_id"] = ticket.customer_id
            resources["support_channel"] = conversation.support_channel

        if context.customer_id is not None or tool.requires_customer:
            customer_id = self._customer_id(context, input)
            customer = await CustomerRepository(self.session).get_by_id_for_tenant(
                customer_id=customer_id,
                tenant_id=context.tenant_id,
            )
            if customer is None:
                raise ResourceNotFoundError("Customer not found.")
            resources["customer"] = customer
            resources["customer_id"] = customer.id

        if tool.requires_order:
            order = await self._order_from_input(input, context)
            if (
                resources.get("customer_id") is not None
                and order.customer_id != resources["customer_id"]
            ):
                raise ResourceNotFoundError("Order not found.")
            resources["order"] = order
            resources["customer_id"] = order.customer_id

        if context.queue_id is not None:
            queue = await self.session.get(SupportQueue, context.queue_id)
            if queue is None or queue.tenant_id != context.tenant_id:
                raise ResourceNotFoundError("Support queue not found.")
            resources["queue"] = queue

        return resources

    async def _conversation(
        self,
        context: ToolExecutionContext,
    ) -> Conversation:
        if context.conversation_id is None:
            raise ResourceNotFoundError("Conversation not found.")
        result = await self.session.execute(
            select(Conversation)
            .join(Ticket, Conversation.ticket_id == Ticket.id)
            .options(
                selectinload(Conversation.support_channel),
                selectinload(Conversation.owner_user),
            )
            .where(
                Conversation.id == context.conversation_id,
                Ticket.tenant_id == context.tenant_id,
            )
        )
        conversation = result.scalar_one_or_none()
        if conversation is None:
            raise ResourceNotFoundError("Conversation not found.")
        return conversation

    async def _tenant(self, tenant_id: uuid.UUID) -> Tenant:
        tenant = await self.session.get(Tenant, tenant_id)
        if tenant is None:
            raise ResourceNotFoundError("Workspace not found.")
        return tenant

    async def _order_from_input(
        self,
        input: Any,
        context: ToolExecutionContext,
    ) -> Order:
        if not isinstance(input, (GetOrderToolInput, EligibilityToolInput)):
            raise ResourceNotFoundError("Order not found.")
        repository = OrderRepository(self.session)
        if isinstance(input, EligibilityToolInput) or input.order_id is not None:
            order_id = input.order_id
            order = await repository.get_by_id_for_tenant(
                order_id=order_id,
                tenant_id=context.tenant_id,
            )
        else:
            assert input.order_number is not None
            order = await repository.get_by_number_for_tenant(
                order_number=input.order_number,
                tenant_id=context.tenant_id,
            )
        if order is None:
            raise ResourceNotFoundError("Order not found.")
        if context.customer_id is not None and order.customer_id != context.customer_id:
            raise ResourceNotFoundError("Order not found.")
        return order

    @staticmethod
    def _customer_id(context: ToolExecutionContext, input: Any) -> uuid.UUID:
        customer_id = (
            input.customer_id
            if isinstance(input, GetCustomerContextToolInput)
            else None
        ) or context.customer_id
        if customer_id is None:
            raise ResourceNotFoundError("Customer not found.")
        return customer_id

    @staticmethod
    def _ticket_id(context: ToolExecutionContext, input: Any) -> uuid.UUID:
        ticket_id = (
            input.ticket_id
            if isinstance(input, TicketContextToolInput)
            else None
        ) or context.ticket_id
        if ticket_id is None:
            raise ResourceNotFoundError("Ticket not found.")
        return ticket_id

    @staticmethod
    def _human_owned_autonomous_mutation(
        resources: dict[str, Any],
        context: ToolExecutionContext,
        tool: ToolDefinition,
    ) -> bool:
        conversation = resources.get("conversation")
        return (
            context.autonomous
            and tool.mutation != ToolMutationType.NONE
            and conversation is not None
            and conversation.owner_type == ConversationOwnerType.HUMAN
        )

    async def _approval_required(
        self,
        *,
        tool: ToolDefinition,
        context: ToolExecutionContext,
        input: Any,
        reason: str,
        started_at: datetime,
        latency_ms: int,
        execution: ActionExecution | None,
    ) -> ToolExecutionResult:
        approval_id = None
        if context.agent_run_id is not None:
            existing = await self._pending_approval_for_tool(
                tool,
                context,
                execution=execution,
            )
            if existing is not None:
                approval_id = existing.id
            else:
                payload = (
                    input
                    if isinstance(input, ApprovalRequestToolInput)
                    else ApprovalRequestToolInput(
                        reason=reason,
                        draft_content="",
                        action_type=tool.action_type,
                    )
                )
                approval = await ApprovalRequestRepository(self.session).create(
                    agent_run_id=context.agent_run_id,
                    requested_by_id=context.user_id,
                    reason=payload.reason,
                    draft_content=payload.draft_content,
                    approval_metadata={
                        "action_type": payload.action_type,
                        "tool_name": tool.name,
                        "safe_summary": tool.safe_activity_label,
                        "idempotency_key": context.idempotency_key,
                        "action_execution_id": (
                            str(execution.id) if execution is not None else None
                        ),
                    },
                )
                approval_id = approval.id
                if context.agent_run_id is not None:
                    agent_run = await self.session.get(
                        AgentRun,
                        context.agent_run_id,
                    )
                    if agent_run is not None:
                        agent_run.status = AgentRunStatus.WAITING_FOR_APPROVAL
                        agent_run.requires_approval = True
                if context.conversation_id is not None:
                    await ConversationRuntimeService(
                        self.session,
                    ).mark_waiting_approval(
                        conversation_id=context.conversation_id,
                        tenant_id=context.tenant_id,
                        agent_run_id=context.agent_run_id,
                        commit=False,
                    )

        result = ToolExecutionResult(
            tool=tool.name,
            status=ToolExecutionStatus.WAITING_APPROVAL,
            executed=False,
            requires_approval=True,
            result={"reason": reason},
            safe_summary="Waiting for supervisor approval.",
            error_code=ToolExecutionErrorCode.APPROVAL_REQUIRED,
            approval_request_id=approval_id,
            execution_id=execution.id if execution is not None else None,
        )
        step = await self._record_step(
            tool=tool,
            context=context,
            status=AgentStepStatus.SKIPPED,
            result=result,
            started_at=started_at,
            latency_ms=latency_ms,
        )
        result.agent_step_id = step.id if step is not None else None
        if execution is not None:
            service = ActionExecutionService(self.session)
            await service.transition(
                execution,
                ActionExecutionStatus.WAITING_APPROVAL,
            )
            await service.record_result(
                execution,
                result,
                agent_step_id=result.agent_step_id,
                approval_request_id=approval_id,
            )
        await self._publish_activity(tool, context, result)
        await self.session.commit()
        return result

    async def _pending_approval_for_tool(
        self,
        tool: ToolDefinition,
        context: ToolExecutionContext,
        *,
        execution: ActionExecution | None = None,
    ):
        if context.agent_run_id is None:
            return None
        from app.models.approval_request import ApprovalRequest

        filters = [
            ApprovalRequest.agent_run_id == context.agent_run_id,
            ApprovalRequest.status == ApprovalStatus.PENDING,
            ApprovalRequest.approval_metadata["tool_name"].as_string()
            == tool.name,
        ]
        if execution is not None:
            filters.append(
                ApprovalRequest.approval_metadata[
                    "action_execution_id"
                ].as_string()
                == str(execution.id)
            )
        else:
            filters.append(
                ApprovalRequest.approval_metadata[
                    "idempotency_key"
                ].as_string()
                == context.idempotency_key
            )
        result = await self.session.execute(
            select(ApprovalRequest)
            .where(*filters)
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def _handoff(
        self,
        *,
        tool: ToolDefinition,
        context: ToolExecutionContext,
        reason: str,
        target_queue_id: uuid.UUID | None,
        started_at: datetime,
        latency_ms: int,
        execution: ActionExecution | None,
    ) -> ToolExecutionResult:
        if context.conversation_id is not None:
            await ConversationRuntimeService(self.session).request_handoff(
                conversation_id=context.conversation_id,
                tenant_id=context.tenant_id,
                reason=reason,
                target_queue_id=target_queue_id,
                agent_run_id=context.agent_run_id,
                commit=False,
            )
        result = ToolExecutionResult(
            tool=tool.name,
            status=ToolExecutionStatus.HANDOFF_REQUIRED,
            executed=False,
            handoff_required=True,
            result={
                "reason": reason,
                "target_queue_id": str(target_queue_id)
                if target_queue_id
                else None,
            },
            safe_summary="Handing this conversation to a specialist.",
            error_code=ToolExecutionErrorCode.HANDOFF_REQUIRED,
            execution_id=execution.id if execution is not None else None,
        )
        step = await self._record_step(
            tool=tool,
            context=context,
            status=AgentStepStatus.SKIPPED,
            result=result,
            started_at=started_at,
            latency_ms=latency_ms,
        )
        result.agent_step_id = step.id if step is not None else None
        if execution is not None:
            service = ActionExecutionService(self.session)
            await service.transition(
                execution,
                ActionExecutionStatus.WAITING_HUMAN,
                safe_error=result.safe_summary,
                error_code=ToolExecutionErrorCode.HANDOFF_REQUIRED.value,
            )
            await service.record_result(
                execution,
                result,
                agent_step_id=result.agent_step_id,
            )
        await self._publish_activity(tool, context, result)
        await self.session.commit()
        return result

    async def _blocked(
        self,
        *,
        tool: ToolDefinition | None,
        context: ToolExecutionContext,
        status: ToolExecutionStatus,
        error_code: ToolExecutionErrorCode,
        safe_summary: str,
        started_at: datetime,
        latency_ms: int,
        result: dict[str, Any] | None = None,
        execution: ActionExecution | None = None,
    ) -> ToolExecutionResult:
        tool_name = tool.name if tool is not None else "unknown"
        execution_result = ToolExecutionResult(
            tool=tool_name,
            status=status,
            executed=False,
            result=result or {},
            safe_summary=safe_summary,
            error_code=error_code,
            execution_id=execution.id if execution is not None else None,
        )
        if tool is not None:
            step = await self._record_step(
                tool=tool,
                context=context,
                status=AgentStepStatus.SKIPPED,
                result=execution_result,
                started_at=started_at,
                latency_ms=latency_ms,
            )
            execution_result.agent_step_id = (
                step.id if step is not None else None
            )
            await self._publish_activity(tool, context, execution_result)
        if execution is not None:
            service = ActionExecutionService(self.session)
            await service.transition(
                execution,
                ActionExecutionStatus.BLOCKED,
                safe_error=safe_summary,
                error_code=error_code.value,
            )
            await service.record_result(
                execution,
                execution_result,
                agent_step_id=execution_result.agent_step_id,
            )
        if tool is not None or execution is not None:
            await self.session.commit()
        return execution_result

    async def _failed_validation(
        self,
        *,
        tool_name: str,
        context: ToolExecutionContext,
        error: str,
        started_at: datetime,
        latency_ms: int,
        execution: ActionExecution | None = None,
    ) -> ToolExecutionResult:
        result = ToolExecutionResult(
            tool=tool_name,
            status=ToolExecutionStatus.FAILED,
            executed=False,
            safe_summary="Tool input validation failed.",
            error_code=ToolExecutionErrorCode.VALIDATION_ERROR,
            result={"validation_error": error},
            execution_id=execution.id if execution is not None else None,
        )
        try:
            tool = self.registry.get(tool_name)
        except UnknownToolError:
            return result
        step = await self._record_step(
            tool=tool,
            context=context,
            status=AgentStepStatus.FAILED,
            result=result,
            started_at=started_at,
            latency_ms=latency_ms,
        )
        result.agent_step_id = step.id if step is not None else None
        if execution is not None:
            service = ActionExecutionService(self.session)
            await service.transition(
                execution,
                ActionExecutionStatus.FAILED,
                safe_error=result.safe_summary,
                error_code=ToolExecutionErrorCode.VALIDATION_ERROR.value,
            )
            await service.record_result(
                execution,
                result,
                agent_step_id=result.agent_step_id,
            )
        await self.session.commit()
        return result

    async def _tool_failure(
        self,
        *,
        tool: ToolDefinition | None,
        context: ToolExecutionContext,
        error_type: str,
        started_at: datetime,
        latency_ms: int,
        execution: ActionExecution | None = None,
    ) -> ToolExecutionResult:
        result = ToolExecutionResult(
            tool=tool.name if tool is not None else "unknown",
            status=ToolExecutionStatus.FAILED,
            executed=False,
            safe_summary="Tool execution failed.",
            error_code=ToolExecutionErrorCode.TOOL_FAILURE,
            result={"error_type": error_type},
            execution_id=execution.id if execution is not None else None,
        )
        if tool is not None:
            step = await self._record_step(
                tool=tool,
                context=context,
                status=AgentStepStatus.FAILED,
                result=result,
                started_at=started_at,
                latency_ms=latency_ms,
            )
            result.agent_step_id = step.id if step is not None else None
        if execution is not None:
            service = ActionExecutionService(self.session)
            await service.transition(
                execution,
                ActionExecutionStatus.FAILED,
                safe_error=result.safe_summary,
                error_code=ToolExecutionErrorCode.TOOL_FAILURE.value,
            )
            await service.record_result(
                execution,
                result,
                agent_step_id=result.agent_step_id,
            )
        if tool is not None or execution is not None:
            await self.session.commit()
        return result

    async def _record_step(
        self,
        *,
        tool: ToolDefinition,
        context: ToolExecutionContext,
        status: AgentStepStatus,
        result: ToolExecutionResult,
        started_at: datetime,
        latency_ms: int,
    ) -> AgentStep | None:
        if context.agent_run_id is None:
            return None
        duplicate = await self._idempotent_step(tool, context)
        if duplicate is not None:
            duplicate_status = (duplicate.output_json or {}).get("status")
            if not (
                duplicate_status == ToolExecutionStatus.WAITING_APPROVAL.value
                and result.status != ToolExecutionStatus.WAITING_APPROVAL
            ):
                return duplicate
        sequence_number = await self._next_step_number(context.agent_run_id)
        return await self.step_repository.create(
            agent_run_id=context.agent_run_id,
            step_name=f"tool:{tool.name}",
            sequence_number=sequence_number,
            status=status,
            input_json={
                "tool_name": tool.name,
                "idempotency_key": context.idempotency_key,
                "tenant_id": str(context.tenant_id),
                "ticket_id": str(context.ticket_id)
                if context.ticket_id
                else None,
                "conversation_id": str(context.conversation_id)
                if context.conversation_id
                else None,
                "customer_id": str(context.customer_id)
                if context.customer_id
                else None,
            },
            output_json=result.model_dump(mode="json"),
            started_at=started_at,
            completed_at=datetime.now(UTC),
            latency_ms=latency_ms,
            model_name=None,
            prompt_version=None,
            error_message=(
                result.error_code.value
                if result.error_code is not None
                and status == AgentStepStatus.FAILED
                else None
            ),
        )

    async def _idempotent_result(
        self,
        *,
        tool: ToolDefinition,
        context: ToolExecutionContext,
    ) -> ToolExecutionResult | None:
        step = await self._idempotent_step(tool, context)
        if step is None:
            return None
        result = ToolExecutionResult.model_validate(step.output_json)
        result.agent_step_id = step.id
        return result

    @staticmethod
    def _execution_idempotency_key(
        *,
        tool: ToolDefinition,
        context: ToolExecutionContext,
    ) -> str:
        if context.idempotency_key:
            return context.idempotency_key
        scope = (
            context.agent_run_id
            or context.conversation_id
            or context.ticket_id
            or context.customer_id
            or uuid.uuid4()
        )
        return f"{tool.name}:{scope}:{uuid.uuid4()}"

    @staticmethod
    def _input_snapshot(
        *,
        tool_input: Any,
        context: ToolExecutionContext,
    ) -> dict[str, Any]:
        return {
            "tool_input": tool_input.model_dump(mode="json"),
            "context": context.model_dump(mode="json"),
        }

    @staticmethod
    def _execution_result_from_snapshot(
        execution: ActionExecution,
    ) -> ToolExecutionResult:
        result = ToolExecutionResult.model_validate(execution.result_snapshot)
        result.execution_id = execution.id
        result.agent_step_id = execution.agent_step_id
        result.approval_request_id = execution.approval_request_id
        return result

    async def _idempotent_step(
        self,
        tool: ToolDefinition,
        context: ToolExecutionContext,
    ) -> AgentStep | None:
        if context.agent_run_id is None or not context.idempotency_key:
            return None
        result = await self.session.execute(
            select(AgentStep)
            .where(
                AgentStep.agent_run_id == context.agent_run_id,
                AgentStep.step_name == f"tool:{tool.name}",
                AgentStep.input_json["idempotency_key"].as_string()
                == context.idempotency_key,
            )
            .order_by(AgentStep.created_at.asc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def _next_step_number(self, agent_run_id: uuid.UUID) -> int:
        steps = await self.step_repository.list_by_run(agent_run_id)
        if not steps:
            return 1
        return max(step.sequence_number for step in steps) + 1

    async def _publish_activity(
        self,
        tool: ToolDefinition,
        context: ToolExecutionContext,
        result: ToolExecutionResult,
    ) -> None:
        if context.ticket_id is None or context.conversation_id is None:
            return
        await self.publisher.publish_ai_activity(
            ticket_id=context.ticket_id,
            conversation_id=context.conversation_id,
            event_type=self._activity_event_type(result.status),
            label=tool.safe_activity_label,
            agent_run_id=context.agent_run_id,
            agent_step_id=result.agent_step_id,
            visibility="customer",
        )

    @staticmethod
    def _safe_knowledge(matches: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [
            {
                "document_id": item.get("document_id"),
                "document_title": item.get("document_title"),
                "document_type": item.get("document_type"),
                "heading": item.get("heading"),
                "content": item.get("content"),
                "score": item.get("score"),
            }
            for item in matches
        ]

    @staticmethod
    def _completed_summary(tool: ToolDefinition) -> str:
        return {
            "get_customer_context": "Customer context checked.",
            "get_order": "Order looked up.",
            "search_knowledge": "Company policy searched.",
            "get_ticket_context": "Ticket context checked.",
            "get_conversation_summary": "Conversation summary checked.",
            "check_refund_eligibility": "Refund eligibility checked.",
            "check_cancellation_eligibility": (
                "Cancellation eligibility checked."
            ),
            "check_return_replacement_eligibility": (
                "Return eligibility checked."
            ),
            "create_response_draft": "Response draft validated.",
        }.get(tool.name, "Tool completed.")

    @staticmethod
    def _latency_ms(started_counter: float) -> int:
        return int((perf_counter() - started_counter) * 1000)

    @staticmethod
    def _activity_event_type(status: ToolExecutionStatus) -> str:
        if status == ToolExecutionStatus.WAITING_APPROVAL:
            return "ai.waiting_approval"
        if status == ToolExecutionStatus.HANDOFF_REQUIRED:
            return "ai.handoff_requested"
        if status in {
            ToolExecutionStatus.BLOCKED,
            ToolExecutionStatus.FAILED,
        }:
            return "ai.blocked"
        if status == ToolExecutionStatus.COMPLETED:
            return "ai.step_completed"
        return "ai.step_started"
