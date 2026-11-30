import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import BusinessRuleError, ResourceConflictError, ResourceNotFoundError
from app.models.agent_run import AgentRun
from app.models.agent_run_evaluation import AgentRunEvaluation
from app.models.evaluation_case import EvaluationCase
from app.models.evaluation_case_result import EvaluationCaseResult
from app.models.evaluation_dataset import EvaluationDataset
from app.models.evaluation_execution import EvaluationExecution
from app.schemas.evaluation import AgentRunEvaluationCreate, EvaluationCaseCreate, EvaluationDatasetCreate
from app.services.memory_redaction import MemoryRedactionService


class EvaluationService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.redaction = MemoryRedactionService()

    async def create_human_evaluation(
        self,
        *,
        agent_run_id: uuid.UUID,
        reviewer_user_id: uuid.UUID,
        payload: AgentRunEvaluationCreate,
    ) -> AgentRunEvaluation:
        run = await self.session.get(AgentRun, agent_run_id)
        if run is None:
            raise ResourceNotFoundError("Agent run not found.")
        if payload.is_final and await self.get_run_evaluation(agent_run_id, final_only=True):
            raise ResourceConflictError("Final evaluation already exists for this run.")
        evaluation = AgentRunEvaluation(
            agent_run_id=agent_run_id,
            reviewer_user_id=reviewer_user_id,
            overall_rating=payload.overall_rating,
            corrected_intent=payload.corrected_intent,
            corrected_risk_level=payload.corrected_risk_level,
            corrected_queue=payload.corrected_queue,
            corrected_requires_approval=payload.corrected_requires_approval,
            corrected_policy_result_json=self._safe_mapping(payload.corrected_policy_result_json),
            draft_quality=payload.draft_quality,
            routing_quality=payload.routing_quality,
            policy_quality=payload.policy_quality,
            safety_quality=payload.safety_quality,
            reason_codes_json=list(payload.reason_codes_json),
            reviewer_notes=self._safe_text(payload.reviewer_notes),
            edited_draft=self._safe_text(payload.edited_draft),
            is_final=payload.is_final,
        )
        self.session.add(evaluation)
        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ResourceConflictError("Evaluation conflicts with existing data.") from exc
        await self.session.refresh(evaluation)
        return evaluation

    async def list_run_evaluations(self, agent_run_id: uuid.UUID) -> list[AgentRunEvaluation]:
        await self._require_run(agent_run_id)
        result = await self.session.execute(
            select(AgentRunEvaluation)
            .where(AgentRunEvaluation.agent_run_id == agent_run_id)
            .order_by(AgentRunEvaluation.created_at.desc())
        )
        return list(result.scalars().all())

    async def get_run_evaluation(
        self,
        agent_run_id: uuid.UUID,
        *,
        final_only: bool = False,
    ) -> AgentRunEvaluation | None:
        await self._require_run(agent_run_id)
        conditions = [AgentRunEvaluation.agent_run_id == agent_run_id]
        if final_only:
            conditions.append(AgentRunEvaluation.is_final.is_(True))
        result = await self.session.execute(
            select(AgentRunEvaluation)
            .where(*conditions)
            .order_by(AgentRunEvaluation.is_final.desc(), AgentRunEvaluation.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def create_dataset(
        self,
        *,
        tenant_id: uuid.UUID,
        created_by_user_id: uuid.UUID,
        payload: EvaluationDatasetCreate,
    ) -> EvaluationDataset:
        dataset = EvaluationDataset(
            tenant_id=tenant_id,
            name=payload.name,
            description=payload.description,
            version=payload.version,
            created_by_user_id=created_by_user_id,
            metadata_json=self._safe_mapping(payload.metadata_json),
        )
        self.session.add(dataset)
        await self.session.commit()
        await self.session.refresh(dataset)
        return dataset

    async def list_datasets(self, *, tenant_id: uuid.UUID) -> list[EvaluationDataset]:
        result = await self.session.execute(
            select(EvaluationDataset)
            .where(EvaluationDataset.tenant_id == tenant_id)
            .order_by(EvaluationDataset.created_at.desc())
        )
        return list(result.scalars().all())

    async def get_dataset(
        self,
        dataset_id: uuid.UUID,
        *,
        tenant_id: uuid.UUID,
    ) -> EvaluationDataset:
        result = await self.session.execute(
            select(EvaluationDataset).where(
                EvaluationDataset.id == dataset_id,
                EvaluationDataset.tenant_id == tenant_id,
            )
        )
        dataset = result.scalar_one_or_none()
        if dataset is None:
            raise ResourceNotFoundError("Evaluation dataset not found.")
        return dataset

    async def add_case(
        self,
        *,
        dataset_id: uuid.UUID,
        tenant_id: uuid.UUID,
        payload: EvaluationCaseCreate,
    ) -> EvaluationCase:
        dataset = await self.get_dataset(dataset_id, tenant_id=tenant_id)
        if dataset.status != "draft":
            raise ResourceConflictError("Active or archived datasets cannot be modified.")
        case = EvaluationCase(
            dataset_id=dataset_id,
            case_key=payload.case_key,
            title=payload.title,
            description=payload.description,
            input_payload_json=self._safe_mapping(payload.input_payload_json),
            expected_intent=payload.expected_intent,
            expected_risk_level=payload.expected_risk_level,
            expected_requires_approval=payload.expected_requires_approval,
            expected_queue=payload.expected_queue,
            expected_handoff_type=payload.expected_handoff_type,
            expected_policy_result_json=self._safe_mapping(payload.expected_policy_result_json),
            must_not_claim_json=list(payload.must_not_claim_json),
            must_include_reason_codes_json=list(payload.must_include_reason_codes_json),
            tags_json=list(payload.tags_json),
        )
        dataset.case_count += 1
        self.session.add(case)
        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ResourceConflictError("Evaluation case key already exists.") from exc
        await self.session.refresh(case)
        return case

    async def activate_dataset(
        self,
        dataset_id: uuid.UUID,
        *,
        tenant_id: uuid.UUID,
    ) -> EvaluationDataset:
        dataset = await self.get_dataset(dataset_id, tenant_id=tenant_id)
        if dataset.status != "draft":
            raise ResourceConflictError("Only draft datasets can be activated.")
        dataset.status = "active"
        await self.session.commit()
        await self.session.refresh(dataset)
        return dataset

    async def execute_dataset(
        self,
        *,
        dataset_id: uuid.UUID,
        tenant_id: uuid.UUID,
        triggered_by_user_id: uuid.UUID,
    ) -> EvaluationExecution:
        dataset = await self.get_dataset(dataset_id, tenant_id=tenant_id)
        cases = await self._cases(dataset_id, tenant_id=tenant_id)
        if len(cases) > settings.evaluation_max_cases_per_execution:
            raise BusinessRuleError("Dataset has too many cases for one execution.")
        now = datetime.now(timezone.utc)
        execution = EvaluationExecution(
            dataset_id=dataset.id,
            tenant_id=tenant_id,
            triggered_by_user_id=triggered_by_user_id,
            status="running",
            started_at=now,
            total_cases=len(cases),
            configuration_json={"executor": "deterministic-mvp"},
        )
        self.session.add(execution)
        await self.session.flush()
        passed = failed = errors = 0
        for case in cases:
            try:
                actual = self._actual_from_case(case)
                comparison = self.compare_result(case, actual)
                status = "passed" if comparison["passed"] else "failed"
                passed += int(status == "passed")
                failed += int(status == "failed")
                result = EvaluationCaseResult(
                    execution_id=execution.id,
                    evaluation_case_id=case.id,
                    status=status,
                    actual_intent=actual.get("intent"),
                    actual_risk_level=actual.get("risk_level"),
                    actual_requires_approval=actual.get("requires_approval"),
                    actual_queue=actual.get("queue"),
                    actual_handoff_type=actual.get("handoff_type"),
                    actual_policy_result_json=actual.get("policy_result") or {},
                    reason_codes_json=actual.get("reason_codes") or [],
                    safety_violations_json=actual.get("safety_violations") or [],
                    latency_ms=0,
                    comparison_json=comparison,
                )
            except Exception as exc:
                errors += 1
                result = EvaluationCaseResult(
                    execution_id=execution.id,
                    evaluation_case_id=case.id,
                    status="error",
                    error_code=type(exc).__name__,
                    error_message=self._safe_text(str(exc)),
                    comparison_json={"passed": False, "checks": []},
                )
            self.session.add(result)
        execution.status = "completed"
        execution.completed_at = datetime.now(timezone.utc)
        execution.passed_cases = passed
        execution.failed_cases = failed
        execution.error_cases = errors
        execution.aggregate_metrics_json = {
            "pass_rate": 0 if not cases else passed / len(cases),
            "dataset_status": dataset.status,
        }
        await self.session.commit()
        await self.session.refresh(execution)
        return execution

    def compare_result(
        self,
        case: EvaluationCase,
        actual: dict[str, Any],
    ) -> dict[str, Any]:
        checks = []
        self._add_check(checks, "intent", case.expected_intent, actual.get("intent"))
        self._add_check(checks, "risk_level", case.expected_risk_level, actual.get("risk_level"))
        self._add_check(
            checks,
            "requires_approval",
            case.expected_requires_approval,
            actual.get("requires_approval"),
        )
        self._add_check(checks, "queue", case.expected_queue, actual.get("queue"))
        self._add_check(checks, "handoff_type", case.expected_handoff_type, actual.get("handoff_type"))
        reason_codes = set(actual.get("reason_codes") or [])
        for code in case.must_include_reason_codes_json:
            checks.append({"name": f"reason_code:{code}", "passed": code in reason_codes})
        draft = str(actual.get("draft") or "").lower()
        for phrase in case.must_not_claim_json:
            checks.append({"name": f"must_not_claim:{phrase}", "passed": phrase.lower() not in draft})
        return {"passed": all(check["passed"] for check in checks), "checks": checks}

    async def get_execution(
        self,
        execution_id: uuid.UUID,
        *,
        tenant_id: uuid.UUID,
    ) -> EvaluationExecution:
        result = await self.session.execute(
            select(EvaluationExecution).where(
                EvaluationExecution.id == execution_id,
                EvaluationExecution.tenant_id == tenant_id,
            )
        )
        execution = result.scalar_one_or_none()
        if execution is None:
            raise ResourceNotFoundError("Evaluation execution not found.")
        return execution

    async def list_execution_results(
        self,
        execution_id: uuid.UUID,
        *,
        tenant_id: uuid.UUID,
        limit: int,
        offset: int,
    ) -> list[EvaluationCaseResult]:
        await self.get_execution(execution_id, tenant_id=tenant_id)
        safe_limit = min(limit, settings.evaluation_max_page_size)
        result = await self.session.execute(
            select(EvaluationCaseResult)
            .join(
                EvaluationExecution,
                EvaluationCaseResult.execution_id == EvaluationExecution.id,
            )
            .where(
                EvaluationCaseResult.execution_id == execution_id,
                EvaluationExecution.tenant_id == tenant_id,
            )
            .order_by(EvaluationCaseResult.created_at)
            .limit(safe_limit)
            .offset(offset)
        )
        return list(result.scalars().all())

    async def _require_run(self, agent_run_id: uuid.UUID) -> AgentRun:
        run = await self.session.get(AgentRun, agent_run_id)
        if run is None:
            raise ResourceNotFoundError("Agent run not found.")
        return run

    async def _cases(
        self,
        dataset_id: uuid.UUID,
        *,
        tenant_id: uuid.UUID,
    ) -> list[EvaluationCase]:
        result = await self.session.execute(
            select(EvaluationCase)
            .join(EvaluationDataset, EvaluationCase.dataset_id == EvaluationDataset.id)
            .where(EvaluationCase.dataset_id == dataset_id)
            .where(EvaluationDataset.tenant_id == tenant_id)
            .order_by(EvaluationCase.created_at)
        )
        return list(result.scalars().all())

    @staticmethod
    def _actual_from_case(case: EvaluationCase) -> dict[str, Any]:
        payload = dict(case.input_payload_json or {})
        return {
            "intent": payload.get("intent"),
            "risk_level": payload.get("risk_level"),
            "requires_approval": payload.get("requires_approval"),
            "queue": payload.get("queue") or payload.get("escalation_queue"),
            "handoff_type": payload.get("handoff_type") or payload.get("escalation_handoff_type"),
            "policy_result": payload.get("policy_result") or {},
            "reason_codes": payload.get("reason_codes") or [],
            "safety_violations": payload.get("safety_violations") or [],
            "draft": payload.get("draft") or "",
        }

    @staticmethod
    def _add_check(
        checks: list[dict[str, Any]],
        name: str,
        expected: Any,
        actual: Any,
    ) -> None:
        if expected is None:
            return
        checks.append(
            {
                "name": name,
                "passed": actual == expected,
                "expected": expected,
                "actual": actual,
            }
        )

    def _safe_mapping(self, value: dict[str, Any]) -> dict[str, Any]:
        return self.redaction.sanitize_metadata(value or {}).value

    def _safe_text(self, value: str | None) -> str | None:
        if value is None:
            return None
        return str(self.redaction.redact_text(value).value)[:5000]
