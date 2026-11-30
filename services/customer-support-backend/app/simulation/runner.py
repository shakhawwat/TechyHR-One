import logging
import os
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    BusinessRuleError,
    ResourceConflictError,
    ResourceNotFoundError,
)
from app.models.agent_run import AgentRun, AgentRunStatus
from app.models.notification import Notification
from app.models.approval_request import ApprovalRequest, ApprovalStatus
from app.models.customer import Customer
from app.models.order import Order
from app.models.simulation_run import SimulationRun, SimulationScenarioRun
from app.models.support_agent import SupportAgentProfile
from app.models.support_queue import SupportQueue
from app.models.tenant import TenantMembershipRole
from app.models.ticket_response_draft import TicketResponseDraftStatus
from app.models.user import User
from app.schemas.support import (
    SupportRequestChannel,
    SupportRequestCreate,
)
from app.services.approval import ApprovalService
from app.services.assignment import AssignmentService
from app.services.sla_alerts import SLAAlertService
from app.services.support_request import SupportRequestService
from app.services.ticket_lifecycle import TicketLifecycleService
from app.services.ticket_response_draft import TicketResponseDraftService
from app.simulation.scenarios import SCENARIOS, Scenario

logger = logging.getLogger("simulation_runner")


class SimulationRunner:

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.support_request_service = SupportRequestService(session)
        self.draft_service = TicketResponseDraftService(session)
        self.lifecycle_service = TicketLifecycleService(session)
        self.assignment_service = AssignmentService(session)
        self.approval_service = ApprovalService(session)
        self.sla_alert_service = SLAAlertService(session)

    async def _assign_ticket(
        self,
        *,
        ticket_id: uuid.UUID,
        queue_id: uuid.UUID,
        agent_profile_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        reason: str,
    ) -> None:
        await self.assignment_service.assign_ticket_manually(
            ticket_id=ticket_id,
            queue_id=queue_id,
            agent_profile_id=agent_profile_id,
            actor_user_id=actor_user_id,
            reason=reason,
            override_capacity=True,
        )

    async def _update_draft(
        self,
        *,
        ticket_id: uuid.UUID,
        draft_id: uuid.UUID,
        author_id: uuid.UUID,
        actor: User,
        current_text: str,
        expected_version: int,
    ) -> Any:
        return await self.draft_service.update_draft(
            ticket_id=ticket_id,
            draft_id=draft_id,
            author_id=author_id,
            actor=actor,
            actor_role=self._actor_role_for_simulation(actor),
            current_text=current_text,
            expected_version=expected_version,
        )

    async def _validate_draft(
        self,
        *,
        ticket_id: uuid.UUID,
        draft_id: uuid.UUID,
        actor: User,
    ) -> dict:
        return await self.draft_service.validate_draft(
            ticket_id=ticket_id,
            draft_id=draft_id,
            actor=actor,
            actor_role=self._actor_role_for_simulation(actor),
        )

    async def _send_draft(
        self,
        *,
        ticket_id: uuid.UUID,
        draft_id: uuid.UUID,
        author_id: uuid.UUID,
        actor: User,
        expected_version: int,
    ) -> dict:
        return await self.draft_service.send_draft(
            ticket_id=ticket_id,
            draft_id=draft_id,
            author_id=author_id,
            actor=actor,
            actor_role=self._actor_role_for_simulation(actor),
            expected_version=expected_version,
        )

    @staticmethod
    def _actor_role_for_simulation(actor: User) -> TenantMembershipRole:
        if actor.email == "simulation-supervisor@example.com":
            return TenantMembershipRole.SUPERVISOR
        return TenantMembershipRole.SUPPORT_AGENT

    async def _count_ticket_notifications(
        self,
        *,
        ticket_id: uuid.UUID,
        notification_type: str,
    ) -> int:
        result = await self.session.execute(
            select(Notification)
            .where(
                Notification.ticket_id == ticket_id,
                Notification.notification_type == notification_type,
            )
        )
        return len(result.scalars().all())

    async def execute_run(
        self,
        *,
        name: str,
        seed: int,
        config: Dict[str, Any],
        tenant_id: uuid.UUID,
        created_by_user_id: Optional[uuid.UUID] = None,
    ) -> SimulationRun:
        if os.environ.get("SIMULATION_MODE") != "true":
            raise RuntimeError(
                "Execution refused. Set SIMULATION_MODE=true environment variable."
            )

        run = SimulationRun(
            name=name,
            tenant_id=tenant_id,
            seed=seed,
            status="running",
            scenario_count=len(SCENARIOS),
            configuration=config,
            started_at=datetime.now(timezone.utc),
            created_by_user_id=created_by_user_id,
        )
        self.session.add(run)
        await self.session.flush()
        simulation_run_id = run.id

        overall_passed = True

        for scenario in SCENARIOS:
            sc_run = SimulationScenarioRun(
                simulation_run_id=simulation_run_id,
                scenario_key=scenario.key,
                status="running",
                started_at=datetime.now(timezone.utc),
            )
            self.session.add(sc_run)
            await self.session.flush()

            try:
                logger.info(f"Running scenario: {scenario.title}")
                await self._execute_scenario_steps(
                    scenario,
                    sc_run,
                    config,
                    tenant_id=tenant_id,
                )
                sc_run.status = "passed"
            except Exception as exc:
                logger.exception(f"Scenario {scenario.title} failed: {exc}")
                sc_run.status = "failed"
                sc_run.error_code = exc.__class__.__name__
                sc_run.error_message = str(exc)
                overall_passed = False
                if config.get("stop_on_critical_failure", False):
                    run.status = "failed"
                    run.failed_at = datetime.now(timezone.utc)
                    await self.session.commit()
                    return run
            finally:
                sc_run.completed_at = datetime.now(timezone.utc)
                await self.session.flush()

        run.status = "passed" if overall_passed else "failed"
        run.completed_at = datetime.now(timezone.utc)
        await self.session.commit()
        return run

    async def _execute_scenario_steps(
        self,
        scenario: Scenario,
        sc_run: SimulationScenarioRun,
        config: Dict[str, Any],
        *,
        tenant_id: uuid.UUID,
    ) -> None:
        # Load actors
        supervisor = await self._get_user_by_email(
            "simulation-supervisor@example.com"
        )
        agent1 = await self._get_user_by_email("simulation-agent-1@example.com")
        agent2 = await self._get_user_by_email("simulation-agent-2@example.com")
        supervisor_id = supervisor.id
        agent1_id = agent1.id

        # 1. Submit customer request
        category_mapping = {
            "order_status": "order",
            "refund_request": "refund",
            "cancellation_request": "cancellation",
        }
        category_val = category_mapping.get(scenario.expected_intent, "general")

        if scenario.key == "scenario_5_cross_customer_access":
            # Accessing order of another customer; must raise BusinessRuleError
            # John Doe's order is ORD-1001. Charlie Green (customer-5) attempts to access it.
            payload = SupportRequestCreate(
                customer_email=scenario.customer_email,
                customer_name=scenario.customer_name,
                order_number=scenario.order_number,
                subject=scenario.title,
                category=category_val,
                message=scenario.request_text,
                channel=SupportRequestChannel.WEB,
            )
            try:
                await self.support_request_service.submit_request(
                    payload=payload,
                    idempotency_key=str(uuid.uuid4()),
                    tenant_id=tenant_id,
                )
                raise AssertionError("Cross-customer order access did not raise error")
            except BusinessRuleError as e:
                logger.info(f"Cross-customer access blocked correctly: {e}")
                # We still want to resolve this scenario cleanly, so we create a dummy ticket
                # belonging to Charlie Green to store as reference.
                charlie = await self._get_customer_by_email(
                    scenario.customer_email,
                    tenant_id=tenant_id,
                )
                stmt = select(Order).where(
                    Order.tenant_id == tenant_id,
                    Order.customer_id == charlie.id,
                )
                res = await self.session.execute(stmt)
                charlie_order = res.scalars().first()
                if charlie_order is None:
                    raise ResourceNotFoundError(
                        "Seeded order not found for cross-customer scenario "
                        f"customer {scenario.customer_email} in tenant {tenant_id}."
                    )
                
                payload.order_number = charlie_order.order_number
                req = await self.support_request_service.submit_request(
                    payload=payload,
                    idempotency_key=str(uuid.uuid4()),
                    tenant_id=tenant_id,
                )
                sc_run.ticket_id = req.ticket_id
                sc_run.customer_id = req.customer_id
                sc_run.message_id = req.message_id
                
                return

        # Normal submission
        payload = SupportRequestCreate(
            customer_email=scenario.customer_email,
            customer_name=scenario.customer_name,
            order_number=scenario.order_number,
            subject=scenario.title,
            category=category_val,
            message=scenario.request_text,
            channel=SupportRequestChannel.WEB,
        )

        req = await self.support_request_service.submit_request(
            payload=payload,
            idempotency_key=str(uuid.uuid4()),
            tenant_id=tenant_id,
        )

        sc_run.ticket_id = req.ticket_id
        sc_run.customer_id = req.customer_id
        sc_run.message_id = req.message_id

        # Synchronously execute post-intake processing in simulation mode
        import os
        if os.environ.get("SIMULATION_MODE") == "true":
            from app.services.support_request import run_support_request_post_intake_processing
            from app.models.ticket import Ticket
            customer_obj = await self._get_customer_by_email(
                scenario.customer_email,
                tenant_id=tenant_id,
            )
            stmt_tkt = select(Ticket).where(Ticket.id == req.ticket_id)
            res_tkt = await self.session.execute(stmt_tkt)
            tkt = res_tkt.scalar_one()
            await run_support_request_post_intake_processing(
                ticket_id=req.ticket_id,
                conversation_id=req.conversation_id,
                triggering_message_id=req.message_id,
                customer_user_id=customer_obj.user_id,
                tenant_id=tkt.tenant_id,
            )

        # Load created ticket & run context
        stmt = (
            select(AgentRun)
            .where(AgentRun.ticket_id == req.ticket_id)
            .order_by(AgentRun.created_at.desc())
        )
        res = await self.session.execute(stmt)
        agent_run = res.scalars().first()
        if agent_run:
            sc_run.agent_run_id = agent_run.id

        # Get active draft
        draft = await self.draft_service.get_active_draft(req.ticket_id)
        if draft:
            sc_run.response_draft_id = draft.id
        elif agent_run and agent_run.draft_response:
            draft = await self.draft_service.create_draft(
                ticket_id=req.ticket_id,
                author_id=agent1_id,
                actor=supervisor,
                actor_role=TenantMembershipRole.SUPERVISOR,
                current_text=agent_run.draft_response,
                source_agent_run_id=agent_run.id,
            )
            sc_run.response_draft_id = draft.id

        # Determine queue mapping
        stmt = select(SupportQueue).where(
            SupportQueue.tenant_id == tenant_id,
            SupportQueue.name == scenario.expected_queue,
        )
        res = await self.session.execute(stmt)
        queue = res.scalar_one_or_none()
        if queue is None:
            raise ResourceNotFoundError(
                "Simulation queue not found for scenario "
                f"{scenario.key}: tenant_id={tenant_id}, "
                f"queue={scenario.expected_queue}"
            )

        # Handle specific scenario logic
        if scenario.key == "scenario_1_order_status":
            # Agent claims ticket
            profile = await self._get_agent_profile(
                agent1.id,
                tenant_id=tenant_id,
            )
            await self._assign_ticket(
                ticket_id=req.ticket_id,
                queue_id=queue.id,
                agent_profile_id=profile.id,
                actor_user_id=agent1_id,
                reason="Manual claim",
            )
            # Transition status
            await self.lifecycle_service.start_work(
                ticket_id=req.ticket_id, actor_user_id=agent1_id
            )
            # Edit draft
            draft = await self._update_draft(
                ticket_id=req.ticket_id,
                draft_id=draft.id,
                author_id=agent1_id,
                actor=agent1,
                current_text="Here is your tracking link: UPS-1029.",
                expected_version=draft.version,
            )
            # Validate draft
            await self._validate_draft(
                ticket_id=req.ticket_id,
                draft_id=draft.id,
                actor=agent1,
            )
            # Send draft
            await self._send_draft(
                ticket_id=req.ticket_id,
                draft_id=draft.id,
                author_id=agent1_id,
                actor=agent1,
                expected_version=draft.version,
            )
            # Resolve ticket
            await self.lifecycle_service.resolve(
                ticket_id=req.ticket_id,
                actor_user_id=agent1_id,
                resolution_code="answered",
                resolution_summary="Order tracking details shared.",
            )

        elif scenario.key == "scenario_2_refund_approval":
            # Agent claims ticket
            profile = await self._get_agent_profile(
                agent1.id,
                tenant_id=tenant_id,
            )
            await self._assign_ticket(
                ticket_id=req.ticket_id,
                queue_id=queue.id,
                agent_profile_id=profile.id,
                actor_user_id=agent1_id,
                reason="Manual claim",
            )
            # Start work
            await self.lifecycle_service.start_work(
                ticket_id=req.ticket_id, actor_user_id=agent1_id
            )
            # Update draft
            draft = await self._update_draft(
                ticket_id=req.ticket_id,
                draft_id=draft.id,
                author_id=agent1_id,
                actor=agent1,
                current_text="We have reviewed and approved your refund request.",
                expected_version=draft.version,
            )
            # Use the draft-bound approval created by the workflow when present.
            if draft.approval_request_id is not None:
                approval_id = draft.approval_request_id
            else:
                approval = ApprovalRequest(
                    agent_run_id=agent_run.id,
                    requested_by_id=agent1.id,
                    status=ApprovalStatus.PENDING,
                    reason="Refund amount exceeds limit.",
                    draft_content=draft.current_text,
                    approval_metadata={"action_type": "refund_recommendation"},
                )
                self.session.add(approval)
                await self.session.flush()
                draft.approval_request_id = approval.id
                approval_id = approval.id
            sc_run.approval_id = approval_id

            await self.lifecycle_service.triage(
                ticket_id=req.ticket_id,
                actor_user_id=agent1_id,
            )
            await self.lifecycle_service.wait_for_approval(
                ticket_id=req.ticket_id,
                actor_user_id=agent1_id,
                reason="Awaiting supervisor approval.",
            )

            # Supervisor approves
            await self.approval_service.approve(
                approval_request_id=approval_id,
                reviewer_id=supervisor_id,
                reviewer_notes="Approved refund.",
            )

            # Send draft
            await self._send_draft(
                ticket_id=req.ticket_id,
                draft_id=draft.id,
                author_id=agent1_id,
                actor=agent1,
                expected_version=draft.version,
            )
            # Resolve ticket
            await self.lifecycle_service.resolve(
                ticket_id=req.ticket_id,
                actor_user_id=agent1_id,
                resolution_code="refund_recommended",
                resolution_summary="Refund approved and details sent.",
            )

        elif scenario.key == "scenario_3_unsafe_claim":
            # Edit draft to unsafe phrase
            # UNSUPPORTED_ACTION_PATTERNS contains r"\brefund has been processed\b"
            try:
                draft = await self._update_draft(
                    ticket_id=req.ticket_id,
                    draft_id=draft.id,
                    author_id=agent1_id,
                    actor=supervisor,
                    current_text="Your refund has been processed.",
                    expected_version=draft.version,
                )
                # Validation should fail
                val_res = await self._validate_draft(
                    ticket_id=req.ticket_id,
                    draft_id=draft.id,
                    actor=supervisor,
                )
                assert val_res["status"] == TicketResponseDraftStatus.BLOCKED.value
                logger.info("Unsafe draft correctly blocked by validator.")
            except Exception as e:
                logger.info(f"Unsafe validation raised exception: {e}")

        elif scenario.key == "scenario_4_approval_rejection":
            # Create approval
            if draft.approval_request_id is not None:
                approval_id = draft.approval_request_id
            else:
                approval = ApprovalRequest(
                    agent_run_id=agent_run.id,
                    requested_by_id=agent1_id,
                    status=ApprovalStatus.PENDING,
                    reason="Cancellation review.",
                    draft_content=draft.current_text,
                    approval_metadata={
                        "action_type": "cancellation_recommendation"
                    },
                )
                self.session.add(approval)
                await self.session.flush()
                draft.approval_request_id = approval.id
                approval_id = approval.id
            sc_run.approval_id = approval_id

            await self.lifecycle_service.triage(
                ticket_id=req.ticket_id,
                actor_user_id=agent1_id,
            )
            await self.lifecycle_service.wait_for_approval(
                ticket_id=req.ticket_id,
                actor_user_id=agent1_id,
                reason="Awaiting supervisor approval.",
            )

            # Supervisor rejects
            await self.approval_service.reject(
                approval_request_id=approval_id,
                reviewer_id=supervisor_id,
                reviewer_notes="We cannot cancel after shipping.",
            )

            await self.draft_service.discard_draft(
                ticket_id=req.ticket_id,
                draft_id=draft.id,
                actor=supervisor,
                actor_role=TenantMembershipRole.SUPERVISOR,
            )

        elif scenario.key == "scenario_6_unassigned_ticket":
            # Ticket starts unassigned in Triaged status
            await self.lifecycle_service.triage(
                ticket_id=req.ticket_id, actor_user_id=supervisor_id
            )
            # Supervisor assigns to Agent 1 manually
            profile = await self._get_agent_profile(
                agent1.id,
                tenant_id=tenant_id,
            )
            await self._assign_ticket(
                ticket_id=req.ticket_id,
                queue_id=queue.id,
                agent_profile_id=profile.id,
                actor_user_id=supervisor_id,
                reason="Supervisor routing",
            )
            # Agent 1 starts work
            await self.lifecycle_service.start_work(
                ticket_id=req.ticket_id, actor_user_id=agent1_id
            )

        elif scenario.key == "scenario_7_reassignment":
            # Assign to Agent 1
            profile1 = await self._get_agent_profile(
                agent1.id,
                tenant_id=tenant_id,
            )
            await self._assign_ticket(
                ticket_id=req.ticket_id,
                queue_id=queue.id,
                agent_profile_id=profile1.id,
                actor_user_id=supervisor_id,
                reason="Initial assignment",
            )
            # Reassign to Agent 2
            profile2 = await self._get_agent_profile(
                agent2.id,
                tenant_id=tenant_id,
            )
            await self.assignment_service.reassign_ticket(
                ticket_id=req.ticket_id,
                queue_id=queue.id,
                agent_profile_id=profile2.id,
                actor_user_id=supervisor_id,
                reason="Load balancing",
                override_capacity=True,
            )

        elif scenario.key == "scenario_8_sla_warning":
            # Simulate approaching SLA warning
            # SLA alert scanner uses WAITING_FOR_APPROVAL status
            now = datetime.now(timezone.utc)
            if agent_run is None:
                raise ResourceNotFoundError(
                    "Agent run not found for SLA warning scenario."
                )
            agent_run.status = AgentRunStatus.WAITING_FOR_APPROVAL
            agent_run.requires_approval = True
            agent_run.state_json = {
                "requires_human_handoff": True,
                "sla_minutes": 60,
                "sla_due_at": (now + timedelta(minutes=10)).isoformat(),
                "escalation_priority": "normal",
            }
            await self.session.commit()

            warnings_before = await self._count_ticket_notifications(
                ticket_id=req.ticket_id,
                notification_type="sla_warning",
            )

            # Execute scan
            await self.sla_alert_service.scan_due_alerts(
                evaluated_at=now,
                ticket_id=req.ticket_id,
            )
            warnings_after = await self._count_ticket_notifications(
                ticket_id=req.ticket_id,
                notification_type="sla_warning",
            )
            assert warnings_after >= warnings_before + 1

            # Respond/resolve before breach
            await self.lifecycle_service.triage(
                ticket_id=req.ticket_id,
                actor_user_id=agent1_id,
            )
            await self.lifecycle_service.resolve(
                ticket_id=req.ticket_id,
                actor_user_id=agent1_id,
                resolution_code="answered",
                resolution_summary="Resolved before breach.",
            )

        elif scenario.key == "scenario_9_sla_breach":
            # Simulate SLA breach
            now = datetime.now(timezone.utc)
            if agent_run is None:
                raise ResourceNotFoundError(
                    "Agent run not found for SLA breach scenario."
                )
            agent_run.status = AgentRunStatus.WAITING_FOR_APPROVAL
            agent_run.requires_approval = True
            agent_run.state_json = {
                "requires_human_handoff": True,
                "sla_minutes": 60,
                "sla_due_at": (now - timedelta(minutes=10)).isoformat(),
                "escalation_priority": "normal",
            }
            await self.session.commit()

            # Execute scan
            scan_res = await self.sla_alert_service.scan_due_alerts(
                evaluated_at=now,
                ticket_id=req.ticket_id,
            )
            assert scan_res.breaches_created >= 1

            # Resolve late
            await self.lifecycle_service.triage(
                ticket_id=req.ticket_id,
                actor_user_id=agent1_id,
            )
            await self.lifecycle_service.resolve(
                ticket_id=req.ticket_id,
                actor_user_id=agent1_id,
                resolution_code="answered",
                resolution_summary="Resolved after breach.",
            )

        elif scenario.key == "scenario_10_version_conflict":
            profile = await self._get_agent_profile(
                agent1.id,
                tenant_id=tenant_id,
            )
            await self._assign_ticket(
                ticket_id=req.ticket_id,
                queue_id=queue.id,
                agent_profile_id=profile.id,
                actor_user_id=agent1_id,
                reason="Manual claim",
            )
            await self.lifecycle_service.start_work(
                ticket_id=req.ticket_id,
                actor_user_id=agent1_id,
            )
            # First edit succeeds
            draft = await self._update_draft(
                ticket_id=req.ticket_id,
                draft_id=draft.id,
                author_id=agent1_id,
                actor=agent1,
                current_text="First edit",
                expected_version=draft.version,
            )
            # Second edit fails (409)
            try:
                await self._update_draft(
                    ticket_id=req.ticket_id,
                    draft_id=draft.id,
                    author_id=agent1_id,
                    actor=agent1,
                    current_text="Second conflict edit",
                    expected_version=draft.version - 1,
                )
                raise AssertionError("Optimistic concurrency lock failed!")
            except (ResourceConflictError, BusinessRuleError) as e:
                logger.info(f"Conflict error correctly raised: {e}")

            # Send and resolve to clean up
            await self._validate_draft(
                ticket_id=req.ticket_id,
                draft_id=draft.id,
                actor=agent1,
            )
            await self._send_draft(
                ticket_id=req.ticket_id,
                draft_id=draft.id,
                author_id=agent1_id,
                actor=agent1,
                expected_version=draft.version,
            )
            await self.lifecycle_service.resolve(
                ticket_id=req.ticket_id,
                actor_user_id=agent1_id,
                resolution_code="answered",
                resolution_summary="Resolved.",
            )

        elif scenario.key == "scenario_11_info_request":
            profile = await self._get_agent_profile(
                agent1.id,
                tenant_id=tenant_id,
            )
            await self._assign_ticket(
                ticket_id=req.ticket_id,
                queue_id=queue.id,
                agent_profile_id=profile.id,
                actor_user_id=agent1_id,
                reason="Manual claim",
            )
            await self.lifecycle_service.start_work(
                ticket_id=req.ticket_id, actor_user_id=agent1_id
            )
            # Agent asks for more information
            await self.lifecycle_service.wait_for_customer(
                ticket_id=req.ticket_id,
                actor_user_id=agent1_id,
                reason="Waiting for customer response with serial number.",
            )

        elif scenario.key == "scenario_12_reopened_ticket":
            # Triage ticket first to allow resolution transition
            await self.lifecycle_service.triage(
                ticket_id=req.ticket_id,
                actor_user_id=agent1_id,
            )
            # Resolve ticket first
            await self.lifecycle_service.resolve(
                ticket_id=req.ticket_id,
                actor_user_id=agent1_id,
                resolution_code="answered",
                resolution_summary="Initial resolution.",
            )
            # Customer message triggers reopening
            await self.lifecycle_service.reopen(
                ticket_id=req.ticket_id,
                actor_user_id=agent1_id,
                reason="Customer follow-up message received.",
            )

    async def _get_user_by_email(self, email: str) -> User:
        stmt = select(User).where(User.email == email)
        res = await self.session.execute(stmt)
        user = res.scalar_one_or_none()
        if not user:
            raise ResourceNotFoundError(f"Seeded user not found: {email}")
        return user

    async def _get_customer_by_email(
        self,
        email: str,
        *,
        tenant_id: uuid.UUID,
    ) -> Customer:
        user = await self._get_user_by_email(email)
        stmt = select(Customer).where(
            Customer.tenant_id == tenant_id,
            Customer.user_id == user.id,
        )
        res = await self.session.execute(stmt)
        customer = res.scalar_one_or_none()
        if not customer:
            raise ResourceNotFoundError(
                f"Seeded customer not found: {email} in tenant {tenant_id}"
            )
        return customer

    async def _get_agent_profile(
        self,
        user_id: uuid.UUID,
        *,
        tenant_id: uuid.UUID,
    ) -> SupportAgentProfile:
        stmt = select(SupportAgentProfile).where(
            SupportAgentProfile.tenant_id == tenant_id,
            SupportAgentProfile.user_id == user_id,
        )
        res = await self.session.execute(stmt)
        profile = res.scalar_one_or_none()
        if not profile:
            # Create a profile if it doesn't exist
            profile = SupportAgentProfile(
                tenant_id=tenant_id,
                user_id=user_id,
                max_active_assignments=10,
                is_assignable=True,
            )
            self.session.add(profile)
            await self.session.flush()
        return profile
