import uuid
from datetime import datetime

from sqlalchemy import Select, String, and_, case, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent_run import AgentRiskLevel, AgentRun, AgentRunStatus
from app.models.agent_run_evaluation import AgentRunEvaluation
from app.models.agent_step import AgentStep
from app.models.approval_request import ApprovalRequest
from app.models.customer import Customer
from app.models.ticket import Ticket
from app.models.tenant import TenantMembershipRole
from app.models.user import User
from app.schemas.agent import AgentRunListItem, AgentRunListResponse
from app.services.pagination import normalize_pagination, total_pages


class AgentRunQueryService:
    SORT_COLUMNS = {
        "created_at": AgentRun.created_at,
        "started_at": AgentRun.started_at,
        "completed_at": AgentRun.completed_at,
        "status": AgentRun.status,
        "risk_level": AgentRun.risk_level,
    }

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_agent_runs(
        self,
        *,
        current_user: User,
        current_role: TenantMembershipRole,
        tenant_id: uuid.UUID,
        page: int = 1,
        page_size: int = 25,
        search: str | None = None,
        status: AgentRunStatus | None = None,
        intent: str | None = None,
        risk_level: AgentRiskLevel | None = None,
        ticket_id: uuid.UUID | None = None,
        customer_id: uuid.UUID | None = None,
        requires_approval: bool | None = None,
        has_error: bool | None = None,
        created_from: datetime | None = None,
        created_to: datetime | None = None,
        sort_by: str = "created_at",
        sort_order: str = "desc",
    ) -> AgentRunListResponse:
        page, page_size = normalize_pagination(page, page_size)
        step_summary = self._step_summary_subquery()
        approval_summary = self._approval_summary_subquery()
        evaluation_summary = self._evaluation_summary_subquery()

        base = (
            select(AgentRun.id)
            .join(Ticket, Ticket.id == AgentRun.ticket_id)
            .join(Customer, Customer.id == Ticket.customer_id)
            .join(User, User.id == Customer.user_id)
            .where(Ticket.tenant_id == tenant_id)
        )
        base = self._apply_authorization(base, current_user, current_role)
        base = self._apply_filters(
            base,
            search=search,
            status=status,
            intent=intent,
            risk_level=risk_level,
            ticket_id=ticket_id,
            customer_id=customer_id,
            requires_approval=requires_approval,
            has_error=has_error,
            created_from=created_from,
            created_to=created_to,
        )

        total = await self._count(base)
        sort_column = self.SORT_COLUMNS.get(sort_by, AgentRun.created_at)
        ordering = (
            sort_column.asc()
            if sort_order == "asc"
            else sort_column.desc()
        )

        page_ids = [
            row[0]
            for row in (
                await self.session.execute(
                    base.order_by(ordering, AgentRun.id.desc())
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            ).all()
        ]
        if not page_ids:
            return AgentRunListResponse(
                items=[],
                page=page,
                page_size=page_size,
                total=total,
                total_pages=total_pages(total, page_size),
            )

        rows = (
            await self.session.execute(
                select(
                    AgentRun.id,
                    AgentRun.created_at,
                    AgentRun.updated_at,
                    AgentRun.ticket_id,
                    Ticket.ticket_number,
                    Ticket.subject.label("ticket_subject"),
                    Ticket.customer_id,
                    User.full_name.label("customer_name"),
                    AgentRun.status,
                    AgentRun.intent,
                    AgentRun.risk_level,
                    AgentRun.requires_approval,
                    approval_summary.c.approval_status,
                    func.coalesce(step_summary.c.step_count, 0).label(
                        "step_count"
                    ),
                    AgentRun.started_at,
                    AgentRun.completed_at,
                    AgentRun.failed_at,
                    AgentRun.error_message,
                    evaluation_summary.c.evaluation_status,
                )
                .join(Ticket, Ticket.id == AgentRun.ticket_id)
                .join(Customer, Customer.id == Ticket.customer_id)
                .join(User, User.id == Customer.user_id)
                .outerjoin(
                    step_summary,
                    step_summary.c.agent_run_id == AgentRun.id,
                )
                .outerjoin(
                    approval_summary,
                    approval_summary.c.agent_run_id == AgentRun.id,
                )
                .outerjoin(
                    evaluation_summary,
                    evaluation_summary.c.agent_run_id == AgentRun.id,
                )
                .where(AgentRun.id.in_(page_ids))
                .where(Ticket.tenant_id == tenant_id)
                .order_by(ordering, AgentRun.id.desc())
            )
        ).all()

        return AgentRunListResponse(
            items=[
                AgentRunListItem(
                    id=row.id,
                    created_at=row.created_at,
                    updated_at=row.updated_at,
                    ticket_id=row.ticket_id,
                    ticket_number=row.ticket_number,
                    ticket_subject=row.ticket_subject,
                    customer_id=row.customer_id,
                    customer_name=row.customer_name,
                    status=row.status,
                    intent=row.intent,
                    risk_level=row.risk_level,
                    requires_approval=row.requires_approval,
                    approval_status=row.approval_status,
                    step_count=int(row.step_count),
                    started_at=row.started_at,
                    completed_at=row.completed_at,
                    duration_ms=self._duration_ms(row),
                    has_error=bool(row.failed_at or row.error_message),
                    error_code=(
                        "run_failed"
                        if row.failed_at or row.error_message
                        else None
                    ),
                    evaluation_status=(
                        row.evaluation_status or "not_reviewed"
                    ),
                )
                for row in rows
            ],
            page=page,
            page_size=page_size,
            total=total,
            total_pages=total_pages(total, page_size),
        )

    @staticmethod
    def _step_summary_subquery():
        return (
            select(
                AgentStep.agent_run_id.label("agent_run_id"),
                func.count(AgentStep.id).label("step_count"),
            )
            .group_by(AgentStep.agent_run_id)
            .subquery()
        )

    @staticmethod
    def _approval_summary_subquery():
        return (
            select(
                ApprovalRequest.agent_run_id.label("agent_run_id"),
                func.max(cast(ApprovalRequest.status, String)).label(
                    "approval_status"
                ),
            )
            .group_by(ApprovalRequest.agent_run_id)
            .subquery()
        )

    @staticmethod
    def _evaluation_summary_subquery():
        final_count = func.sum(
            case((AgentRunEvaluation.is_final.is_(True), 1), else_=0)
        )
        draft_count = func.count(AgentRunEvaluation.id)
        return (
            select(
                AgentRunEvaluation.agent_run_id.label("agent_run_id"),
                case(
                    (final_count > 0, "final"),
                    (draft_count > 0, "draft"),
                    else_="not_reviewed",
                ).label("evaluation_status"),
            )
            .group_by(AgentRunEvaluation.agent_run_id)
            .subquery()
        )

    @staticmethod
    def _apply_authorization(
        statement: Select[tuple[uuid.UUID]],
        current_user: User,
        current_role: TenantMembershipRole,
    ) -> Select[tuple[uuid.UUID]]:
        if current_role in {
            TenantMembershipRole.SUPERVISOR,
            TenantMembershipRole.ADMINISTRATOR,
        }:
            return statement

        return statement.where(Ticket.assigned_to_id == current_user.id)

    @staticmethod
    def _apply_filters(
        statement: Select[tuple[uuid.UUID]],
        *,
        search: str | None,
        status: AgentRunStatus | None,
        intent: str | None,
        risk_level: AgentRiskLevel | None,
        ticket_id: uuid.UUID | None,
        customer_id: uuid.UUID | None,
        requires_approval: bool | None,
        has_error: bool | None,
        created_from: datetime | None,
        created_to: datetime | None,
    ) -> Select[tuple[uuid.UUID]]:
        filters = []
        if search:
            pattern = f"%{search.strip()}%"
            filters.append(
                or_(
                    cast(AgentRun.id, String).ilike(pattern),
                    Ticket.ticket_number.ilike(pattern),
                    Ticket.subject.ilike(pattern),
                    User.full_name.ilike(pattern),
                )
            )
        if status is not None:
            filters.append(AgentRun.status == status)
        if intent:
            filters.append(AgentRun.intent == intent)
        if risk_level is not None:
            filters.append(AgentRun.risk_level == risk_level)
        if ticket_id is not None:
            filters.append(AgentRun.ticket_id == ticket_id)
        if customer_id is not None:
            filters.append(Ticket.customer_id == customer_id)
        if requires_approval is not None:
            filters.append(AgentRun.requires_approval == requires_approval)
        if has_error is True:
            filters.append(
                or_(
                    AgentRun.failed_at.is_not(None),
                    AgentRun.error_message.is_not(None),
                    AgentRun.status == AgentRunStatus.FAILED,
                )
            )
        if has_error is False:
            filters.append(
                and_(
                    AgentRun.failed_at.is_(None),
                    AgentRun.error_message.is_(None),
                    AgentRun.status != AgentRunStatus.FAILED,
                )
            )
        if created_from is not None:
            filters.append(AgentRun.created_at >= created_from)
        if created_to is not None:
            filters.append(AgentRun.created_at <= created_to)
        if filters:
            statement = statement.where(and_(*filters))
        return statement

    async def _count(
        self,
        statement: Select[tuple[uuid.UUID]],
    ) -> int:
        count_statement = select(func.count()).select_from(
            statement.order_by(None).subquery()
        )
        return int((await self.session.execute(count_statement)).scalar_one())

    @staticmethod
    def _duration_ms(row: object) -> int | None:
        started_at = getattr(row, "started_at", None)
        completed_at = (
            getattr(row, "completed_at", None)
            or getattr(row, "failed_at", None)
        )
        if started_at is None or completed_at is None:
            return None
        return max(int((completed_at - started_at).total_seconds() * 1000), 0)
