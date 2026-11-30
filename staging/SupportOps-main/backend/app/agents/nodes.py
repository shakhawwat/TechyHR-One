import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.state import AgentState
from app.core.exceptions import (
    BusinessRuleError,
    ResourceNotFoundError,
)
from app.repositories.conversation import ConversationRepository
from app.repositories.customer import CustomerRepository
from app.repositories.message import MessageRepository
from app.repositories.order import OrderRepository
from app.repositories.ticket import TicketRepository
from app.services.cancellation_eligibility import (
    CancellationEligibilityService,
)
from app.services.order_lookup import OrderLookupService
from app.services.escalation_routing import (
    EscalationRoutingService,
)
from app.services.payment_issue_analysis import (
    PaymentIssueAnalysisService,
)
from app.services.refund_eligibility import RefundEligibilityService
from app.services.return_replacement_eligibility import (
    ReturnReplacementEligibilityService,
)
from app.services.llm import DraftRequest
from app.services.support_drafting import (
    SupportDraftingService,
)
from app.services.knowledge_retrieval import KnowledgeRetrievalService


HIGH_RISK_INTENTS = {
    "refund_request",
    "cancellation_request",
    "return_replacement_request",
    "payment_issue",
    "complaint",
}


class DeterministicSupportNodes:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.ticket_repository = TicketRepository(session)
        self.conversation_repository = ConversationRepository(
            session,
        )
        self.message_repository = MessageRepository(session)
        self.customer_repository = CustomerRepository(session)
        self.order_repository = OrderRepository(session)
        self.order_lookup = OrderLookupService(session)
        self.escalation_routing = EscalationRoutingService()
        self.cancellation_eligibility = (
            CancellationEligibilityService()
        )
        self.refund_eligibility = RefundEligibilityService()
        self.payment_issue_analysis = (
            PaymentIssueAnalysisService()
        )
        self.return_replacement_eligibility = (
            ReturnReplacementEligibilityService()
        )
        self.knowledge_retrieval = KnowledgeRetrievalService(
            session,
        )
        self.drafting_service = SupportDraftingService()

    @staticmethod
    def parse_uuid(
        value: str,
        field_name: str,
    ) -> uuid.UUID:
        try:
            return uuid.UUID(value)
        except (TypeError, ValueError) as exc:
            raise BusinessRuleError(
                f"Workflow state contains an invalid {field_name}.",
            ) from exc

    async def load_context(
        self,
        state: AgentState,
    ) -> dict[str, Any]:
        ticket_id = self.parse_uuid(
            state["ticket_id"],
            "ticket ID",
        )
        conversation_id = self.parse_uuid(
            state["conversation_id"],
            "conversation ID",
        )
        message_id = self.parse_uuid(
            state["triggering_message_id"],
            "triggering message ID",
        )

        ticket = await self.ticket_repository.get_by_id(ticket_id)

        if ticket is None:
            raise ResourceNotFoundError("Ticket not found.")

        conversation = await self.conversation_repository.get_by_id(
            conversation_id,
        )

        if conversation is None:
            raise ResourceNotFoundError("Conversation not found.")

        if conversation.ticket_id != ticket.id:
            raise BusinessRuleError(
                "Conversation does not belong to the specified ticket.",
            )

        message = await self.message_repository.get_by_id(
            message_id,
        )

        if message is None:
            raise ResourceNotFoundError(
                "Triggering message not found.",
            )

        if message.conversation_id != conversation.id:
            raise BusinessRuleError(
                "Triggering message does not belong to the "
                "specified conversation.",
            )

        customer = await self.customer_repository.get_by_id(
            ticket.customer_id,
        )

        if customer is None:
            raise ResourceNotFoundError("Customer not found.")

        messages = await self.message_repository.list_by_conversation(
            conversation.id,
        )

        return {
            "tenant_id": str(ticket.tenant_id),
            "ticket_number": ticket.ticket_number,
            "ticket_subject": ticket.subject,
            "ticket_summary": ticket.summary,
            "ticket_category": ticket.category.value,
            "ticket_priority": ticket.priority.value,
            "ticket_status": ticket.status.value,
            "ticket_created_at": (
                ticket.created_at.isoformat()
                if ticket.created_at is not None
                else None
            ),
            "assigned_to_id": (
                str(ticket.assigned_to_id)
                if ticket.assigned_to_id is not None
                else None
            ),
            "customer_id": str(customer.id),
            "customer_user_id": str(customer.user_id),
            "customer_external_id": customer.external_customer_id,
            "customer_phone": customer.phone,
            "customer_risk_flag": customer.risk_flag,
            "triggering_message": message.content,
            "conversation_messages": [
                {
                    "id": str(item.id),
                    "sender_type": item.sender_type.value,
                    "content": item.content,
                    "model_generated": item.model_generated,
                    "created_at": item.created_at.isoformat(),
                }
                for item in messages
            ],
        }

    async def classify_ticket(
        self,
        state: AgentState,
    ) -> dict[str, Any]:
        category = state.get(
            "ticket_category",
            "general",
        ).lower()

        text = " ".join(
            [
                state.get("ticket_subject", ""),
                state.get("ticket_summary") or "",
                state.get("triggering_message", ""),
            ]
        ).lower()

        category_mapping = {
            "refund": "refund_request",
            "return": "return_replacement_request",
            "replacement": "return_replacement_request",
            "cancellation": "cancellation_request",
            "payment": "payment_issue",
            "complaint": "complaint",
            "shipping": "shipping_issue",
            "technical": "technical_issue",
            "product": "product_question",
            "order": "order_issue",
        }

        return_replacement_keywords = {
            "return",
            "replacement",
            "exchange",
            "damaged",
            "defective",
            "wrong item",
            "missing item",
            "not as described",
            "size",
            "fit",
            "changed my mind",
            "arrived damaged",
        }

        if any(keyword in text for keyword in return_replacement_keywords):
            return {
                "intent": "return_replacement_request",
                "confidence": 0.93,
            }

        payment_issue_keywords = {
            "duplicate charge",
            "charged twice",
            "double charged",
            "double charge",
            "unauthorized charge",
            "fraudulent charge",
            "unknown charge",
            "charged after cancellation",
            "charged after cancel",
            "refund delay",
            "refund not received",
            "refund pending",
            "incorrect amount",
            "wrong amount",
            "overcharged",
            "undercharged",
            "payment pending",
            "pending payment",
            "payment failed",
            "payment declined",
            "card declined",
            "declined payment",
            "billing mismatch",
        }

        if any(keyword in text for keyword in payment_issue_keywords):
            return {
                "intent": "payment_issue",
                "confidence": 0.94,
            }

        if category in category_mapping:
            return {
                "intent": category_mapping[category],
                "confidence": 0.95,
            }

        keyword_rules = [
            (
                "refund_request",
                {
                    "refund",
                    "money back",
                    "reimburse",
                },
            ),
            (
                "cancellation_request",
                {
                    "cancel",
                    "cancellation",
                    "stop my order",
                },
            ),
            (
                "return_replacement_request",
                {
                    "return",
                    "replacement",
                    "exchange",
                    "damaged",
                    "defective",
                    "wrong item",
                    "missing item",
                    "not as described",
                    "size",
                    "fit",
                    "changed my mind",
                },
            ),
            (
                "payment_issue",
                {
                    "payment",
                    "charged",
                    "charge",
                    "card",
                    "billing",
                },
            ),
            (
                "shipping_issue",
                {
                    "delivery",
                    "shipping",
                    "package",
                    "parcel",
                    "late",
                    "arrive",
                    "tracking",
                },
            ),
            (
                "technical_issue",
                {
                    "login",
                    "error",
                    "bug",
                    "technical",
                    "password",
                    "access",
                },
            ),
            (
                "complaint",
                {
                    "complaint",
                    "angry",
                    "terrible",
                    "unacceptable",
                    "worst",
                },
            ),
            (
                "product_question",
                {
                    "product",
                    "feature",
                    "specification",
                    "compatible",
                },
            ),
            (
                "order_issue",
                {
                    "order",
                    "item",
                    "purchase",
                },
            ),
        ]

        for intent, keywords in keyword_rules:
            if any(keyword in text for keyword in keywords):
                return {
                    "intent": intent,
                    "confidence": 0.82,
                }

        return {
            "intent": "general_support",
            "confidence": 0.60,
        }

    async def retrieve_customer_context(
        self,
        state: AgentState,
    ) -> dict[str, Any]:
        return {
            "customer_context": {
                "customer_id": state["customer_id"],
                "user_id": state["customer_user_id"],
                "external_customer_id": state.get(
                    "customer_external_id",
                ),
                "phone": state.get("customer_phone"),
                "risk_flag": state.get(
                    "customer_risk_flag",
                    False,
                ),
            }
        }

    async def retrieve_order_context(
        self,
        state: AgentState,
    ) -> dict[str, Any]:
        customer_id = self.parse_uuid(
            state["customer_id"],
            "customer ID",
        )

        lookup = await self.order_lookup.lookup(
            customer_id=customer_id,
            message=state.get(
                "triggering_message",
                "",
            ),
        )

        order_context: list[dict[str, Any]] = []
        has_carrier_scan = False
        latest_shipment_event = None

        if (
            lookup.matched
            and lookup.ownership_verified
            and lookup.order is not None
        ):
            order_context.append(lookup.order)
            has_carrier_scan = bool(
                lookup.order.get(
                    "has_carrier_scan",
                    False,
                )
            )
            latest_shipment_event = (
                lookup.order.get(
                    "latest_shipment_event"
                )
            )

        return {
            "order_context": order_context,
            "order_lookup_matched": lookup.matched,
            "order_lookup_reference_type": (
                lookup.reference_type
            ),
            "order_lookup_reference_value": (
                lookup.reference_value
            ),
            "order_lookup_ownership_verified": (
                lookup.ownership_verified
            ),
            "order_lookup_reason": lookup.reason,
            "has_carrier_scan": has_carrier_scan,
            "latest_shipment_event": (
                latest_shipment_event
            ),
        }

    async def retrieve_knowledge_context(
        self,
        state: AgentState,
    ) -> dict[str, Any]:
        tenant_id = self.parse_uuid(
            state["tenant_id"],
            "tenant ID",
        )
        query_terms, context = (
            await self.knowledge_retrieval.retrieve(
                intent=state.get(
                    "intent",
                    "general_support",
                ),
                ticket_subject=state.get(
                    "ticket_subject",
                    "",
                ),
                ticket_summary=state.get(
                    "ticket_summary",
                ),
                triggering_message=state.get(
                    "triggering_message",
                    "",
                ),
                tenant_id=tenant_id,
                limit=3,
            )
        )

        return {
            "knowledge_query_terms": query_terms,
            "knowledge_context": context,
        }

    async def assess_risk(
        self,
        state: AgentState,
    ) -> dict[str, Any]:
        reasons: list[str] = []
        risk_score = 0

        intent = state.get(
            "intent",
            "general_support",
        )

        priority = state.get(
            "ticket_priority",
            "normal",
        )

        confidence = state.get(
            "confidence",
            0.0,
        )

        if intent in HIGH_RISK_INTENTS:
            risk_score += 3
            reasons.append(
                f"Intent '{intent}' requires controlled handling.",
            )

        if priority == "urgent":
            risk_score += 4
            reasons.append("Ticket priority is urgent.")
        elif priority == "high":
            risk_score += 1
            reasons.append("Ticket priority is high.")

        if state.get("customer_risk_flag", False):
            risk_score += 4
            reasons.append("Customer account has an active risk flag.")

        if confidence < 0.65:
            risk_score += 1
            reasons.append(
                "Intent classification confidence is low.",
            )

        order_context = state.get("order_context", [])
        knowledge_context = state.get(
            "knowledge_context",
            [],
        )

        if intent in {
            "refund_request",
            "cancellation_request",
            "payment_issue",
        } and not order_context:
            risk_score += 1
            reasons.append(
                "No order context is available for the requested action.",
            )

        if (
            intent in HIGH_RISK_INTENTS
            and not knowledge_context
        ):
            risk_score += 1
            reasons.append(
                "No active knowledge policy was retrieved for "
                "the controlled request.",
            )

        if risk_score >= 7:
            risk_level = "critical"
        elif risk_score >= 3:
            risk_level = "high"
        elif risk_score >= 1:
            risk_level = "medium"
        else:
            risk_level = "low"

        if not reasons:
            reasons.append(
                "No elevated deterministic risk conditions were found.",
            )

        refund_result = None
        cancellation_result = None

        if intent == "refund_request":
            refund_result = (
                self.refund_eligibility.evaluate(
                    order_context=list(
                        order_context or []
                    ),
                    knowledge_context=list(
                        knowledge_context or []
                    ),
                    ownership_verified=bool(
                        state.get(
                            "order_lookup_ownership_verified",
                            False,
                        )
                    ),
                )
            )

            reasons.append(
                "Refund eligibility recommendation: "
                f"{refund_result.decision}."
            )

        payment_issue_result = None

        if intent == "payment_issue":
            payment_issue_result = (
                self.payment_issue_analysis.evaluate(
                    order_context=list(order_context or []),
                    knowledge_context=list(
                        knowledge_context or []
                    ),
                    ownership_verified=bool(
                        state.get(
                            "order_lookup_ownership_verified",
                            False,
                        )
                    ),
                    customer_message=state.get(
                        "triggering_message",
                        "",
                    ),
                    ticket_subject=state.get(
                        "ticket_subject",
                        "",
                    ),
                    ticket_summary=state.get("ticket_summary"),
                )
            )

            reasons.append(
                "Payment issue analysis recommendation: "
                f"{payment_issue_result.decision} "
                f"({payment_issue_result.issue_type})."
            )

        return_replacement_result = None

        if intent == "return_replacement_request":
            return_replacement_result = (
                self.return_replacement_eligibility.evaluate(
                    order_context=list(order_context or []),
                    knowledge_context=list(knowledge_context or []),
                    ownership_verified=bool(
                        state.get(
                            "order_lookup_ownership_verified",
                            False,
                        )
                    ),
                    customer_message=state.get(
                        "triggering_message",
                        "",
                    ),
                    ticket_subject=state.get(
                        "ticket_subject",
                        "",
                    ),
                    ticket_summary=state.get("ticket_summary"),
                )
            )

            reasons.append(
                "Return or replacement eligibility recommendation: "
                f"{return_replacement_result.decision}."
            )

        if intent == "cancellation_request":
            cancellation_result = (
                self.cancellation_eligibility.evaluate(
                    order_context=list(
                        order_context or []
                    ),
                    knowledge_context=list(
                        knowledge_context or []
                    ),
                    ownership_verified=bool(
                        state.get(
                            "order_lookup_ownership_verified",
                            False,
                        )
                    ),
                )
            )

            reasons.append(
                "Cancellation eligibility recommendation: "
                f"{cancellation_result.decision}."
            )

        return {
            "risk_level": risk_level,
            "risk_reasons": reasons,
            "refund_eligibility": (
                refund_result.to_dict()
                if refund_result is not None
                else None
            ),
            "refund_decision": (
                refund_result.decision
                if refund_result is not None
                else None
            ),
            "refund_recommended_amount": (
                str(
                    refund_result.recommended_amount
                )
                if (
                    refund_result is not None
                    and refund_result.recommended_amount
                    is not None
                )
                else None
            ),
            "refund_currency": (
                refund_result.currency
                if refund_result is not None
                else None
            ),
            "refund_reason_codes": (
                list(refund_result.reason_codes)
                if refund_result is not None
                else []
            ),
            "payment_issue_analysis": (
                payment_issue_result.to_dict()
                if payment_issue_result is not None
                else None
            ),
            "payment_issue_decision": (
                payment_issue_result.decision
                if payment_issue_result is not None
                else None
            ),
            "payment_issue_type": (
                payment_issue_result.issue_type
                if payment_issue_result is not None
                else None
            ),
            "payment_issue_reason_codes": (
                list(payment_issue_result.reason_codes)
                if payment_issue_result is not None
                else []
            ),
            "payment_recommended_action": (
                payment_issue_result.payment_recommended_action
                if payment_issue_result is not None
                else None
            ),
            "payment_provider_review_required": (
                payment_issue_result.payment_provider_review_required
                if payment_issue_result is not None
                else None
            ),
            "payment_expected_amount": (
                str(payment_issue_result.payment_expected_amount)
                if (
                    payment_issue_result is not None
                    and payment_issue_result.payment_expected_amount
                    is not None
                )
                else None
            ),
            "payment_reported_amount": (
                str(payment_issue_result.payment_reported_amount)
                if (
                    payment_issue_result is not None
                    and payment_issue_result.payment_reported_amount
                    is not None
                )
                else None
            ),
            "payment_currency": (
                payment_issue_result.payment_currency
                if payment_issue_result is not None
                else None
            ),
            "return_replacement_eligibility": (
                return_replacement_result.to_dict()
                if return_replacement_result is not None
                else None
            ),
            "return_replacement_decision": (
                return_replacement_result.decision
                if return_replacement_result is not None
                else None
            ),
            "return_replacement_recommended_resolution": (
                return_replacement_result.recommended_resolution
                if return_replacement_result is not None
                else None
            ),
            "return_replacement_reason_codes": (
                list(return_replacement_result.reason_codes)
                if return_replacement_result is not None
                else []
            ),
            "return_replacement_issue_type": (
                return_replacement_result.issue_type
                if return_replacement_result is not None
                else None
            ),
            "return_replacement_currency": (
                return_replacement_result.currency
                if return_replacement_result is not None
                else None
            ),
            "return_replacement_estimated_refund_amount": (
                str(
                    return_replacement_result.estimated_refund_amount
                )
                if (
                    return_replacement_result is not None
                    and return_replacement_result.estimated_refund_amount
                    is not None
                )
                else None
            ),
            "return_replacement_days_since_delivery": (
                return_replacement_result.days_since_delivery
                if return_replacement_result is not None
                else None
            ),
            "return_replacement_return_window_days": (
                return_replacement_result.return_window_days
                if return_replacement_result is not None
                else None
            ),
            "return_replacement_refund_may_be_required": (
                return_replacement_result.refund_may_be_required
                if return_replacement_result is not None
                else None
            ),
            "return_replacement_replacement_inventory_verified": (
                return_replacement_result.replacement_inventory_verified
                if return_replacement_result is not None
                else None
            ),
            "return_replacement_affected_items": (
                list(return_replacement_result.affected_items)
                if return_replacement_result is not None
                else []
            ),
            "return_replacement_evidence_requirements": (
                list(
                    return_replacement_result.evidence_requirements
                )
                if return_replacement_result is not None
                else []
            ),
            "cancellation_eligibility": (
                cancellation_result.to_dict()
                if cancellation_result is not None
                else None
            ),
            "cancellation_decision": (
                cancellation_result.decision
                if cancellation_result is not None
                else None
            ),
            "cancellation_requires_refund": (
                cancellation_result.cancellation_requires_refund
                if cancellation_result is not None
                else None
            ),
            "cancellation_recommended_refund_amount": (
                str(
                    cancellation_result.recommended_refund_amount
                )
                if (
                    cancellation_result is not None
                    and cancellation_result.recommended_refund_amount
                    is not None
                )
                else None
            ),
            "cancellation_currency": (
                cancellation_result.currency
                if cancellation_result is not None
                else None
            ),
            "cancellation_reason_codes": (
                list(cancellation_result.reason_codes)
                if cancellation_result is not None
                else []
            ),
        }

    @staticmethod
    def _domain_requires_approval(
        state: AgentState,
    ) -> bool:
        payment_analysis = (
            state.get("payment_issue_analysis") or {}
        )
        if payment_analysis:
            return bool(
                payment_analysis.get(
                    "requires_approval",
                    False,
                )
            )

        refund_analysis = (
            state.get("refund_eligibility") or {}
        )
        if refund_analysis:
            return bool(
                refund_analysis.get(
                    "requires_approval",
                    False,
                )
            )

        cancellation_analysis = (
            state.get("cancellation_eligibility") or {}
        )
        if cancellation_analysis:
            return bool(
                cancellation_analysis.get(
                    "requires_approval",
                    False,
                )
            )

        return_replacement_analysis = (
            state.get(
                "return_replacement_eligibility"
            )
            or {}
        )
        if return_replacement_analysis:
            return bool(
                return_replacement_analysis.get(
                    "requires_approval",
                    False,
                )
            )

        # Preserve high-risk fallback only for workflows that do not
        # have a domain-specific deterministic analysis.
        return bool(
            state.get("risk_level", "low")
            in {"high", "critical"}
            or state.get("intent") in HIGH_RISK_INTENTS
        )

    async def evaluate_escalation_routing(
        self,
        state: AgentState,
    ) -> dict[str, Any]:
        domain_requires_approval = (
            self._domain_requires_approval(state)
        )

        routing = self.escalation_routing.evaluate(
            intent=state.get(
                "intent",
                "general_support",
            ),
            risk_level=state.get(
                "risk_level",
                "low",
            ),
            requires_approval=domain_requires_approval,
            approval_status=None,
            ticket_priority=state.get("ticket_priority"),
            ticket_created_at=state.get("ticket_created_at"),
            refund_eligibility=state.get("refund_eligibility"),
            cancellation_eligibility=state.get(
                "cancellation_eligibility"
            ),
            return_replacement_eligibility=state.get(
                "return_replacement_eligibility"
            ),
            payment_issue_analysis=state.get(
                "payment_issue_analysis"
            ),
            order_context=list(state.get("order_context") or []),
            triggering_message=state.get(
                "triggering_message"
            ),
        )

        final_requires_approval = (
            domain_requires_approval
            or routing.requires_human
        )

        approval_reason = state.get("approval_reason")

        if final_requires_approval and not approval_reason:
            approval_reason = routing.explanation

        return {
            "escalation_routing": routing.to_dict(),
            "escalation_handoff_type": routing.handoff_type,
            "escalation_queue": routing.queue,
            "escalation_priority": routing.priority,
            "escalation_reason_codes": list(routing.reason_codes),
            "escalation_explanation": routing.explanation,
            "requires_human_handoff": routing.requires_human,
            "requires_supervisor": routing.requires_supervisor,
            "required_human_specialty": routing.required_human_specialty,
            "minimum_skill_level": routing.minimum_skill_level,
            "sensitive_case": routing.sensitive_case,
            "certification_required": routing.certification_required,
            "sla_minutes": routing.sla_minutes,
            "sla_due_at": (
                routing.due_at.isoformat()
                if routing.due_at is not None
                else None
            ),
            "sla_breached": routing.breached,
            "requires_approval": final_requires_approval,
            "approval_reason": approval_reason,
        }

    async def _build_deterministic_draft(
        self,
        state: AgentState,
    ) -> str:
        intent = state.get(
            "intent",
            "general_support",
        )

        orders = state.get("order_context", [])
        attachment_count = int(state.get("attachment_count") or 0)

        order_reference = ""

        if orders:
            order_reference = (
                f" I found order {orders[0]['order_number']} "
                "associated with your account."
            )

        attachment_note = (
            " Thank you for including the attachment. A support "
            "agent can review the file before confirming the next "
            "step."
            if attachment_count > 0
            else ""
        )

        cancellation_body = (
            "Thank you for your cancellation request."
            f"{order_reference} An authorized support supervisor must "
            "review the order state before cancellation can be "
            "confirmed."
        )

        return_replacement_body = (
            "Thank you for your return or replacement request."
            f"{order_reference} An authorized support supervisor must "
            "review the order and policy before any return label, "
            "replacement, or refund action is confirmed."
        )

        payment_issue_body = (
            "Thank you for reporting the payment issue."
            f"{order_reference} For security, an authorized support "
            "supervisor will review the billing details before any "
            "account or payment action is taken."
        )

        if intent == "cancellation_request":
            cancellation_decision = state.get(
                "cancellation_decision"
            )
            cancellation_reason_codes = set(
                state.get("cancellation_reason_codes") or []
            )

            if cancellation_decision == "eligible":
                if state.get("cancellation_requires_refund", False):
                    body = (
                        "Thank you for your cancellation request."
                        f"{order_reference} The current order records "
                        "suggest the request may be eligible for "
                        "cancellation review, but an authorized "
                        "support supervisor must review the order "
                        "before any cancellation or financial action "
                        "occurs."
                    )
                else:
                    body = (
                        "Thank you for your cancellation request."
                        f"{order_reference} The current order records "
                        "suggest the request may be eligible for "
                        "cancellation review, but an authorized "
                        "support supervisor must review the order "
                        "before any cancellation occurs."
                    )
            elif "shipment_already_started" in cancellation_reason_codes:
                body = (
                    "Thank you for your cancellation request."
                    f"{order_reference} The available order records "
                    "show that shipment has already started, so the "
                    "order is not eligible for standard cancellation. "
                    "No cancellation has been performed."
                )
            elif "already_delivered" in cancellation_reason_codes:
                body = (
                    "Thank you for your cancellation request."
                    f"{order_reference} The available order records "
                    "show that the order has already been delivered, "
                    "so standard cancellation is not available. No "
                    "cancellation has been performed."
                )
            elif "already_cancelled" in cancellation_reason_codes:
                body = (
                    "Thank you for your cancellation request."
                    f"{order_reference} The available order records "
                    "show that the order is already cancelled. No "
                    "additional cancellation action has been performed."
                )
            elif "already_refunded" in cancellation_reason_codes:
                body = (
                    "Thank you for your cancellation request."
                    f"{order_reference} The available order records "
                    "show that the order is already fully refunded, so "
                    "standard cancellation is not available. No "
                    "cancellation has been performed."
                )
            else:
                body = (
                    "Thank you for your cancellation request."
                    f"{order_reference} The available evidence is "
                    "insufficient for an automatic cancellation "
                    "recommendation. An authorized support supervisor "
                    "must review the order before any action occurs."
                )
            cancellation_body = body

        if intent == "return_replacement_request":
            rr_decision = state.get("return_replacement_decision")
            rr_reason_codes = set(
                state.get("return_replacement_reason_codes") or []
            )
            rr_issue_type = state.get("return_replacement_issue_type")
            rr_resolution = state.get(
                "return_replacement_recommended_resolution"
            )

            if rr_decision == "eligible":
                resolution_text = (
                    str(rr_resolution or "review")
                    .replace("_", " ")
                    .strip()
                )
                issue_text = (
                    str(rr_issue_type or "reported")
                    .replace("_", " ")
                    .strip()
                )
                body = (
                    "Thank you for your return or replacement "
                    "request."
                    f"{order_reference} The current records suggest "
                    f"the request may be eligible for {resolution_text} "
                    f"review based on the reported {issue_text} issue, "
                    "but an authorized support supervisor must review "
                    "the order and policy before any return label, "
                    "replacement, or refund action occurs."
                )
            elif "outside_return_window" in rr_reason_codes:
                body = (
                    "Thank you for your return or replacement "
                    "request."
                    f"{order_reference} The available order records "
                    "show that the request falls outside the active "
                    "return window, so standard return or replacement "
                    "review is not available. No return label or "
                    "replacement has been issued."
                )
            elif "missing_affected_item" in rr_reason_codes:
                body = (
                    "Thank you for your return or replacement "
                    "request."
                    f"{order_reference} The order is verified, but the "
                    "specific affected item could not be matched "
                    "deterministically. An authorized support supervisor "
                    "must review the order before any return, "
                    "replacement, or refund action occurs."
                )
            else:
                body = (
                    "Thank you for your return or replacement "
                    "request."
                    f"{order_reference} The available evidence is "
                    "insufficient for an automatic return or "
                    "replacement recommendation. An authorized support "
                    "supervisor must review the order before any "
                    "return, replacement, or refund action occurs."
            )
            return_replacement_body = body

        if intent == "payment_issue":
            payment_decision = state.get("payment_issue_decision")
            payment_issue_type = str(
                state.get("payment_issue_type") or "unknown"
            )
            payment_action = state.get(
                "payment_recommended_action"
            )
            payment_expected_amount = state.get(
                "payment_expected_amount"
            )
            payment_reported_amount = state.get(
                "payment_reported_amount"
            )
            payment_currency = state.get("payment_currency")

            amount_detail = ""

            if payment_expected_amount is not None:
                currency_prefix = (
                    f"{payment_currency} "
                    if payment_currency
                    else ""
                )
                amount_detail = (
                    f" The verified order total is "
                    f"{currency_prefix}{payment_expected_amount}."
                )

            if payment_decision == "information_only":
                body = (
                    "Thank you for reporting the payment issue."
                    f"{order_reference} The current records suggest "
                    f"this is a {payment_issue_type.replace('_', ' ')} "
                    "status update rather than a payment mutation, "
                    "and an authorized support supervisor will review "
                    "the billing details before any action is taken."
                )
            elif payment_decision == "eligible_for_review":
                body = (
                    "Thank you for reporting the payment issue."
                    f"{order_reference} The current records suggest "
                    f"a {payment_issue_type.replace('_', ' ')} that "
                    "should be reviewed by an authorized support "
                    "supervisor before any payment action is taken."
                )
            elif payment_decision == "not_supported":
                body = (
                    "Thank you for reporting the payment issue."
                    f"{order_reference} The requested payment action "
                    "is not supported in an automated response, so "
                    "an authorized support supervisor will review "
                    "the request."
                )
            else:
                body = (
                    "Thank you for reporting the payment issue."
                    f"{order_reference} The available evidence is "
                    "insufficient for an automatic payment "
                    "recommendation, and an authorized support "
                    "supervisor must review the request."
                )

            if payment_reported_amount is not None:
                currency_prefix = (
                    f"{payment_currency} "
                    if payment_currency
                    else ""
                )
                body = (
                    f"{body} The amount mentioned in the request is "
                    f"{currency_prefix}{payment_reported_amount}."
                )

            if amount_detail:
                body = f"{body}{amount_detail}"

            if payment_action and payment_action != "manual_review":
                body = (
                    f"{body} Recommended next step: "
                    f"{payment_action.replace('_', ' ')}."
                )

            payment_issue_body = body

        templates = {
            "shipping_issue": (
                "I’m sorry your delivery has not arrived as expected."
                f"{order_reference}{attachment_note} I’ll review the "
                "available fulfillment and tracking details before "
                "confirming the next step."
            ),
            "technical_issue": (
                "Thanks for reporting the access or technical issue. "
                "I’ll review the account and system details before "
                "sharing the safest troubleshooting step."
            ),
            "product_question": (
                "Thank you for your product question. We have recorded "
                "the details and will verify the relevant product "
                "information before responding."
            ),
            "order_issue": (
                "Thank you for contacting us about your order."
                f"{order_reference}{attachment_note} I’ll review the "
                "available order details and guide you on the next step."
            ),
            "refund_request": (
                "Thank you for your refund request."
                f"{order_reference} The request has been prepared for "
                "review by an authorized support supervisor before any "
                "financial action is taken."
            ),
            "return_replacement_request": return_replacement_body,
            "cancellation_request": cancellation_body,
            "payment_issue": payment_issue_body,
            "complaint": (
                "Thank you for bringing this concern to our attention. "
                "I understand this is frustrating. I’ll review the "
                "available details and make sure the next response is "
                "handled carefully."
            ),
            "general_support": (
                "Thank you for contacting support. We have recorded your "
                "request and will review the available account and ticket "
                "context before providing the next steps."
            ),
        }

        body = templates.get(
            intent,
            templates["general_support"],
        )

        return body

    async def draft_response(
        self,
        state: AgentState,
    ) -> dict[str, Any]:
        async def deterministic_fallback() -> str:
            return await self._build_deterministic_draft(
                state
            )

        result = await self.drafting_service.generate(
            request=DraftRequest(
                ticket_number=str(
                    state.get("ticket_number", "")
                ),
                ticket_subject=str(
                    state.get("ticket_subject", "")
                ),
                ticket_category=str(
                    state.get("ticket_category", "")
                ),
                ticket_priority=str(
                    state.get("ticket_priority", "")
                ),
                customer_message=str(
                    state.get("triggering_message", "")
                ),
                intent=str(
                    state.get(
                        "intent",
                        "general_support",
                    )
                ),
                risk_level=str(
                    state.get("risk_level", "medium")
                ),
                requires_approval=bool(
                    state.get(
                        "requires_approval",
                        False,
                    )
                ),
                customer_context=dict(
                    state.get("customer_context") or {}
                ),
                order_context=list(
                    state.get("order_context") or []
                ),
                knowledge_context=list(
                    state.get("knowledge_context") or []
                ),
                has_verified_order=bool(
                    state.get(
                        "order_lookup_ownership_verified",
                        False,
                    )
                    and state.get("order_context")
                ),
                has_tracking_number=bool(
                    state.get(
                        "order_lookup_reference_type"
                    )
                    == "tracking_number"
                ),
                has_carrier_scan=bool(
                    state.get(
                        "has_carrier_scan",
                        False,
                    )
                ),
                latest_shipment_event=state.get(
                    "latest_shipment_event"
                ),
                cancellation_eligibility=state.get(
                    "cancellation_eligibility"
                ),
                return_replacement_eligibility=state.get(
                    "return_replacement_eligibility"
                ),
                payment_issue_analysis=state.get(
                    "payment_issue_analysis"
                ),
                payment_provider_review_required=bool(
                    state.get(
                        "payment_provider_review_required",
                        False,
                    )
                ),
                payment_expected_amount=state.get(
                    "payment_expected_amount"
                ),
                payment_reported_amount=state.get(
                    "payment_reported_amount"
                ),
                payment_currency=state.get("payment_currency"),
                has_delivery_estimate=False,
                has_refund_execution=False,
                has_cancellation_execution=False,
                has_return_replacement_execution=False,
            ),
            fallback_factory=deterministic_fallback,
        )

        return {
            "draft_response": result.content,
            "draft_provider": result.provider,
            "draft_model_name": result.model_name,
            "draft_prompt_version": (
                result.prompt_version
            ),
            "draft_used_fallback": (
                result.used_fallback
            ),
            "draft_latency_ms": result.latency_ms,
            "draft_fallback_reason": (
                result.fallback_reason
            ),
            "draft_validation_violations": list(
                result.validation_violations
            ),
            "draft_was_cleaned": result.was_cleaned,
        }


    async def decide_approval(
        self,
        state: AgentState,
    ) -> dict[str, Any]:
        domain_requires_approval = (
            self._domain_requires_approval(state)
        )

        requires_approval = (
            domain_requires_approval
            or bool(
                state.get(
                    "requires_human_handoff",
                    False,
                )
            )
        )

        if requires_approval:
            reasons = list(state.get("risk_reasons", []))

            escalation_explanation = state.get(
                "escalation_explanation"
            )

            if escalation_explanation:
                reasons.append(
                    f"Escalation routing: {escalation_explanation}"
                )

            approval_reason = " ".join(reasons)

            if not approval_reason:
                approval_reason = (
                    "The workflow requires supervisory approval."
                )
        else:
            approval_reason = None

        return {
            "requires_approval": requires_approval,
            "approval_reason": approval_reason,
        }

    async def persist_result(
        self,
        _: AgentState,
    ) -> dict[str, Any]:
        return {
            "workflow_result_ready": True,
        }
