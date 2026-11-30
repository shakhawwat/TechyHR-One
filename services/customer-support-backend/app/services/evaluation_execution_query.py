import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Float, Select, String, and_, case, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.evaluation_case_result import EvaluationCaseResult
from app.models.evaluation_dataset import EvaluationDataset
from app.models.evaluation_execution import EvaluationExecution
from app.models.user import User
from app.schemas.evaluation import (
    EvaluationExecutionListItem,
    EvaluationExecutionListResponse,
)
from app.services.pagination import normalize_pagination, total_pages


class EvaluationExecutionQueryService:
    SORT_COLUMNS = {
        "created_at": EvaluationExecution.created_at,
        "started_at": EvaluationExecution.started_at,
        "completed_at": EvaluationExecution.completed_at,
        "status": EvaluationExecution.status,
        "total_cases": EvaluationExecution.total_cases,
        "passed_cases": EvaluationExecution.passed_cases,
        "failed_cases": EvaluationExecution.failed_cases,
        "error_cases": EvaluationExecution.error_cases,
    }

    SAFE_CONFIGURATION_KEYS = {"executor", "workflow_name", "workflow_version", "model_name"}

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_executions(
        self,
        *,
        tenant_id: uuid.UUID,
        page: int = 1,
        page_size: int = 25,
        search: str | None = None,
        status: str | None = None,
        dataset_id: uuid.UUID | None = None,
        dataset_status: str | None = None,
        triggered_by_user_id: uuid.UUID | None = None,
        created_from: datetime | None = None,
        created_to: datetime | None = None,
        started_from: datetime | None = None,
        started_to: datetime | None = None,
        completed_from: datetime | None = None,
        completed_to: datetime | None = None,
        has_errors: bool | None = None,
        min_pass_rate: float | None = None,
        max_pass_rate: float | None = None,
        sort_by: str = "created_at",
        sort_order: str = "desc",
    ) -> EvaluationExecutionListResponse:
        page, page_size = normalize_pagination(page, page_size)
        result_summary = self._result_summary_subquery()
        pass_rate = self._rate_expression(EvaluationExecution.passed_cases)

        base = (
            select(EvaluationExecution.id)
            .join(EvaluationDataset, EvaluationDataset.id == EvaluationExecution.dataset_id)
            .join(User, User.id == EvaluationExecution.triggered_by_user_id)
            .outerjoin(result_summary, result_summary.c.execution_id == EvaluationExecution.id)
            .where(EvaluationDataset.tenant_id == tenant_id)
        )
        base = self._apply_filters(
            base,
            pass_rate=pass_rate,
            search=search,
            status=status,
            dataset_id=dataset_id,
            dataset_status=dataset_status,
            triggered_by_user_id=triggered_by_user_id,
            created_from=created_from,
            created_to=created_to,
            started_from=started_from,
            started_to=started_to,
            completed_from=completed_from,
            completed_to=completed_to,
            has_errors=has_errors,
            min_pass_rate=min_pass_rate,
            max_pass_rate=max_pass_rate,
        )

        total = await self._count(base)
        sort_column = pass_rate if sort_by == "pass_rate" else self.SORT_COLUMNS.get(sort_by, EvaluationExecution.created_at)
        ordering = sort_column.asc() if sort_order == "asc" else sort_column.desc()
        page_ids = [
            row[0]
            for row in (
                await self.session.execute(
                    base.order_by(ordering, EvaluationExecution.id.desc())
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            ).all()
        ]
        if not page_ids:
            return EvaluationExecutionListResponse(
                items=[],
                page=page,
                page_size=page_size,
                total=total,
                total_pages=total_pages(total, page_size),
            )

        rows = (
            await self.session.execute(
                select(
                    EvaluationExecution.id,
                    EvaluationExecution.dataset_id,
                    EvaluationDataset.name.label("dataset_name"),
                    EvaluationDataset.version.label("dataset_version"),
                    EvaluationDataset.status.label("dataset_status"),
                    EvaluationExecution.triggered_by_user_id,
                    User.full_name.label("triggered_by_name"),
                    EvaluationExecution.status,
                    EvaluationExecution.started_at,
                    EvaluationExecution.completed_at,
                    EvaluationExecution.created_at,
                    EvaluationExecution.total_cases,
                    EvaluationExecution.passed_cases,
                    EvaluationExecution.failed_cases,
                    EvaluationExecution.error_cases,
                    EvaluationExecution.configuration_json,
                    result_summary.c.average_latency_ms,
                    result_summary.c.safety_violation_count,
                )
                .join(EvaluationDataset, EvaluationDataset.id == EvaluationExecution.dataset_id)
                .join(User, User.id == EvaluationExecution.triggered_by_user_id)
                .outerjoin(result_summary, result_summary.c.execution_id == EvaluationExecution.id)
                .where(
                    EvaluationExecution.id.in_(page_ids),
                    EvaluationDataset.tenant_id == tenant_id,
                )
                .order_by(ordering, EvaluationExecution.id.desc())
            )
        ).all()

        return EvaluationExecutionListResponse(
            items=[
                EvaluationExecutionListItem(
                    id=row.id,
                    dataset_id=row.dataset_id,
                    dataset_name=row.dataset_name,
                    dataset_version=row.dataset_version,
                    dataset_status=row.dataset_status,
                    triggered_by_user_id=row.triggered_by_user_id,
                    triggered_by_name=row.triggered_by_name,
                    status=row.status,
                    started_at=row.started_at,
                    completed_at=row.completed_at,
                    created_at=row.created_at,
                    duration_ms=self._duration_ms(row.started_at, row.completed_at),
                    total_cases=row.total_cases,
                    passed_cases=row.passed_cases,
                    failed_cases=row.failed_cases,
                    error_cases=row.error_cases,
                    pass_rate=self._rate(row.passed_cases, row.total_cases),
                    failure_rate=self._rate(row.failed_cases, row.total_cases),
                    error_rate=self._rate(row.error_cases, row.total_cases),
                    average_latency_ms=(
                        float(row.average_latency_ms)
                        if row.average_latency_ms is not None
                        else None
                    ),
                    safety_violation_count=(
                        int(row.safety_violation_count or 0)
                        if row.safety_violation_count is not None
                        else None
                    ),
                    has_errors=row.error_cases > 0 or row.status == "failed",
                    configuration_summary=self._configuration_summary(row.configuration_json),
                )
                for row in rows
            ],
            page=page,
            page_size=page_size,
            total=total,
            total_pages=total_pages(total, page_size),
        )

    @staticmethod
    def _result_summary_subquery():
        return (
            select(
                EvaluationCaseResult.execution_id.label("execution_id"),
                func.avg(EvaluationCaseResult.latency_ms).label("average_latency_ms"),
                func.sum(
                    func.jsonb_array_length(EvaluationCaseResult.safety_violations_json)
                ).label("safety_violation_count"),
            )
            .group_by(EvaluationCaseResult.execution_id)
            .subquery()
        )

    @staticmethod
    def _rate_expression(numerator):
        return case(
            (
                EvaluationExecution.total_cases > 0,
                cast(numerator, Float) / cast(EvaluationExecution.total_cases, Float),
            ),
            else_=None,
        )

    @staticmethod
    def _apply_filters(
        statement: Select[tuple[uuid.UUID]],
        *,
        pass_rate,
        search: str | None,
        status: str | None,
        dataset_id: uuid.UUID | None,
        dataset_status: str | None,
        triggered_by_user_id: uuid.UUID | None,
        created_from: datetime | None,
        created_to: datetime | None,
        started_from: datetime | None,
        started_to: datetime | None,
        completed_from: datetime | None,
        completed_to: datetime | None,
        has_errors: bool | None,
        min_pass_rate: float | None,
        max_pass_rate: float | None,
    ) -> Select[tuple[uuid.UUID]]:
        filters = []
        if search:
            pattern = f"%{search.strip()}%"
            filters.append(
                or_(
                    cast(EvaluationExecution.id, String).ilike(pattern),
                    EvaluationDataset.name.ilike(pattern),
                    EvaluationDataset.version.ilike(pattern),
                    User.full_name.ilike(pattern),
                )
            )
        if status:
            filters.append(EvaluationExecution.status == status)
        if dataset_id is not None:
            filters.append(EvaluationExecution.dataset_id == dataset_id)
        if dataset_status:
            filters.append(EvaluationDataset.status == dataset_status)
        if triggered_by_user_id is not None:
            filters.append(EvaluationExecution.triggered_by_user_id == triggered_by_user_id)
        if created_from is not None:
            filters.append(EvaluationExecution.created_at >= created_from)
        if created_to is not None:
            filters.append(EvaluationExecution.created_at <= created_to)
        if started_from is not None:
            filters.append(EvaluationExecution.started_at >= started_from)
        if started_to is not None:
            filters.append(EvaluationExecution.started_at <= started_to)
        if completed_from is not None:
            filters.append(EvaluationExecution.completed_at >= completed_from)
        if completed_to is not None:
            filters.append(EvaluationExecution.completed_at <= completed_to)
        if has_errors is True:
            filters.append(or_(EvaluationExecution.error_cases > 0, EvaluationExecution.status == "failed"))
        if has_errors is False:
            filters.append(and_(EvaluationExecution.error_cases == 0, EvaluationExecution.status != "failed"))
        if min_pass_rate is not None:
            filters.append(pass_rate >= min_pass_rate)
        if max_pass_rate is not None:
            filters.append(pass_rate <= max_pass_rate)
        if filters:
            statement = statement.where(and_(*filters))
        return statement

    async def _count(self, statement: Select[tuple[uuid.UUID]]) -> int:
        count_statement = select(func.count()).select_from(statement.order_by(None).subquery())
        return int((await self.session.execute(count_statement)).scalar_one())

    @staticmethod
    def _rate(value: int, total: int) -> float | None:
        if total <= 0:
            return None
        return value / total

    @staticmethod
    def _duration_ms(started_at: datetime | None, completed_at: datetime | None) -> int | None:
        if started_at is None or completed_at is None:
            return None
        return max(int((completed_at - started_at).total_seconds() * 1000), 0)

    @classmethod
    def _configuration_summary(cls, configuration: dict[str, Any] | None) -> dict[str, Any]:
        if not configuration:
            return {}
        return {
            key: configuration[key]
            for key in cls.SAFE_CONFIGURATION_KEYS
            if key in configuration and isinstance(configuration[key], str | int | float | bool)
        }
