import asyncio
import logging
import re
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.core.exceptions import BusinessRuleError, ResourceConflictError, ResourceNotFoundError
from app.models.conversation import ConversationChannel
from app.models.message import MessageSenderType, MessageVisibility
from app.models.support_channel import SupportChannelType
from app.models.user import UserRole
from app.repositories.agent_run import AgentRunRepository
from app.repositories.conversation import ConversationRepository
from app.repositories.customer import CustomerRepository
from app.repositories.message import MessageRepository
from app.repositories.order import OrderRepository
from app.repositories.user import UserRepository
from app.schemas.agent import AgentProcessRequest
from app.schemas.conversation import ConversationCreate
from app.schemas.customer import CustomerCreate
from app.schemas.message import MessageCreate, MessageAttachmentCreate
from app.schemas.support import (
    SupportIntakeEvaluateRead,
    SupportIntakeEvaluateRequest,
    SupportRequestChannel,
    SupportRequestCreate,
    SupportRequestRead,
)
from app.schemas.ticket import TicketCreate
from app.services.agent_workflow import AgentWorkflowService
from app.services.assignment import AssignmentService
from app.services.conversation import ConversationService
from app.services.customer import CustomerService
from app.services.customer_portal_claim import CustomerPortalClaimService
from app.services.message import MessageService
from app.services.support_channel import SupportChannelService
from app.services.ticket import TicketService
from app.services.user import UserService


IDEMPOTENCY_KEY_FIELD = "support_request_idempotency_key"
ORDER_ID_FIELD = "support_request_order_id"
ORDER_NUMBER_FIELD = "support_request_order_number"
EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")

logger = logging.getLogger(__name__)


def _log_post_intake_task_result(task: asyncio.Task[None]) -> None:
    try:
        task.result()
    except asyncio.CancelledError:
        logger.info("Support request post-intake processing was cancelled.")
    except Exception:
        logger.exception("Support request post-intake processing failed.")


async def run_support_request_post_intake_processing(
    *,
    ticket_id: uuid.UUID,
    conversation_id: uuid.UUID,
    triggering_message_id: uuid.UUID,
    customer_user_id: uuid.UUID,
    tenant_id: uuid.UUID,
) -> None:
    async with AsyncSessionLocal() as session:
        workflow_service = AgentWorkflowService(session)
        message_service = MessageService(session)
        agent_run_repository = AgentRunRepository(session)

        import os
        if os.environ.get("SIMULATION_MODE") != "true":
            assignment_service = AssignmentService(session)
            try:
                await assignment_service.assign_ticket_automatically(
                    ticket_id=ticket_id,
                    actor_user_id=customer_user_id,
                    explicit_queue_id=None,
                    reason="Automatic assignment upon ticket intake.",
                )
            except (
                BusinessRuleError,
                ResourceConflictError,
                ResourceNotFoundError,
            ) as exc:
                logger.info(
                    "Automatic assignment skipped after intake: %s",
                    exc,
                    extra={"ticket_id": str(ticket_id)},
                )
                await assignment_service.record_assignment_failure(
                    ticket_id=ticket_id,
                    actor_user_id=customer_user_id,
                    reason=str(exc),
                    metadata_json={
                        "failure_type": type(exc).__name__,
                        "stage": "support_request_auto_assignment",
                    },
                )
            except Exception as exc:
                logger.exception(
                    "Automatic assignment failed unexpectedly after intake.",
                    extra={"ticket_id": str(ticket_id)},
                )
                await assignment_service.record_assignment_failure(
                    ticket_id=ticket_id,
                    actor_user_id=customer_user_id,
                    reason="Unexpected assignment engine failure.",
                    metadata_json={
                        "failure_type": type(exc).__name__,
                        "stage": "support_request_auto_assignment",
                    },
                )

        try:
            await workflow_service.process_ticket(
                ticket_id=ticket_id,
                payload=AgentProcessRequest(
                    conversation_id=conversation_id,
                    triggering_message_id=triggering_message_id,
                ),
                initiated_by_id=customer_user_id,
                tenant_id=tenant_id,
            )
        except Exception as exc:
            logger.exception(
                "Support request AI enrichment failed after durable intake.",
                extra={"ticket_id": str(ticket_id)},
            )
            try:
                await message_service.create_message(
                    MessageCreate(
                        conversation_id=conversation_id,
                        sender_id=None,
                        sender_type=MessageSenderType.SYSTEM,
                        visibility=MessageVisibility.STAFF_ONLY,
                        content=(
                            "AI enrichment failed after intake; human review "
                            "required."
                        ),
                        model_generated=False,
                        message_metadata={
                            "operation": "support_request_ai_enrichment",
                            "failure_type": type(exc).__name__,
                        },
                    )
                )
            except Exception:
                logger.exception(
                    "Could not record support request AI enrichment failure.",
                    extra={"ticket_id": str(ticket_id)},
                )

            # Keep a repository touch in this failure path so tests and future
            # instrumentation can still discover any partially-created failed
            # run without blocking the original portal handoff.
            await agent_run_repository.list_by_ticket(ticket_id)


class SupportRequestService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.user_repository = UserRepository(session)
        self.customer_repository = CustomerRepository(session)
        self.order_repository = OrderRepository(session)
        self.conversation_repository = ConversationRepository(session)
        self.message_repository = MessageRepository(session)
        self.agent_run_repository = AgentRunRepository(session)
        self.user_service = UserService(session)
        self.customer_service = CustomerService(session)
        self.claim_service = CustomerPortalClaimService(session)
        self.ticket_service = TicketService(session)
        self.conversation_service = ConversationService(session)
        self.message_service = MessageService(session)
        self.agent_workflow_service = AgentWorkflowService(session)
        self.support_channel_service = SupportChannelService(session)

    async def submit_request(
        self,
        *,
        payload: SupportRequestCreate,
        idempotency_key: str | None,
        tenant_id: uuid.UUID,
    ) -> SupportRequestRead:
        request_key = self._resolve_request_key(
            payload=payload,
            idempotency_key=idempotency_key,
            tenant_id=tenant_id,
        )
        existing_response = await self._get_existing_response(
            request_key,
            tenant_id=tenant_id,
        )

        if existing_response is not None:
            return existing_response

        order = None
        if payload.order_number is not None and payload.order_number.strip():
            order = await self.order_repository.get_by_number_for_tenant(
                order_number=payload.order_number,
                tenant_id=tenant_id,
            )
            if order is None:
                raise ResourceNotFoundError("Order not found.")

            customer = await self.customer_repository.get_by_id_for_tenant(
                customer_id=order.customer_id,
                tenant_id=tenant_id,
            )
            if customer is None:
                raise ResourceNotFoundError(
                    "Customer associated with order not found."
                )

            user = await self.user_repository.get_by_id(customer.user_id)
            if user is None:
                raise ResourceNotFoundError("User associated with customer not found.")

            if user.email.lower().strip() != str(payload.customer_email).lower().strip():
                raise BusinessRuleError(
                    "The order does not belong to the specified customer.",
                )
        else:
            customer = await self._resolve_customer(
                payload,
                tenant_id=tenant_id,
            )
        from datetime import datetime, timezone
        ticket = await self.ticket_service.create_ticket(
            TicketCreate(
                customer_id=customer.id,
                subject=payload.subject.strip(),
                description=payload.message.strip(),
                category=payload.category,
                order_id=order.id if order is not None else None,
                created_by_source=f"support_{payload.channel.value}",
            ),
            commit=False,
            tenant_id=tenant_id,
        )
        ticket.handoff_started_at = datetime.now(timezone.utc)

        support_channel = (
            await self.support_channel_service.find_connected_channel_for_intake(
                tenant_id=tenant_id,
                channel_type=self._map_support_channel_type(payload.channel),
            )
        )

        conversation = await self.conversation_service.create_conversation(
            ConversationCreate(
                ticket_id=ticket.id,
                channel=self._map_channel(payload.channel),
                support_channel_id=(
                    support_channel.id if support_channel is not None else None
                ),
            ),
            commit=False,
        )

        last_message = None
        if payload.intake_messages:
            for intake_msg in payload.intake_messages:
                sender_type = (
                    MessageSenderType.AI_AGENT
                    if intake_msg.sender == "assistant"
                    else MessageSenderType.CUSTOMER
                )
                
                # Only the first message gets the metadata block.
                msg_metadata = {}
                if last_message is None:
                    msg_metadata = {
                        **payload.metadata,
                        IDEMPOTENCY_KEY_FIELD: request_key,
                        ORDER_ID_FIELD: str(order.id) if order is not None else None,
                        ORDER_NUMBER_FIELD: payload.order_number,
                        "support_intake_state": self._support_intake_metadata(
                            payload=payload,
                            order_id=order.id if order is not None else None,
                            order_verified=order is not None,
                        ),
                        "support_request_channel": payload.channel.value,
                        "support_channel_id": (
                            str(support_channel.id)
                            if support_channel is not None
                            else None
                        ),
                    }

                msg = await self.message_service.create_message(
                    MessageCreate(
                        conversation_id=conversation.id,
                        sender_id=None if sender_type == MessageSenderType.AI_AGENT else customer.user_id,
                        sender_type=sender_type,
                        visibility=MessageVisibility.CUSTOMER_VISIBLE,
                        content=intake_msg.text.strip(),
                        model_generated=(sender_type == MessageSenderType.AI_AGENT),
                        message_metadata=msg_metadata,
                        attachments=[
                            MessageAttachmentCreate(**a) for a in intake_msg.attachments
                        ]
                    ),
                    commit=False,
                )
                last_message = msg
        else:
            last_message = await self.message_service.create_message(
                MessageCreate(
                    conversation_id=conversation.id,
                    sender_id=customer.user_id,
                    sender_type=MessageSenderType.CUSTOMER,
                    visibility=MessageVisibility.CUSTOMER_VISIBLE,
                    content=payload.message.strip(),
                    model_generated=False,
                    message_metadata={
                        **payload.metadata,
                        IDEMPOTENCY_KEY_FIELD: request_key,
                        ORDER_ID_FIELD: str(order.id) if order is not None else None,
                        ORDER_NUMBER_FIELD: payload.order_number,
                        "support_intake_state": self._support_intake_metadata(
                            payload=payload,
                            order_id=order.id if order is not None else None,
                            order_verified=order is not None,
                        ),
                        "support_request_channel": payload.channel.value,
                        "support_channel_id": (
                            str(support_channel.id)
                            if support_channel is not None
                            else None
                        ),
                    },
                ),
                commit=False,
            )

        user = await self.user_repository.get_by_id(customer.user_id)
        if user is None:
            raise ResourceNotFoundError("Customer user not found.")
        claim, claim_token = await self.claim_service.create_claim(
            user=user,
            customer=customer,
            ticket=ticket,
            conversation=conversation,
        )
        await self.session.commit()

        import os
        if os.environ.get("SIMULATION_MODE") != "true":
            task = asyncio.create_task(
                run_support_request_post_intake_processing(
                    ticket_id=ticket.id,
                    conversation_id=conversation.id,
                    triggering_message_id=last_message.id,
                    customer_user_id=customer.user_id,
                    tenant_id=ticket.tenant_id,
                )
            )
            task.add_done_callback(_log_post_intake_task_result)

        return SupportRequestRead(
            customer_id=customer.id,
            order_id=order.id if order is not None else None,
            conversation_id=conversation.id,
            message_id=last_message.id,
            ticket_id=ticket.id,
            ticket_number=ticket.ticket_number,
            agent_run_id=None,
            ticket_status=ticket.status,
            workflow_status="queued",
            portal_claim_token=claim_token,
            portal_claim_expires_at=claim.expires_at,
            portal_url=(
                f"/support/claim?token={claim_token}"
            ),
        )

    async def evaluate_intake(
        self,
        payload: SupportIntakeEvaluateRequest,
        *,
        tenant_id: uuid.UUID,
    ) -> SupportIntakeEvaluateRead:
        known = self._known_intake_fields(payload)
        verified: dict[str, object] = {}
        unverified: dict[str, object] = {}
        missing: list[str] = []
        customer_identity: dict[str, object] = {}
        internal_reason: str | None = None
        order = None

        email = (payload.email or "").strip().lower()
        email_status = "not_provided"
        customer_status = "not_verified"
        order_status = "not_started"

        if email:
            if EMAIL_RE.match(email) is None:
                return self._intake_response(
                    payload=payload,
                    known=known,
                    verified=verified,
                    unverified={"email": email},
                    missing=["email"],
                    customer_status=customer_status,
                    email_status="invalid_syntax",
                    order_status=order_status,
                    action=(
                        "HUMAN_HANDOFF"
                        if payload.verification_attempts >= 2
                        else "REQUEST_EMAIL_CORRECTION"
                    ),
                    message=(
                        "I’m unable to complete the purchase verification "
                        "automatically, but I’ve saved your request so a support "
                        "specialist can continue from here."
                        if payload.verification_attempts >= 2
                        else "That email looks incomplete. Could you check it "
                        "and send the full email address used for the purchase?"
                    ),
                    internal_reason="email_invalid_syntax",
                )
            email_status = "syntax_valid"
            verified["email_syntax"] = True

        if payload.order_number and payload.order_number.strip():
            order = await self.order_repository.get_by_number_for_tenant(
                order_number=payload.order_number,
                tenant_id=tenant_id,
            )
            if order is None:
                order_status = "order_not_found"
                internal_reason = "order_number_not_found"
            elif email:
                customer = await self.customer_repository.get_by_id_for_tenant(
                    customer_id=order.customer_id,
                    tenant_id=tenant_id,
                )
                user = (
                    await self.user_repository.get_by_id(customer.user_id)
                    if customer is not None
                    else None
                )
                if user is not None and user.email.lower() == email:
                    order_status = "order_verified"
                    customer_status = "customer_matched"
                    customer_identity = {
                        "customer_id": str(customer.id),
                        "customer_name": user.full_name,
                    }
                    verified["order_id"] = str(order.id)
                    verified["order_number"] = order.order_number
                else:
                    order = None
                    order_status = "ownership_not_verified"
                    internal_reason = "order_email_mismatch"
            else:
                order_status = "order_candidate_found"
                missing.append("email")

        if order is None and payload.order_id_unavailable and email_status == "syntax_valid":
            user = await self.user_repository.get_by_email(email)
            customer = (
                await self.customer_repository.get_by_user_id_for_tenant(
                    user_id=user.id,
                    tenant_id=tenant_id,
                )
                if user is not None
                else None
            )
            if user is not None and customer is not None:
                customer_status = "customer_matched"
                customer_identity = {
                    "customer_id": str(customer.id),
                    "customer_name": user.full_name,
                }
                candidates = await self.order_repository.find_candidates_for_customer(
                    customer_id=customer.id,
                    tenant_id=tenant_id,
                    product_query=payload.product_name or payload.product_model,
                    approximate_purchase_date=payload.approximate_purchase_date,
                    limit=3,
                )
                if len(candidates) == 1:
                    order = candidates[0]
                    order_status = "order_verified"
                    verified["order_id"] = str(order.id)
                    verified["order_number"] = order.order_number
                elif len(candidates) > 1:
                    order_status = "multiple_order_candidates"
                    missing.append("approximate_purchase_date")
                    internal_reason = "multiple_order_candidates"
                else:
                    order_status = "no_order_candidates"
                    missing.append("approximate_purchase_date")
                    internal_reason = "no_order_candidates"
            else:
                customer_status = "customer_not_verified"
                order_status = "ownership_not_verified"
                internal_reason = "email_not_matched_to_customer"
                missing.append("approximate_purchase_date")

        if not payload.issue_description:
            missing.append("issue_description")
            action = "REQUEST_ISSUE_DESCRIPTION"
            message = "Tell me what happened and what you need help with."
        elif order_status == "order_verified" and order is not None:
            action = "CONFIRM_VERIFIED_ORDER"
            message = (
                "I verified the purchase details. Please review them before I "
                "connect you with support."
            )
        elif order_status == "order_not_found":
            missing.append("product_name")
            if email_status != "syntax_valid":
                missing.append("email")
            action = "REQUEST_EMAIL_AND_PRODUCT"
            message = (
                "I couldn’t find an order with that number. No problem — "
                "what item did you purchase?"
            )
        elif payload.order_id_unavailable:
            if not email:
                missing.append("email")
            if not (payload.product_name or payload.product_model):
                missing.append("product_name")
            if payload.verification_attempts >= 2 and email:
                action = "HUMAN_HANDOFF"
                message = (
                    "I’m unable to complete the purchase verification automatically, "
                    "but I’ve saved your request so a support specialist can "
                    "continue from here."
                )
            elif "approximate_purchase_date" in missing:
                action = "REQUEST_APPROXIMATE_PURCHASE_DATE"
                message = (
                    "I couldn't verify the purchase with those details. If you "
                    "remember the approximate purchase date, that may help me "
                    "narrow it down."
                )
            else:
                action = "REQUEST_EMAIL_AND_PRODUCT"
                message = (
                    "No problem. I can try to locate the purchase another way. "
                    "Could you share the email used for the order and the product "
                    "name or model?"
                )
        elif not payload.order_number:
            missing.append("order_number")
            action = "REQUEST_ORDER_ID"
            message = "Could you share the order ID for this purchase?"
        elif not email:
            missing.append("email")
            action = "REQUEST_EMAIL_AND_PRODUCT"
            message = "Thanks. What email address was used for that order?"
        elif payload.verification_attempts >= 2:
            action = "HUMAN_HANDOFF"
            message = (
                "I’m unable to complete the purchase verification automatically, "
                "but I’ve saved your request so a support specialist can continue "
                "from here."
            )
        else:
            action = "REQUEST_EMAIL_AND_PRODUCT"
            message = (
                "I couldn't verify the purchase with those details. Please check "
                "the order ID, or tell me if you need to locate it another way."
            )

        return self._intake_response(
            payload=payload,
            known=known,
            verified=verified,
            unverified=unverified,
            missing=missing,
            customer_status=customer_status,
            email_status=email_status,
            order_status=order_status,
            action=action,
            message=message,
            customer_identity=customer_identity,
            internal_reason=internal_reason,
            order=order,
        )

    def _resolve_request_key(
        self,
        *,
        payload: SupportRequestCreate,
        idempotency_key: str | None,
        tenant_id: uuid.UUID,
    ) -> str:
        prefix = f"tenant:{tenant_id}:"
        if idempotency_key is not None and idempotency_key.strip():
            return f"{prefix}{idempotency_key.strip()}"
        if payload.client_request_id is not None:
            return f"{prefix}{payload.client_request_id.strip()}"
        raise BusinessRuleError(
            "An Idempotency-Key header or client_request_id is required.",
        )

    async def _get_existing_response(
        self,
        request_key: str,
        *,
        tenant_id: uuid.UUID,
    ) -> SupportRequestRead | None:
        message = await self.message_repository.get_by_metadata_value(
            key=IDEMPOTENCY_KEY_FIELD,
            value=request_key,
        )

        if message is None:
            return None

        conversation = await self.conversation_repository.get_by_id(
            message.conversation_id,
        )
        if conversation is None:
            raise ResourceNotFoundError("Conversation not found.")

        ticket = await self.ticket_service.get_ticket_for_tenant(
            ticket_id=conversation.ticket_id,
            tenant_id=tenant_id,
        )
        agent_runs = await self.agent_run_repository.list_by_ticket(ticket.id)
        latest_run = agent_runs[0] if agent_runs else None
        order_id = await self._get_existing_order_id(
            message=message,
            ticket_customer_id=ticket.customer_id,
            tenant_id=tenant_id,
        )
        customer = await self.customer_repository.get_by_id_for_tenant(
            customer_id=ticket.customer_id,
            tenant_id=tenant_id,
        )
        if customer is None:
            raise ResourceNotFoundError("Customer not found.")
        user = await self.user_repository.get_by_id(customer.user_id)
        if user is None:
            raise ResourceNotFoundError("Customer user not found.")
        await self.claim_service.revoke_active_claims_for_ticket(
            ticket_id=ticket.id
        )
        claim, claim_token = await self.claim_service.create_claim(
            user=user,
            customer=customer,
            ticket=ticket,
            conversation=conversation,
        )
        await self.session.commit()

        return SupportRequestRead(
            customer_id=ticket.customer_id,
            order_id=order_id,
            conversation_id=conversation.id,
            message_id=message.id,
            ticket_id=ticket.id,
            ticket_number=ticket.ticket_number,
            agent_run_id=latest_run.id if latest_run is not None else None,
            ticket_status=ticket.status,
            workflow_status=(
                latest_run.status.value
                if latest_run is not None
                else "queued"
            ),
            portal_claim_token=claim_token,
            portal_claim_expires_at=claim.expires_at,
            portal_url=f"/support/claim?token={claim_token}",
        )

    async def _get_existing_order_id(
        self,
        *,
        message,
        ticket_customer_id: uuid.UUID,
        tenant_id: uuid.UUID,
    ) -> uuid.UUID | None:
        metadata = message.message_metadata or {}

        raw_order_id = metadata.get(ORDER_ID_FIELD)
        if isinstance(raw_order_id, str) and raw_order_id.strip():
            try:
                return uuid.UUID(raw_order_id.strip())
            except ValueError:
                pass

        raw_order_number = metadata.get(ORDER_NUMBER_FIELD)
        if not isinstance(raw_order_number, str) or not raw_order_number.strip():
            return None

        order = await self.order_repository.get_by_number_for_tenant(
            order_number=raw_order_number,
            tenant_id=tenant_id,
        )
        if order is None or order.customer_id != ticket_customer_id:
            return None

        return order.id

    async def _resolve_customer(
        self,
        payload: SupportRequestCreate,
        *,
        tenant_id: uuid.UUID,
    ):
        raw_email = str(payload.customer_email).strip().lower()
        email_is_verified_syntax = EMAIL_RE.match(raw_email) is not None
        lookup_email = raw_email if email_is_verified_syntax else None
        user = (
            await self.user_repository.get_by_email(lookup_email)
            if lookup_email is not None
            else None
        )

        if user is None:
            email = (
                lookup_email
                if lookup_email is not None
                else f"unverified-{uuid.uuid4().hex}@supportops-unverified.com"
            )
            user = await self.user_service.create_portal_customer_user(
                email=email,
                full_name=(
                    payload.customer_name.strip()
                    if payload.customer_name
                    else "Portal Customer"
                ),
            )
        elif user.role != UserRole.CUSTOMER:
            raise BusinessRuleError(
                "Only customer users can submit support requests.",
            )

        customer = await self.customer_repository.get_by_user_id_for_tenant(
            user_id=user.id,
            tenant_id=tenant_id,
        )
        if customer is not None:
            return customer

        return await self.customer_service.create_customer(
            CustomerCreate(
                user_id=user.id,
                external_customer_id=payload.external_customer_reference,
                phone=payload.phone,
                metadata_json={
                    **payload.metadata,
                    "contact_email_verified": email_is_verified_syntax,
                    "raw_contact_email": None
                    if email_is_verified_syntax
                    else raw_email,
                    "human_verification_required": not email_is_verified_syntax,
                },
            ),
            tenant_id=tenant_id,
        )

    async def _resolve_order_for_customer(
        self,
        *,
        order_number: str,
        customer_id: uuid.UUID,
        tenant_id: uuid.UUID,
    ):
        order = await self.order_repository.get_by_number_for_tenant(
            order_number=order_number,
            tenant_id=tenant_id,
        )

        if order is None:
            raise ResourceNotFoundError("Order not found.")

        if order.customer_id != customer_id:
            raise BusinessRuleError(
                "The order does not belong to the specified customer.",
            )

        return order

    def _intake_response(
        self,
        *,
        payload: SupportIntakeEvaluateRequest,
        known: dict[str, object],
        verified: dict[str, object],
        unverified: dict[str, object],
        missing: list[str],
        customer_status: str,
        email_status: str,
        order_status: str,
        action: str,
        message: str,
        customer_identity: dict[str, object] | None = None,
        internal_reason: str | None = None,
        order=None,
    ) -> SupportIntakeEvaluateRead:
        return SupportIntakeEvaluateRead(
            customer_identity=customer_identity or {},
            customer_verification_status=customer_status,
            email_validation_status=email_status,
            order_verification_status=order_status,
            alternative_order_evidence=self._alternative_evidence(payload),
            known_fields=known,
            missing_fields=sorted(set(missing)),
            verified_fields=verified,
            unverified_fields=unverified,
            verification_attempts=payload.verification_attempts,
            next_required_action=action,
            customer_safe_message=message,
            internal_reason=internal_reason,
            order=(
                self._serialize_public_order(order)
                if order is not None and order_status == "order_verified"
                else None
            ),
        )

    @staticmethod
    def _known_intake_fields(
        payload: SupportIntakeEvaluateRequest,
    ) -> dict[str, object]:
        values = {
            "issue_description": payload.issue_description,
            "email": payload.email,
            "order_number": payload.order_number,
            "order_id_unavailable": payload.order_id_unavailable,
            "product_name": payload.product_name,
            "product_model": payload.product_model,
            "approximate_purchase_date": payload.approximate_purchase_date,
            "requested_resolution": payload.requested_resolution,
        }
        return {
            key: value
            for key, value in values.items()
            if value not in (None, "", False)
        }

    @staticmethod
    def _alternative_evidence(
        payload: SupportIntakeEvaluateRequest,
    ) -> dict[str, object]:
        return {
            key: value
            for key, value in {
                "email": payload.email,
                "product_name": payload.product_name,
                "product_model": payload.product_model,
                "approximate_purchase_date": payload.approximate_purchase_date,
            }.items()
            if value
        }

    @staticmethod
    def _support_intake_metadata(
        *,
        payload: SupportRequestCreate,
        order_id: uuid.UUID | None,
        order_verified: bool,
    ) -> dict[str, object]:
        return {
            "known_fields": {
                "email": str(payload.customer_email),
                "order_number": payload.order_number,
                "issue_description": payload.message,
            },
            "verified_fields": {
                "email_syntax": True,
                "order_id": str(order_id) if order_id is not None else None,
            },
            "order_verification_status": (
                "order_verified" if order_verified else "verification_pending"
            ),
            "next_required_action": (
                "CONFIRM_VERIFIED_ORDER" if order_verified else "HUMAN_HANDOFF"
            ),
        }

    @staticmethod
    def _serialize_public_order(order) -> dict[str, object]:
        return {
            "id": str(order.id),
            "order_number": order.order_number,
            "status": order.status.value,
            "payment_status": order.payment_status.value,
            "fulfillment_status": order.fulfillment_status.value,
            "currency": order.currency,
            "total_amount": str(order.total_amount),
            "items": [
                {
                    "product_name": item.product_name,
                    "sku": item.sku,
                    "quantity": item.quantity,
                    "unit_price": str(item.unit_price),
                    "total_price": str(item.total_price),
                }
                for item in order.items
            ],
        }

    @staticmethod
    def _map_channel(
        channel: SupportRequestChannel,
    ) -> ConversationChannel:
        if channel == SupportRequestChannel.EMAIL:
            return ConversationChannel.EMAIL
        return ConversationChannel.WEB_CHAT

    @staticmethod
    def _map_support_channel_type(
        channel: SupportRequestChannel,
    ) -> SupportChannelType:
        if channel == SupportRequestChannel.EMAIL:
            return SupportChannelType.EMAIL
        return SupportChannelType.WEB_CHAT
