from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from app.core.specialties import INTENT_TO_SPECIALTY_MAPPING

HandoffType = Literal[
    "no_handoff",
    "standard_handoff",
    "priority_handoff",
    "urgent_handoff",
    "supervisor_handoff",
]

EscalationQueue = str

EscalationPriority = Literal[
    "low",
    "normal",
    "high",
    "urgent",
]

EscalationPriority = Literal[
    "low",
    "normal",
    "high",
    "urgent",
]


@dataclass(frozen=True)
class EscalationRoutingResult:
    handoff_type: HandoffType
    queue: EscalationQueue
    priority: EscalationPriority
    reason_codes: tuple[str, ...]
    explanation: str
    requires_human: bool
    requires_supervisor: bool
    sla_minutes: int | None
    due_at: datetime | None
    breached: bool
    required_human_specialty: str | None = None
    minimum_skill_level: str = "standard"
    sensitive_case: bool = False
    certification_required: bool = False

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["reason_codes"] = list(self.reason_codes)
        result["due_at"] = (
            self.due_at.isoformat()
            if self.due_at is not None
            else None
        )
        return result


class EscalationRoutingService:
    SLA_BY_HANDOFF: dict[HandoffType, int | None] = {
        "no_handoff": None,
        "standard_handoff": 240,
        "priority_handoff": 120,
        "urgent_handoff": 15,
        "supervisor_handoff": 60,
    }

    PAYMENT_PENDING_ESCALATION_MINUTES = 120

    ROUTING_REASON_CODES = {
        "missing_verified_order",
        "missing_refund_policy",
        "missing_cancellation_policy",
        "missing_return_policy",
        "missing_payment_policy",
        "payment_evidence_incomplete",
        "policy_not_machine_readable",
        "payment_policy_not_machine_readable",
        "transaction_history_unavailable",
        "incomplete_evidence",
        "escalation_input_incomplete",
    }

    @staticmethod
    def _normalize_datetime(
        value: datetime | str | None,
    ) -> datetime | None:
        if value is None:
            return None

        if isinstance(value, datetime):
            parsed = value
        else:
            try:
                parsed = datetime.fromisoformat(
                    value.replace("Z", "+00:00")
                )
            except ValueError:
                return None

        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)

        return parsed.astimezone(UTC)

    @staticmethod
    def _unique_reason_codes(
        *groups: tuple[str, ...],
    ) -> tuple[str, ...]:
        seen: set[str] = set()
        ordered: list[str] = []

        for group in groups:
            for code in group:
                normalized = str(code).strip()

                if not normalized or normalized in seen:
                    continue

                seen.add(normalized)
                ordered.append(normalized)

        return tuple(ordered)

    @classmethod
    def _make_result(
        cls,
        *,
        handoff_type: HandoffType,
        queue: EscalationQueue,
        priority: EscalationPriority,
        reason_codes: tuple[str, ...],
        explanation: str,
        requires_human: bool,
        requires_supervisor: bool,
        ticket_created_at: datetime | str | None,
        evaluated_at: datetime | None,
    ) -> EscalationRoutingResult:
        sla_minutes = cls.SLA_BY_HANDOFF[handoff_type]
        
        required_human_specialty = queue if queue != "supervisor_review" else None
        sensitive_case = queue in {"fraud_review", "payment_risk"}
        minimum_skill_level = "senior" if sensitive_case else "standard"
        certification_required = False

        created_at = cls._normalize_datetime(ticket_created_at)
        evaluated = evaluated_at or datetime.now(UTC)

        if evaluated.tzinfo is None:
            evaluated = evaluated.replace(tzinfo=UTC)
        else:
            evaluated = evaluated.astimezone(UTC)

        due_at = None
        breached = False

        if handoff_type != "no_handoff":
            if created_at is None:
                reason_codes = cls._unique_reason_codes(
                    reason_codes,
                    ("missing_ticket_timestamp",),
                )
            elif sla_minutes is not None:
                due_at = created_at + timedelta(
                    minutes=sla_minutes,
                )
                breached = evaluated > due_at

        return EscalationRoutingResult(
            handoff_type=handoff_type,
            queue=queue,
            priority=priority,
            reason_codes=reason_codes,
            explanation=explanation,
            requires_human=requires_human,
            requires_supervisor=requires_supervisor,
            required_human_specialty=required_human_specialty,
            minimum_skill_level=minimum_skill_level,
            sensitive_case=sensitive_case,
            certification_required=certification_required,
            sla_minutes=sla_minutes if handoff_type != "no_handoff" else None,
            due_at=due_at,
            breached=breached,
        )

    @staticmethod
    def _reason_codes_from_dict(
        value: dict[str, Any] | None,
    ) -> tuple[str, ...]:
        if not value:
            return ()

        codes = value.get("reason_codes") or value.get(
            "reason_codes",
            [],
        )

        return tuple(str(code) for code in codes)

    @staticmethod
    def _analysis_lookup(
        value: dict[str, Any] | None,
        key: str,
        default: Any = None,
    ) -> Any:
        if not value:
            return default

        return value.get(key, default)

    def evaluate(
        self,
        *,
        intent: str,
        risk_level: str,
        requires_approval: bool,
        approval_status: str | None,
        ticket_priority: str | None,
        ticket_created_at: datetime | str | None,
        evaluated_at: datetime | None = None,
        refund_eligibility: dict[str, Any] | None = None,
        cancellation_eligibility: dict[str, Any] | None = None,
        return_replacement_eligibility: dict[str, Any] | None = None,
        payment_issue_analysis: dict[str, Any] | None = None,
        order_context: list[dict[str, Any]] | None = None,
        triggering_message: str | None = None,
    ) -> EscalationRoutingResult:
        _ = approval_status
        _ = triggering_message

        order_context = order_context or []
        ticket_priority = (ticket_priority or "normal").lower()
        risk_level = (risk_level or "low").lower()
        intent = (intent or "general_support").lower()
        ticket_created_at_dt = self._normalize_datetime(
            ticket_created_at
        )
        evaluated_at_dt = evaluated_at or datetime.now(UTC)

        if evaluated_at_dt.tzinfo is None:
            evaluated_at_dt = evaluated_at_dt.replace(tzinfo=UTC)
        else:
            evaluated_at_dt = evaluated_at_dt.astimezone(UTC)

        refund_decision = str(
            self._analysis_lookup(refund_eligibility, "decision", "")
        ).lower()
        cancellation_decision = str(
            self._analysis_lookup(
                cancellation_eligibility,
                "decision",
                "",
            )
        ).lower()
        rr_decision = str(
            self._analysis_lookup(
                return_replacement_eligibility,
                "decision",
                "",
            )
        ).lower()
        payment_issue_type = str(
            self._analysis_lookup(
                payment_issue_analysis,
                "issue_type",
                "",
            )
        ).lower()
        payment_decision = str(
            self._analysis_lookup(
                payment_issue_analysis,
                "decision",
                "",
            )
        ).lower()
        payment_provider_review_required = bool(
            self._analysis_lookup(
                payment_issue_analysis,
                "payment_provider_review_required",
                self._analysis_lookup(
                    payment_issue_analysis,
                    "provider_review_required",
                    False,
                ),
            )
        )
        payment_requires_supervisor = bool(
            self._analysis_lookup(
                payment_issue_analysis,
                "requires_supervisor",
                self._analysis_lookup(
                    payment_issue_analysis,
                    "requires_supervisor_review",
                    False,
                ),
            )
        )

        combined_reason_codes = self._unique_reason_codes(
            self._reason_codes_from_dict(refund_eligibility),
            self._reason_codes_from_dict(cancellation_eligibility),
            self._reason_codes_from_dict(return_replacement_eligibility),
            self._reason_codes_from_dict(payment_issue_analysis),
        )

        def with_ticket_priority(
            result: EscalationRoutingResult,
        ) -> EscalationRoutingResult:
            if not result.requires_human:
                return result

            reason_codes = result.reason_codes
            priority = result.priority
            handoff_type = result.handoff_type
            sla_minutes = result.sla_minutes
            due_at = result.due_at
            breached = result.breached

            if ticket_priority == "high":
                if handoff_type == "standard_handoff":
                    handoff_type = "priority_handoff"
                    priority = "high"
                    sla_minutes = 120
                    reason_codes = self._unique_reason_codes(
                        reason_codes,
                        ("high_ticket_priority",),
                    )
                elif priority in {"low", "normal"}:
                    priority = "high"
                    reason_codes = self._unique_reason_codes(
                        reason_codes,
                        ("high_ticket_priority",),
                    )

            if ticket_priority == "urgent":
                priority = "urgent"
                reason_codes = self._unique_reason_codes(
                    reason_codes,
                    ("urgent_ticket_priority",),
                )
                if sla_minutes is not None:
                    sla_minutes = min(sla_minutes, 60)

            if sla_minutes is None:
                due_at = None
                breached = False
            else:
                created_at = self._normalize_datetime(ticket_created_at)
                if created_at is None:
                    reason_codes = self._unique_reason_codes(
                        reason_codes,
                        ("missing_ticket_timestamp",),
                    )
                    due_at = None
                    breached = False
                else:
                    due_at = created_at + timedelta(minutes=sla_minutes)
                    current = evaluated_at or datetime.now(UTC)
                    if current.tzinfo is None:
                        current = current.replace(tzinfo=UTC)
                    else:
                        current = current.astimezone(UTC)
                    breached = current > due_at

            return EscalationRoutingResult(
                handoff_type=handoff_type,
                queue=result.queue,
                priority=priority,
                reason_codes=reason_codes,
                explanation=result.explanation,
                requires_human=result.requires_human,
                requires_supervisor=result.requires_supervisor,
                sla_minutes=sla_minutes,
                due_at=due_at,
                breached=breached,
            )

        # Payment issue rules have the highest precedence because they
        # drive risk routing and queue choice most explicitly.
        if intent == "payment_issue" and payment_issue_type == "unauthorized_charge":
            result = self._make_result(
                handoff_type="urgent_handoff",
                queue="fraud_review",
                priority="urgent",
                reason_codes=self._unique_reason_codes(
                    combined_reason_codes,
                    (
                        "unauthorized_charge_claim",
                        "fraud_review_required",
                    ),
                ),
                explanation=(
                    "The customer reported an unauthorized charge "
                    "claim that requires rapid fraud review."
                ),
                requires_human=True,
                requires_supervisor=True,
                ticket_created_at=ticket_created_at,
                evaluated_at=evaluated_at,
            )
            return result

        if intent == "payment_issue" and payment_issue_type == "duplicate_charge":
            if payment_requires_supervisor:
                result = self._make_result(
                    handoff_type="supervisor_handoff",
                    queue="supervisor_review",
                    priority="high",
                    reason_codes=self._unique_reason_codes(
                        combined_reason_codes,
                        (
                            "duplicate_charge_review",
                            "supervisor_review_required",
                        ),
                    ),
                    explanation=(
                        "The customer reported a duplicate charge "
                        "that has been escalated for supervisor review."
                    ),
                    requires_human=True,
                    requires_supervisor=True,
                    ticket_created_at=ticket_created_at,
                    evaluated_at=evaluated_at,
                )
            else:
                result = self._make_result(
                    handoff_type="priority_handoff",
                    queue="payment_risk",
                    priority="high",
                    reason_codes=self._unique_reason_codes(
                        combined_reason_codes,
                        ("duplicate_charge_review",),
                    ),
                    explanation=(
                        "The customer reported a duplicate charge "
                        "that should be reviewed by the payment risk team."
                    ),
                    requires_human=True,
                    requires_supervisor=False,
                    ticket_created_at=ticket_created_at,
                    evaluated_at=evaluated_at,
                )
            return with_ticket_priority(result)

        if intent == "payment_issue" and payment_issue_type == "charged_after_cancellation":
            result = self._make_result(
                handoff_type="priority_handoff",
                queue="payment_risk",
                priority="high",
                reason_codes=self._unique_reason_codes(
                    combined_reason_codes,
                    ("cancelled_order_charge_review",),
                ),
                explanation=(
                    "The customer reported a charge after cancellation "
                    "that requires payment risk review."
                ),
                requires_human=True,
                requires_supervisor=True,
                ticket_created_at=ticket_created_at,
                evaluated_at=evaluated_at,
            )
            return with_ticket_priority(result)

        if intent == "payment_issue" and payment_issue_type == "incorrect_amount":
            result = self._make_result(
                handoff_type="priority_handoff",
                queue="billing_support",
                priority="high",
                reason_codes=self._unique_reason_codes(
                    combined_reason_codes,
                    ("incorrect_amount_review",),
                ),
                explanation=(
                    "The customer reported an incorrect payment amount "
                    "that should be reviewed by billing support."
                ),
                requires_human=True,
                requires_supervisor=False,
                ticket_created_at=ticket_created_at,
                evaluated_at=evaluated_at,
            )
            return with_ticket_priority(result)

        if intent == "payment_issue" and payment_issue_type == "payment_failed" and payment_provider_review_required:
            result = self._make_result(
                handoff_type="priority_handoff",
                queue="payment_risk",
                priority="high",
                reason_codes=self._unique_reason_codes(
                    combined_reason_codes,
                    ("payment_failure_review",),
                ),
                explanation=(
                    "The failed payment requires payment risk review."
                ),
                requires_human=True,
                requires_supervisor=False,
                ticket_created_at=ticket_created_at,
                evaluated_at=evaluated_at,
            )
            return with_ticket_priority(result)

        if intent == "payment_issue" and payment_issue_type == "declined_payment" and not requires_approval:
            result = self._make_result(
                handoff_type="no_handoff",
                queue="billing_support",
                priority="normal",
                reason_codes=self._unique_reason_codes(
                    combined_reason_codes,
                    ("declined_payment_information_only",),
                ),
                explanation=(
                    "The declined payment is information only and does "
                    "not require a human handoff."
                ),
                requires_human=False,
                requires_supervisor=False,
                ticket_created_at=ticket_created_at,
                evaluated_at=evaluated_at,
            )
            return result

        if intent == "payment_issue" and payment_issue_type == "payment_pending" and payment_decision == "information_only" and not payment_provider_review_required:
            if (
                ticket_created_at_dt is not None
                and evaluated_at_dt
                - ticket_created_at_dt
                > timedelta(
                    minutes=self.PAYMENT_PENDING_ESCALATION_MINUTES
                )
            ):
                result = self._make_result(
                    handoff_type="priority_handoff",
                    queue="billing_support",
                    priority="high",
                    reason_codes=self._unique_reason_codes(
                        combined_reason_codes,
                        ("payment_pending_beyond_threshold",),
                    ),
                    explanation=(
                        "The pending payment has remained unresolved "
                        "beyond the escalation threshold and should "
                        "be reviewed by billing support."
                    ),
                    requires_human=True,
                    requires_supervisor=False,
                    ticket_created_at=ticket_created_at,
                    evaluated_at=evaluated_at,
                )
                return with_ticket_priority(result)

            result = self._make_result(
                handoff_type="no_handoff",
                queue="billing_support",
                priority="normal",
                reason_codes=self._unique_reason_codes(
                    combined_reason_codes,
                    ("payment_pending_information_only",),
                ),
                explanation=(
                    "The pending payment is an information-only status "
                    "and does not require a human handoff."
                ),
                requires_human=False,
                requires_supervisor=False,
                ticket_created_at=ticket_created_at,
                evaluated_at=evaluated_at,
            )
            return result

        if intent == "refund_request":
            if refund_decision == "eligible":
                result = self._make_result(
                    handoff_type="standard_handoff",
                    queue="refund_review",
                    priority="normal",
                    reason_codes=self._unique_reason_codes(
                        combined_reason_codes,
                        ("eligible_refund_review",),
                    ),
                    explanation=(
                        "The refund request is eligible for normal "
                        "refund review."
                    ),
                    requires_human=True,
                    requires_supervisor=False,
                    ticket_created_at=ticket_created_at,
                    evaluated_at=evaluated_at,
                )
                return with_ticket_priority(result)

            if refund_decision == "not_eligible":
                result = self._make_result(
                    handoff_type="standard_handoff",
                    queue="refund_review",
                    priority="normal",
                    reason_codes=self._unique_reason_codes(
                        combined_reason_codes,
                        ("refund_denial_review",),
                    ),
                    explanation=(
                        "The refund request should be reviewed by the "
                        "refund team before the denial is communicated."
                    ),
                    requires_human=True,
                    requires_supervisor=False,
                    ticket_created_at=ticket_created_at,
                    evaluated_at=evaluated_at,
                )
                return with_ticket_priority(result)

            if refund_decision == "manual_review":
                return self._make_result(
                    handoff_type="supervisor_handoff",
                    queue="supervisor_review",
                    priority="high",
                    reason_codes=self._unique_reason_codes(
                        combined_reason_codes,
                        ("refund_manual_review",),
                    ),
                    explanation=(
                        "The refund request needs supervisor review."
                    ),
                    requires_human=True,
                    requires_supervisor=True,
                    ticket_created_at=ticket_created_at,
                    evaluated_at=evaluated_at,
                )

        if intent == "cancellation_request":
            if cancellation_decision in {"eligible", "not_eligible"}:
                result = self._make_result(
                    handoff_type="standard_handoff",
                    queue="general_support",
                    priority="normal",
                    reason_codes=self._unique_reason_codes(
                        combined_reason_codes,
                        (
                            "cancellation_review",
                            "cancellation_decision_" + cancellation_decision,
                        ),
                    ),
                    explanation=(
                        "The cancellation request should be reviewed by "
                        "general support."
                    ),
                    requires_human=True,
                    requires_supervisor=False,
                    ticket_created_at=ticket_created_at,
                    evaluated_at=evaluated_at,
                )
                return with_ticket_priority(result)

            if cancellation_decision == "manual_review":
                return self._make_result(
                    handoff_type="supervisor_handoff",
                    queue="supervisor_review",
                    priority="high",
                    reason_codes=self._unique_reason_codes(
                        combined_reason_codes,
                        ("cancellation_manual_review",),
                    ),
                    explanation=(
                        "The cancellation request requires supervisor "
                        "review."
                    ),
                    requires_human=True,
                    requires_supervisor=True,
                    ticket_created_at=ticket_created_at,
                    evaluated_at=evaluated_at,
                )

        if intent == "return_replacement_request":
            if rr_decision == "eligible":
                result = self._make_result(
                    handoff_type="standard_handoff",
                    queue="returns_team",
                    priority="normal",
                    reason_codes=self._unique_reason_codes(
                        combined_reason_codes,
                        ("return_replacement_review",),
                    ),
                    explanation=(
                        "The return or replacement request should be "
                        "reviewed by the returns team."
                    ),
                    requires_human=True,
                    requires_supervisor=False,
                    ticket_created_at=ticket_created_at,
                    evaluated_at=evaluated_at,
                )
                return with_ticket_priority(result)

            if rr_decision == "manual_review":
                return self._make_result(
                    handoff_type="supervisor_handoff",
                    queue="supervisor_review",
                    priority="high",
                    reason_codes=self._unique_reason_codes(
                        combined_reason_codes,
                        ("return_replacement_manual_review",),
                    ),
                    explanation=(
                        "The return or replacement request requires "
                        "supervisor review."
                    ),
                    requires_human=True,
                    requires_supervisor=True,
                    ticket_created_at=ticket_created_at,
                    evaluated_at=evaluated_at,
                )

        if intent == "shipping_issue":
            latest_event = (
                order_context[0].get("latest_shipment_event")
                if order_context
                else None
            )
            has_carrier_scan = bool(
                order_context[0].get(
                    "has_carrier_scan",
                    False,
                )
                if order_context
                else False
            )

            # Explicit urgency takes precedence over informational
            # handling.
            if (
                ticket_priority == "urgent"
                or risk_level == "critical"
            ):
                result = self._make_result(
                    handoff_type="priority_handoff",
                    queue="shipping_support",
                    priority="high",
                    reason_codes=self._unique_reason_codes(
                        combined_reason_codes,
                        ("urgent_shipping_risk",),
                    ),
                    explanation=(
                        "The shipping issue should be prioritized "
                        "by shipping support."
                    ),
                    requires_human=True,
                    requires_supervisor=False,
                    ticket_created_at=ticket_created_at,
                    evaluated_at=evaluated_at,
                )
                return with_ticket_priority(result)

            # Verified shipment evidence can be returned as an
            # information-only response.
            if latest_event is not None or has_carrier_scan:
                return self._make_result(
                    handoff_type="no_handoff",
                    queue="shipping_support",
                    priority="normal",
                    reason_codes=self._unique_reason_codes(
                        combined_reason_codes,
                        ("automated_information_path",),
                    ),
                    explanation=(
                        "The verified shipping information can be "
                        "provided without human escalation."
                    ),
                    requires_human=False,
                    requires_supervisor=False,
                    ticket_created_at=ticket_created_at,
                    evaluated_at=evaluated_at,
                )

            # Ordinary low-to-medium shipping inquiries remain
            # information-only unless another deterministic domain
            # rule requires approval.
            if (
                not requires_approval
                and risk_level
                in {"low", "normal", "medium"}
            ):
                return self._make_result(
                    handoff_type="no_handoff",
                    queue="shipping_support",
                    priority="normal",
                    reason_codes=self._unique_reason_codes(
                        combined_reason_codes,
                        ("automated_information_path",),
                    ),
                    explanation=(
                        "The shipping inquiry can remain an "
                        "information-only workflow."
                    ),
                    requires_human=False,
                    requires_supervisor=False,
                    ticket_created_at=ticket_created_at,
                    evaluated_at=evaluated_at,
                )

            result = self._make_result(
                handoff_type="standard_handoff",
                queue="shipping_support",
                priority="normal",
                reason_codes=self._unique_reason_codes(
                    combined_reason_codes,
                    ("shipping_review",),
                ),
                explanation=(
                    "The shipping issue should be reviewed by "
                    "shipping support."
                ),
                requires_human=True,
                requires_supervisor=False,
                ticket_created_at=ticket_created_at,
                evaluated_at=evaluated_at,
            )
            return with_ticket_priority(result)

        if (
            requires_approval
            and risk_level == "high"
        ):
            return self._make_result(
                handoff_type="priority_handoff",
                queue="supervisor_review",
                priority="high",
                reason_codes=self._unique_reason_codes(
                    combined_reason_codes,
                    ("unmapped_high_risk_case",),
                ),
                explanation=(
                    "The high-risk case does not match a more specific "
                    "routing rule and requires supervisor review."
                ),
                requires_human=True,
                requires_supervisor=True,
                ticket_created_at=ticket_created_at,
                evaluated_at=evaluated_at,
            )

        if not requires_approval and risk_level in {"low", "normal"}:
            if intent == "shipping_issue":
                return self._make_result(
                    handoff_type="no_handoff",
                    queue="shipping_support",
                    priority="normal",
                    reason_codes=self._unique_reason_codes(
                        combined_reason_codes,
                        ("automated_information_path",),
                    ),
                    explanation=(
                        "The shipping case can remain information only."
                    ),
                    requires_human=False,
                    requires_supervisor=False,
                    ticket_created_at=ticket_created_at,
                    evaluated_at=evaluated_at,
                )

            if intent == "payment_issue":
                return self._make_result(
                    handoff_type="no_handoff",
                    queue="billing_support",
                    priority="normal",
                    reason_codes=self._unique_reason_codes(
                        combined_reason_codes,
                        ("automated_information_path",),
                    ),
                    explanation=(
                        "The payment case can remain information only."
                    ),
                    requires_human=False,
                    requires_supervisor=False,
                    ticket_created_at=ticket_created_at,
                    evaluated_at=evaluated_at,
                )

            return self._make_result(
                handoff_type="no_handoff",
                queue=INTENT_TO_SPECIALTY_MAPPING.get(intent, "general_support"),
                priority="normal",
                reason_codes=self._unique_reason_codes(
                    combined_reason_codes,
                    ("automated_information_path",),
                ),
                explanation=(
                    "The case can remain information only."
                ),
                requires_human=False,
                requires_supervisor=False,
                ticket_created_at=ticket_created_at,
                evaluated_at=evaluated_at,
            )

        if requires_approval or risk_level in {"high", "critical"}:
            if any(
                code in self.ROUTING_REASON_CODES
                for code in combined_reason_codes
            ):
                return self._make_result(
                    handoff_type="supervisor_handoff",
                    queue="supervisor_review",
                    priority="high",
                    reason_codes=self._unique_reason_codes(
                        combined_reason_codes,
                        ("incomplete_evidence",),
                    ),
                    explanation=(
                        "The case has incomplete evidence and needs "
                        "supervisor review."
                    ),
                    requires_human=True,
                    requires_supervisor=True,
                    ticket_created_at=ticket_created_at,
                    evaluated_at=evaluated_at,
                )

            return self._make_result(
                handoff_type="priority_handoff",
                queue="supervisor_review",
                priority="high",
                reason_codes=self._unique_reason_codes(
                    combined_reason_codes,
                    ("unmapped_high_risk_case",),
                ),
                explanation=(
                    "The case is high risk and requires supervisor review."
                ),
                requires_human=True,
                requires_supervisor=True,
                ticket_created_at=ticket_created_at,
                evaluated_at=evaluated_at,
            )

        return self._make_result(
            handoff_type="supervisor_handoff",
            queue="supervisor_review",
            priority="high",
            reason_codes=self._unique_reason_codes(
                combined_reason_codes,
                ("escalation_input_incomplete",),
            ),
            explanation=(
                "The routing inputs are incomplete and require "
                "supervisor review."
            ),
            requires_human=True,
            requires_supervisor=True,
            ticket_created_at=ticket_created_at,
            evaluated_at=evaluated_at,
        )
