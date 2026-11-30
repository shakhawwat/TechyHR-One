import json
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from time import perf_counter
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.nodes import DeterministicSupportNodes
from app.agents.state import AgentState
from app.agents.workflow import build_support_workflow
from app.models.ai_control import AIAutonomyLevel
from app.models.agent_run import (
    AgentRiskLevel,
    AgentRun,
    AgentRunStatus,
)
from app.models.agent_step import AgentStepStatus
from app.models.tenant import Tenant
from app.repositories.agent_run import AgentRunRepository
from app.repositories.agent_step import AgentStepRepository
from app.repositories.approval_request import (
    ApprovalRequestRepository,
)
from app.repositories.ticket import TicketRepository
from app.schemas.agent import AgentProcessRequest
from app.services.agent_run import AgentRunService
from app.services.ai_configuration import AIConfigurationService
from app.services.conversation_runtime import ConversationRuntimeService
from app.services.notification import NotificationService
from app.services.realtime import RealtimeEventPublisher
from app.services.support_runtime import SupportRuntimeDecisionService
from app.services.support_context import SupportContextService
from app.services.ticket_lifecycle import TicketLifecycleService


class AgentWorkflowService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.run_service = AgentRunService(session)
        self.run_repository = AgentRunRepository(session)
        self.step_repository = AgentStepRepository(session)
        self.approval_repository = ApprovalRequestRepository(
            session,
        )
        self.ticket_repository = TicketRepository(session)

    @staticmethod
    def json_safe(
        value: Any,
    ) -> Any:
        return json.loads(
            json.dumps(
                value,
                default=str,
            )
        )

    @staticmethod
    def resolve_order_reference(
        current_state: dict[str, Any],
    ) -> str | None:
        order_context = current_state.get("order_context") or []

        if not order_context:
            return current_state.get("order_lookup_reference_value")

        verified_order = order_context[0]
        reference_type = current_state.get(
            "order_lookup_reference_type"
        )

        if reference_type == "tracking_number":
            return (
                verified_order.get("tracking_number")
                or current_state.get(
                    "order_lookup_reference_value"
                )
            )

        return (
            verified_order.get("order_number")
            or current_state.get("order_lookup_reference_value")
        )

    @staticmethod
    def resolve_action_type(
        current_state: dict[str, Any],
    ) -> str:
        intent = current_state.get("intent")
        if intent == "cancellation_request":
            return "cancellation_recommendation"
        if intent == "return_replacement_request":
            return "return_replacement_recommendation"
        if intent == "refund_request":
            return "refund_recommendation"
        if intent == "payment_issue":
            return "payment_issue_recommendation"
        return "draft_review"

    @staticmethod
    def safe_activity_label(
        step_name: str,
    ) -> str:
        labels = {
            "classify_intent": "Understanding the request",
            "retrieve_context": "Checking customer context",
            "verify_order": "Checking order details",
            "evaluate_policy": "Reviewing support policy",
            "risk_assessment": "Checking whether approval is needed",
            "route_escalation": "Checking handoff options",
            "draft_response": "Drafting a response",
        }
        return labels.get(
            step_name,
            "SupGent AI is working",
        )

    async def runtime_decision_for_state(
        self,
        *,
        tenant_id: uuid.UUID | None,
        action_type: str,
        confidence: Decimal,
        current_state: dict[str, Any],
    ):
        if tenant_id is None:
            return None

        tenant = await self.session.get(
            Tenant,
            tenant_id,
        )
        if tenant is None:
            return None

        configuration = await AIConfigurationService(
            self.session
        ).get_effective_ai_configuration(
            tenant=tenant,
        )
        if (
            not configuration.ready
            and configuration.id is None
            and tenant.ai_enabled
        ):
            return None

        handoff_trigger = None
        if current_state.get("requires_human_handoff"):
            handoff_trigger = "customer_requests_human"

        return await SupportRuntimeDecisionService(
            self.session
        ).decide(
            tenant=tenant,
            action_type=action_type,
            handoff_trigger=handoff_trigger,
            confidence=float(confidence),
        )

    async def process_ticket(
        self,
        *,
        ticket_id: uuid.UUID,
        payload: AgentProcessRequest,
        initiated_by_id: uuid.UUID,
        tenant_id: uuid.UUID | None = None,
    ) -> AgentRun:
        agent_run = await self.run_service.create_run(
            ticket_id=ticket_id,
            payload=payload,
            tenant_id=tenant_id,
        )
        agent_run_id = agent_run.id

        started_at = datetime.now(timezone.utc)

        await self.run_repository.update(
            agent_run,
            status=AgentRunStatus.RUNNING,
            started_at=started_at,
            error_message=None,
        )
        if tenant_id is not None:
            await ConversationRuntimeService(
                self.session,
            ).assign_to_ai(
                conversation_id=payload.conversation_id,
                tenant_id=tenant_id,
                agent_run_id=agent_run_id,
                commit=False,
            )

        await self.session.commit()

        state: AgentState = {
            "agent_run_id": str(agent_run_id),
            "ticket_id": str(ticket_id),
            "conversation_id": str(payload.conversation_id),
            "triggering_message_id": str(
                payload.triggering_message_id
            ),
            "workflow_name": payload.workflow_name,
            "workflow_version": payload.workflow_version,
            "errors": [],
        }
        try:
            support_context = await SupportContextService(
                self.session
            ).build_ticket_context(ticket_id)
            state["support_context"] = support_context
        except Exception as exc:
            state["support_context"] = {
                "warnings": [
                    "Support context could not be built for this run.",
                ],
                "error": type(exc).__name__,
            }

        nodes = DeterministicSupportNodes(self.session)
        workflow = build_support_workflow(nodes)

        current_state: dict[str, Any] = dict(state)
        sequence_number = 2
        active_step_name = "workflow"

        try:
            stream = workflow.astream(
                state,
                stream_mode="updates",
            )

            iterator = stream.__aiter__()

            while True:
                step_started_at = datetime.now(timezone.utc)
                started_counter = perf_counter()
                input_snapshot = self.json_safe(current_state)

                try:
                    event = await anext(iterator)
                except StopAsyncIteration:
                    break

                completed_at = datetime.now(timezone.utc)
                latency_ms = int(
                    (perf_counter() - started_counter) * 1000
                )

                if not isinstance(event, dict) or not event:
                    continue

                active_step_name, output_update = next(
                    iter(event.items())
                )

                if output_update is None:
                    output_update = {}

                safe_output = self.json_safe(output_update)

                current_state.update(safe_output)

                step_model_name = "deterministic-rules"
                step_prompt_version = "rules-v1"

                if active_step_name == "draft_response":
                    step_model_name = str(
                        safe_output.get(
                            "draft_model_name",
                            "deterministic-rules",
                        )
                    )
                    step_prompt_version = str(
                        safe_output.get(
                            "draft_prompt_version",
                            "rules-v1",
                        )
                    )

                step = await self.step_repository.create(
                    agent_run_id=agent_run_id,
                    step_name=active_step_name,
                    sequence_number=sequence_number,
                    status=AgentStepStatus.COMPLETED,
                    input_json=input_snapshot,
                    output_json=safe_output,
                    started_at=step_started_at,
                    completed_at=completed_at,
                    latency_ms=latency_ms,
                    model_name=step_model_name,
                    prompt_version=step_prompt_version,
                )
                await RealtimeEventPublisher().publish_ai_activity(
                    ticket_id=ticket_id,
                    conversation_id=payload.conversation_id,
                    event_type="ai.step_completed",
                    label=self.safe_activity_label(active_step_name),
                    agent_run_id=agent_run_id,
                    agent_step_id=step.id,
                    visibility="customer",
                )

                sequence_number += 1

            risk_level = AgentRiskLevel(
                current_state.get(
                    "risk_level",
                    AgentRiskLevel.LOW.value,
                )
            )

            confidence = Decimal(
                str(
                    current_state.get(
                        "confidence",
                        0.0,
                    )
                )
            ).quantize(Decimal("0.0001"))

            requires_approval = bool(
                current_state.get(
                    "requires_approval",
                    False,
                )
            )

            completed_at = datetime.now(timezone.utc)
            order_context = current_state.get("order_context") or []
            verified_order = (
                order_context[0] if order_context else None
            )
            order_reference = self.resolve_order_reference(
                current_state
            )
            action_type = self.resolve_action_type(
                current_state,
            )

            runtime_decision = await self.runtime_decision_for_state(
                tenant_id=tenant_id,
                action_type=action_type,
                confidence=confidence,
                current_state=current_state,
            )
            if runtime_decision is not None:
                current_state["runtime_decision"] = (
                    runtime_decision.model_dump(
                        mode="json",
                    )
                )
                if not runtime_decision.ai_allowed:
                    requires_approval = False
                    current_state["requires_approval"] = False
                    current_state["runtime_blocked"] = True
                    if runtime_decision.handoff_required:
                        current_state["requires_human_handoff"] = True
                        current_state["escalation_queue"] = (
                            str(runtime_decision.target_queue_id)
                            if runtime_decision.target_queue_id
                            else None
                        )
                        if tenant_id is not None:
                            await ConversationRuntimeService(
                                self.session,
                            ).request_handoff(
                                conversation_id=payload.conversation_id,
                                tenant_id=tenant_id,
                                reason=(
                                    runtime_decision.handoff_reason
                                    or "handoff_required"
                                ),
                                target_queue_id=(
                                    runtime_decision.target_queue_id
                                ),
                                agent_run_id=agent_run_id,
                                commit=False,
                            )
                    current_state.setdefault(
                        "draft_response",
                        (
                            "A human teammate should review this "
                            "conversation before any customer-facing "
                            "or business action is taken."
                        ),
                    )
                else:
                    current_state["runtime_requires_approval"] = (
                        runtime_decision.requires_approval
                    )
                    if (
                        runtime_decision.autonomy_level
                        in (
                            AIAutonomyLevel.SUGGEST_ONLY,
                            AIAutonomyLevel.SUGGEST_ONLY.value,
                        )
                    ):
                        current_state["automatic_execution_allowed"] = False

            created_approval = None

            if requires_approval:
                final_status = (
                    AgentRunStatus.WAITING_FOR_APPROVAL
                )
                if tenant_id is not None:
                    await ConversationRuntimeService(
                        self.session,
                    ).mark_waiting_approval(
                        conversation_id=payload.conversation_id,
                        tenant_id=tenant_id,
                        agent_run_id=agent_run_id,
                        commit=False,
                    )

                approval_reason = current_state.get(
                    "approval_reason",
                ) or (
                    "The deterministic risk policy requires "
                    "supervisory approval."
                )

                created_approval = await self.approval_repository.create(
                    agent_run_id=agent_run_id,
                    requested_by_id=initiated_by_id,
                    reason=approval_reason,
                    draft_content=current_state.get(
                        "draft_response",
                        "",
                    ),
                    approval_metadata={
                        "risk_level": risk_level.value,
                        "intent": current_state.get("intent"),
                        "workflow_version": (
                            payload.workflow_version
                        ),
                        "risk_reasons": current_state.get(
                            "risk_reasons",
                            [],
                        ),
                        "escalation_routing": (
                            current_state.get(
                                "escalation_routing"
                            )
                        ),
                        "escalation_handoff_type": (
                            current_state.get(
                                "escalation_handoff_type"
                            )
                        ),
                        "escalation_queue": (
                            current_state.get(
                                "escalation_queue"
                            )
                        ),
                        "escalation_priority": (
                            current_state.get(
                                "escalation_priority"
                            )
                        ),
                        "escalation_reason_codes": (
                            current_state.get(
                                "escalation_reason_codes"
                            )
                            or []
                        ),
                        "escalation_explanation": (
                            current_state.get(
                                "escalation_explanation"
                            )
                        ),
                        "requires_human_handoff": (
                            current_state.get(
                                "requires_human_handoff"
                            )
                        ),
                        "requires_supervisor": (
                            current_state.get(
                                "requires_supervisor"
                            )
                        ),
                        "sla_minutes": (
                            current_state.get("sla_minutes")
                        ),
                        "sla_due_at": (
                            current_state.get("sla_due_at")
                        ),
                        "sla_breached": (
                            current_state.get("sla_breached")
                        ),
                        "action_type": action_type,
                        "runtime_decision": (
                            current_state.get("runtime_decision")
                        ),
                        "return_replacement_eligibility": (
                            current_state.get(
                                "return_replacement_eligibility"
                            )
                            if current_state.get("intent")
                            == "return_replacement_request"
                            else None
                        ),
                        "refund_eligibility": (
                            current_state.get(
                                "refund_eligibility"
                            )
                            if current_state.get("intent")
                            == "refund_request"
                            else None
                        ),
                        "payment_issue_analysis": (
                            current_state.get(
                                "payment_issue_analysis"
                            )
                            if current_state.get("intent")
                            == "payment_issue"
                            else None
                        ),
                        "payment_issue_decision": (
                            current_state.get(
                                "payment_issue_decision"
                            )
                            if current_state.get("intent")
                            == "payment_issue"
                            else None
                        ),
                        "payment_issue_type": (
                            current_state.get(
                                "payment_issue_type"
                            )
                            if current_state.get("intent")
                            == "payment_issue"
                            else None
                        ),
                        "payment_issue_reason_codes": (
                            current_state.get(
                                "payment_issue_reason_codes"
                            )
                            if current_state.get("intent")
                            == "payment_issue"
                            else []
                        ),
                        "payment_recommended_action": (
                            current_state.get(
                                "payment_recommended_action"
                            )
                            if current_state.get("intent")
                            == "payment_issue"
                            else None
                        ),
                        "payment_provider_review_required": (
                            current_state.get(
                                "payment_provider_review_required"
                            )
                            if current_state.get("intent")
                            == "payment_issue"
                            else None
                        ),
                        "payment_expected_amount": (
                            current_state.get(
                                "payment_expected_amount"
                            )
                            if current_state.get("intent")
                            == "payment_issue"
                            else None
                        ),
                        "payment_reported_amount": (
                            current_state.get(
                                "payment_reported_amount"
                            )
                            if current_state.get("intent")
                            == "payment_issue"
                            else None
                        ),
                        "payment_currency": (
                            current_state.get(
                                "payment_currency"
                            )
                            if current_state.get("intent")
                            == "payment_issue"
                            else None
                        ),
                        "cancellation_eligibility": (
                            current_state.get(
                                "cancellation_eligibility"
                            )
                            if current_state.get("intent")
                            == "cancellation_request"
                            else None
                        ),
                        "order_reference": (
                            order_reference
                        ),
                        "requested_reference": (
                            current_state.get(
                                "order_lookup_reference_value"
                            )
                        ),
                        "order_reference_type": (
                            current_state.get(
                                "order_lookup_reference_type"
                            )
                        ),
                        "order_ownership_verified": (
                            current_state.get(
                                "order_lookup_ownership_verified",
                                False,
                            )
                        ),
                        "evidence_snapshot": (
                            {
                                "order_status": (
                                    verified_order.get("status")
                                ),
                                "payment_status": (
                                    verified_order.get(
                                        "payment_status"
                                    )
                                ),
                                "fulfillment_status": (
                                    verified_order.get(
                                        "fulfillment_status"
                                    )
                                ),
                                "shipped_at": (
                                    verified_order.get("shipped_at")
                                ),
                                "delivered_at": (
                                    verified_order.get(
                                        "delivered_at"
                                    )
                                ),
                                "has_carrier_scan": (
                                    verified_order.get(
                                        "has_carrier_scan",
                                        False,
                                    )
                                ),
                                "item_count": (
                                    verified_order.get("item_count")
                                ),
                                "items": (
                                    verified_order.get("items")
                                ),
                                "payment_expected_amount": (
                                    current_state.get(
                                        "payment_expected_amount"
                                    )
                                ),
                                "payment_reported_amount": (
                                    current_state.get(
                                        "payment_reported_amount"
                                    )
                                ),
                                "payment_currency": (
                                    current_state.get(
                                        "payment_currency"
                                    )
                                ),
                                "payment_provider_review_required": (
                                    current_state.get(
                                        "payment_provider_review_required",
                                        False,
                                    )
                                ),
                                "escalation_routing": (
                                    current_state.get(
                                        "escalation_routing"
                                    )
                                ),
                                "days_since_delivery": (
                                    current_state.get(
                                        "return_replacement_days_since_delivery"
                                    )
                                ),
                                "return_window_days": (
                                    current_state.get(
                                        "return_replacement_return_window_days"
                                    )
                                ),
                                "issue_type": (
                                    current_state.get(
                                        "return_replacement_issue_type"
                                    )
                                ),
                                "affected_items": (
                                    current_state.get(
                                        "return_replacement_affected_items"
                                    )
                                ),
                                "refund_may_be_required": (
                                    current_state.get(
                                        "return_replacement_refund_may_be_required"
                                    )
                                ),
                                "replacement_inventory_verified": (
                                    current_state.get(
                                        "return_replacement_replacement_inventory_verified"
                                    )
                                ),
                            }
                            if verified_order is not None
                            else None
                        ),
                        "policy_sources": [
                            {
                                "document_title": source.get(
                                    "document_title"
                                ),
                                "document_version": source.get(
                                    "document_version"
                                ),
                                "document_type": source.get(
                                    "document_type"
                                ),
                            }
                            for source in current_state.get(
                                "knowledge_context",
                                [],
                            )
                        ],
                    },
                )

            else:
                final_status = AgentRunStatus.COMPLETED
                await RealtimeEventPublisher().publish_ai_activity(
                    ticket_id=ticket_id,
                    conversation_id=payload.conversation_id,
                    event_type=(
                        "ai.blocked"
                        if current_state.get("runtime_blocked")
                        else "ai.completed"
                    ),
                    label=(
                        "SupGent AI needs a human teammate"
                        if current_state.get("runtime_blocked")
                        else "SupGent AI finished working"
                    ),
                    agent_run_id=agent_run_id,
                    visibility="customer",
                )

            await self.run_repository.update(
                agent_run,
                status=final_status,
                intent=current_state.get("intent"),
                risk_level=risk_level,
                confidence=confidence,
                draft_response=current_state.get(
                    "draft_response",
                ),
                requires_approval=requires_approval,
                state_json=self.json_safe(current_state),
                completed_at=completed_at,
                error_message=None,
            )

            if created_approval is not None:
                await TicketLifecycleService(
                    self.session
                ).handle_approval_created(
                    ticket_id=ticket_id,
                    actor_user_id=initiated_by_id,
                    commit=False,
                )
                await NotificationService(
                    self.session
                ).create_approval_notification(
                    approval=created_approval,
                    commit=False,
                )

            await self.session.commit()

        except Exception as exc:
            await self.session.rollback()

            failed_at = datetime.now(timezone.utc)

            failed_run = await self.run_repository.get_by_id(
                agent_run_id,
            )

            if failed_run is not None:
                await self.run_repository.update(
                    failed_run,
                    status=AgentRunStatus.FAILED,
                    state_json=self.json_safe(current_state),
                    failed_at=failed_at,
                    error_message=str(exc),
                )

                await self.step_repository.create(
                    agent_run_id=failed_run.id,
                    step_name=active_step_name,
                    sequence_number=sequence_number,
                    status=AgentStepStatus.FAILED,
                    input_json=self.json_safe(current_state),
                    output_json={},
                    started_at=failed_at,
                    completed_at=failed_at,
                    latency_ms=0,
                    model_name="deterministic-rules",
                    prompt_version="rules-v1",
                    error_message=str(exc),
                )

                await self.session.commit()

            raise

        completed_run = await self.run_repository.get_by_id(
            agent_run_id,
        )

        if completed_run is None:
            raise RuntimeError(
                "Agent run disappeared after workflow execution.",
            )

        return completed_run
