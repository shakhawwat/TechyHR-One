from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import BusinessRuleError, ResourceNotFoundError
from app.models.action_execution import ActionExecution, ActionExecutionStatus
from app.models.conversation import (
    Conversation,
    ConversationOwnerType,
    ConversationRuntimeState,
)
from app.models.notification import Notification
from app.models.support_queue import SupportQueue
from app.models.ticket import Ticket
from app.schemas.tool_execution import (
    AIActivityFeedRead,
    AIActivityItemRead,
    AIOperationsOverviewRead,
    AIOperationsPeriodRead,
    ActionExecutionDetailRead,
    ActionExecutionListRead,
    ActionExecutionRead,
    ToolExecutionResult,
)


TERMINAL_STATUSES = {
    ActionExecutionStatus.COMPLETED,
    ActionExecutionStatus.FAILED,
    ActionExecutionStatus.BLOCKED,
    ActionExecutionStatus.CANCELLED,
}

ALLOWED_TRANSITIONS: dict[ActionExecutionStatus, set[ActionExecutionStatus]] = {
    ActionExecutionStatus.PLANNED: {
        ActionExecutionStatus.RUNNING,
        ActionExecutionStatus.BLOCKED,
        ActionExecutionStatus.FAILED,
        ActionExecutionStatus.CANCELLED,
    },
    ActionExecutionStatus.RUNNING: {
        ActionExecutionStatus.WAITING_APPROVAL,
        ActionExecutionStatus.WAITING_HUMAN,
        ActionExecutionStatus.COMPLETED,
        ActionExecutionStatus.FAILED,
        ActionExecutionStatus.BLOCKED,
        ActionExecutionStatus.CANCELLED,
    },
    ActionExecutionStatus.WAITING_APPROVAL: {
        ActionExecutionStatus.RUNNING,
        ActionExecutionStatus.COMPLETED,
        ActionExecutionStatus.FAILED,
        ActionExecutionStatus.BLOCKED,
        ActionExecutionStatus.CANCELLED,
    },
    ActionExecutionStatus.WAITING_HUMAN: {
        ActionExecutionStatus.CANCELLED,
        ActionExecutionStatus.BLOCKED,
    },
    ActionExecutionStatus.COMPLETED: set(),
    ActionExecutionStatus.FAILED: set(),
    ActionExecutionStatus.BLOCKED: set(),
    ActionExecutionStatus.CANCELLED: set(),
}


class ActionExecutionService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def resolve_or_create(
        self,
        *,
        tenant_id: uuid.UUID,
        tool_name: str,
        action_type: str,
        idempotency_key: str,
        input_snapshot: dict[str, Any],
        agent_run_id: uuid.UUID | None = None,
        conversation_id: uuid.UUID | None = None,
        ticket_id: uuid.UUID | None = None,
    ) -> tuple[ActionExecution, bool]:
        existing = await self.get_by_idempotency_key(
            tenant_id=tenant_id,
            idempotency_key=idempotency_key,
        )
        if existing is not None:
            if (
                existing.tool_name != tool_name
                or existing.action_type != action_type
            ):
                raise BusinessRuleError("idempotency_conflict")
            return existing, False

        execution = ActionExecution(
            tenant_id=tenant_id,
            agent_run_id=agent_run_id,
            conversation_id=conversation_id,
            ticket_id=ticket_id,
            tool_name=tool_name,
            action_type=action_type,
            idempotency_key=idempotency_key,
            input_snapshot=input_snapshot,
            status=ActionExecutionStatus.PLANNED,
        )
        self.session.add(execution)
        await self.session.flush()
        await self.session.refresh(execution)
        return execution, True

    async def get_by_idempotency_key(
        self,
        *,
        tenant_id: uuid.UUID,
        idempotency_key: str,
    ) -> ActionExecution | None:
        result = await self.session.execute(
            select(ActionExecution)
            .where(
                ActionExecution.tenant_id == tenant_id,
                ActionExecution.idempotency_key == idempotency_key,
            )
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def get(
        self,
        execution_id: uuid.UUID,
        *,
        tenant_id: uuid.UUID,
    ) -> ActionExecution:
        result = await self.session.execute(
            select(ActionExecution)
            .options(selectinload(ActionExecution.approval_request))
            .where(
                ActionExecution.id == execution_id,
                ActionExecution.tenant_id == tenant_id,
            )
        )
        execution = result.scalar_one_or_none()
        if execution is None:
            raise ResourceNotFoundError("Action execution not found.")
        return execution

    async def transition(
        self,
        execution: ActionExecution,
        status: ActionExecutionStatus,
        *,
        safe_error: str | None = None,
        error_code: str | None = None,
    ) -> ActionExecution:
        if status == execution.status:
            return execution
        if status not in ALLOWED_TRANSITIONS[execution.status]:
            raise BusinessRuleError(
                f"Invalid action execution transition: {execution.status.value} -> {status.value}."
            )
        now = datetime.now(UTC)
        if status == ActionExecutionStatus.RUNNING:
            execution.started_at = execution.started_at or now
            execution.attempt_count += 1
        if status in TERMINAL_STATUSES:
            execution.completed_at = now
        execution.status = status
        execution.last_error_code = error_code
        execution.last_error_message_safe = safe_error
        await self.session.flush()
        return execution

    async def record_result(
        self,
        execution: ActionExecution,
        result: ToolExecutionResult,
        *,
        agent_step_id: uuid.UUID | None = None,
        approval_request_id: uuid.UUID | None = None,
    ) -> ActionExecution:
        execution.agent_step_id = agent_step_id or execution.agent_step_id
        execution.approval_request_id = (
            approval_request_id or result.approval_request_id
            or execution.approval_request_id
        )
        execution.requires_approval = result.requires_approval
        execution.handoff_required = result.handoff_required
        if result.handoff_required:
            execution.handoff_reason = (
                str(result.result.get("reason"))
                if result.result.get("reason")
                else execution.handoff_reason
            )
        execution.result_snapshot = result.model_dump(mode="json")
        execution.last_error_code = (
            result.error_code.value if result.error_code is not None else None
        )
        execution.last_error_message_safe = (
            result.safe_summary if result.error_code is not None else None
        )
        await self.session.flush()
        await self.session.refresh(execution)
        return execution

    async def mark_approval_rejected(
        self,
        *,
        approval_request_id: uuid.UUID,
        tenant_id: uuid.UUID,
    ) -> ActionExecution | None:
        execution = await self._by_approval(
            approval_request_id=approval_request_id,
            tenant_id=tenant_id,
        )
        if execution is None:
            return None
        await self.transition(
            execution,
            ActionExecutionStatus.CANCELLED,
            safe_error="approval_rejected",
            error_code="approval_rejected",
        )
        execution.result_snapshot = {
            **dict(execution.result_snapshot or {}),
            "status": "cancelled",
            "safe_summary": "Supervisor rejected this action.",
            "error_code": "approval_rejected",
        }
        await self.session.flush()
        return execution

    async def resume_for_approval(
        self,
        *,
        approval_request_id: uuid.UUID,
        tenant_id: uuid.UUID,
        resumed_by_id: uuid.UUID | None = None,
    ) -> ToolExecutionResult | None:
        execution = await self._by_approval(
            approval_request_id=approval_request_id,
            tenant_id=tenant_id,
        )
        if execution is None:
            return None
        execution = await self.get(execution.id, tenant_id=tenant_id)
        from app.services.action_executor import ActionExecutor

        return await ActionExecutor(self.session).resume_execution(
            execution,
            resumed_by_id=resumed_by_id,
        )

    async def _by_approval(
        self,
        *,
        approval_request_id: uuid.UUID,
        tenant_id: uuid.UUID,
    ) -> ActionExecution | None:
        result = await self.session.execute(
            select(ActionExecution)
            .where(
                ActionExecution.tenant_id == tenant_id,
                ActionExecution.approval_request_id == approval_request_id,
            )
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def list(
        self,
        *,
        tenant_id: uuid.UUID,
        page: int,
        page_size: int,
        status: ActionExecutionStatus | None = None,
        tool_name: str | None = None,
        action_type: str | None = None,
        conversation_id: uuid.UUID | None = None,
        ticket_id: uuid.UUID | None = None,
        agent_run_id: uuid.UUID | None = None,
    ) -> ActionExecutionListRead:
        filters = [ActionExecution.tenant_id == tenant_id]
        if status is not None:
            filters.append(ActionExecution.status == status)
        if tool_name is not None:
            filters.append(ActionExecution.tool_name == tool_name)
        if action_type is not None:
            filters.append(ActionExecution.action_type == action_type)
        if conversation_id is not None:
            filters.append(ActionExecution.conversation_id == conversation_id)
        if ticket_id is not None:
            filters.append(ActionExecution.ticket_id == ticket_id)
        if agent_run_id is not None:
            filters.append(ActionExecution.agent_run_id == agent_run_id)

        total = int(
            (
                await self.session.execute(
                    select(func.count(ActionExecution.id)).where(*filters)
                )
            ).scalar_one()
            or 0
        )
        rows = (
            await self.session.execute(
                select(ActionExecution)
                .where(*filters)
                .order_by(ActionExecution.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).scalars().all()
        return ActionExecutionListRead(
            items=[self.read(row) for row in rows],
            total=total,
            page=page,
            page_size=page_size,
        )

    async def activity(
        self,
        *,
        tenant_id: uuid.UUID,
        limit: int,
    ) -> AIActivityFeedRead:
        rows = (
            await self.session.execute(
                select(ActionExecution)
                .where(ActionExecution.tenant_id == tenant_id)
                .order_by(ActionExecution.updated_at.desc())
                .limit(limit)
            )
        ).scalars().all()
        items = [
            AIActivityItemRead(
                event=f"execution.{row.status.value}",
                label=self._safe_summary(row),
                conversation_id=row.conversation_id,
                ticket_id=row.ticket_id,
                execution_id=row.id,
                status=row.status.value,
                occurred_at=row.updated_at,
            )
            for row in rows
        ]
        return AIActivityFeedRead(
            items=items,
            total=len(items),
            limit=limit,
        )

    async def ai_operations(
        self,
        *,
        tenant_id: uuid.UUID,
        start_at: datetime | None,
        end_at: datetime | None,
    ) -> AIOperationsOverviewRead:
        start, end = self._window(start_at, end_at)
        ai_states = {
            ConversationRuntimeState.ACTIVE,
            ConversationRuntimeState.AI_WORKING,
        }
        human_states = {
            ConversationRuntimeState.HUMAN_WORKING,
            ConversationRuntimeState.WAITING_CUSTOMER,
        }
        conversation_counts = (
            await self.session.execute(
                select(
                    func.count()
                    .filter(
                        Conversation.owner_type == ConversationOwnerType.AI,
                        Conversation.runtime_state.in_(ai_states),
                    )
                    .label("ai_handling_now"),
                    func.count()
                    .filter(
                        Conversation.owner_type == ConversationOwnerType.HUMAN,
                        Conversation.runtime_state.in_(human_states),
                    )
                    .label("human_handling_now"),
                    func.count()
                    .filter(
                        Conversation.runtime_state
                        == ConversationRuntimeState.WAITING_APPROVAL,
                    )
                    .label("waiting_approval"),
                    func.count()
                    .filter(
                        Conversation.runtime_state
                        == ConversationRuntimeState.HANDOFF_PENDING,
                    )
                    .label("handoff_pending"),
                )
                .join(Ticket, Conversation.ticket_id == Ticket.id)
                .where(Ticket.tenant_id == tenant_id)
            )
        ).one()
        execution_counts = (
            await self.session.execute(
                select(
                    func.count()
                    .filter(ActionExecution.status == ActionExecutionStatus.BLOCKED)
                    .label("blocked"),
                    func.count()
                    .filter(ActionExecution.status == ActionExecutionStatus.FAILED)
                    .label("failed"),
                    func.count()
                    .filter(
                        ActionExecution.status
                        == ActionExecutionStatus.WAITING_HUMAN,
                    )
                    .label("handoffs"),
                    func.count().label("total"),
                ).where(
                    ActionExecution.tenant_id == tenant_id,
                    ActionExecution.created_at >= start,
                    ActionExecution.created_at <= end,
                )
            )
        ).one()
        sla_risks = int(
            (
                await self.session.execute(
                    select(func.count(Notification.id))
                    .outerjoin(Ticket, Notification.ticket_id == Ticket.id)
                    .outerjoin(SupportQueue, Notification.queue_id == SupportQueue.id)
                    .where(
                        Notification.created_at >= start,
                        Notification.created_at <= end,
                        Notification.notification_type.in_(
                            {"sla_warning", "sla_breached"}
                        ),
                        or_(
                            Ticket.tenant_id == tenant_id,
                            SupportQueue.tenant_id == tenant_id,
                        ),
                    )
                )
            ).scalar_one()
            or 0
        )
        total_executions = int(execution_counts.total or 0)
        human_handoffs = int(execution_counts.handoffs or 0)
        return AIOperationsOverviewRead(
            ai_handling_now=int(conversation_counts.ai_handling_now or 0),
            human_handling_now=int(conversation_counts.human_handling_now or 0),
            waiting_approval=int(conversation_counts.waiting_approval or 0),
            handoff_pending=int(conversation_counts.handoff_pending or 0),
            autonomous_resolutions=None,
            human_handoffs=human_handoffs,
            policy_blocked=int(execution_counts.blocked or 0),
            execution_failures=int(execution_counts.failed or 0),
            autonomous_resolution_rate=None,
            handoff_rate=self._rate(human_handoffs, total_executions),
            sla_risks=sla_risks,
            period=AIOperationsPeriodRead(start_at=start, end_at=end),
        )

    def read(self, execution: ActionExecution) -> ActionExecutionRead:
        return ActionExecutionRead(
            id=execution.id,
            tenant_id=execution.tenant_id,
            agent_run_id=execution.agent_run_id,
            agent_step_id=execution.agent_step_id,
            conversation_id=execution.conversation_id,
            ticket_id=execution.ticket_id,
            tool_name=execution.tool_name,
            action_type=execution.action_type,
            status=execution.status.value,
            idempotency_key=execution.idempotency_key,
            requires_approval=execution.requires_approval,
            approval_request_id=execution.approval_request_id,
            handoff_required=execution.handoff_required,
            handoff_reason=execution.handoff_reason,
            attempt_count=execution.attempt_count,
            last_error_code=execution.last_error_code,
            last_error_message_safe=execution.last_error_message_safe,
            safe_summary=self._safe_summary(execution),
            started_at=execution.started_at,
            completed_at=execution.completed_at,
            created_at=execution.created_at,
            updated_at=execution.updated_at,
        )

    def detail(self, execution: ActionExecution) -> ActionExecutionDetailRead:
        base = self.read(execution).model_dump()
        approval = execution.approval_request
        return ActionExecutionDetailRead(
            **base,
            result=self._safe_result(execution),
            approval_status=approval.status.value if approval is not None else None,
        )

    @staticmethod
    def _safe_result(execution: ActionExecution) -> dict[str, Any]:
        result = dict(execution.result_snapshot or {})
        return {
            "status": result.get("status"),
            "safe_summary": result.get("safe_summary"),
            "error_code": result.get("error_code"),
            "requires_approval": result.get("requires_approval"),
            "handoff_required": result.get("handoff_required"),
        }

    @staticmethod
    def _safe_summary(execution: ActionExecution) -> str:
        return (
            dict(execution.result_snapshot or {}).get("safe_summary")
            or execution.last_error_message_safe
            or execution.tool_name.replace("_", " ").title()
        )

    @staticmethod
    def _window(
        start_at: datetime | None,
        end_at: datetime | None,
    ) -> tuple[datetime, datetime]:
        end = end_at or datetime.now(UTC)
        start = start_at or end - timedelta(days=7)
        return start, end

    @staticmethod
    def _rate(numerator: int, denominator: int) -> float:
        if denominator <= 0:
            return 0.0
        return round(numerator / denominator, 4)
