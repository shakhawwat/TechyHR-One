import re
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Literal


PaymentIssueDecision = Literal[
    "information_only",
    "eligible_for_review",
    "not_supported",
    "manual_review",
]


PaymentIssueType = Literal[
    "duplicate_charge",
    "payment_failed",
    "payment_pending",
    "incorrect_amount",
    "unauthorized_charge",
    "refund_delay",
    "charged_after_cancellation",
    "declined_payment",
    "unknown",
]


@dataclass(frozen=True)
class PaymentIssueAnalysisResult:
    decision: PaymentIssueDecision
    issue_type: PaymentIssueType
    reason_codes: tuple[str, ...]
    explanation: str
    order_verified: bool
    payment_provider_review_required: bool
    payment_currency: str | None = None
    payment_expected_amount: Decimal | None = None
    payment_reported_amount: Decimal | None = None
    payment_recommended_action: str = "manual_review"

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)

        result["reason_codes"] = list(self.reason_codes)
        result["payment_expected_amount"] = (
            str(self.payment_expected_amount)
            if self.payment_expected_amount is not None
            else None
        )
        result["payment_reported_amount"] = (
            str(self.payment_reported_amount)
            if self.payment_reported_amount is not None
            else None
        )

        return result


class PaymentIssueAnalysisService:
    PAYMENT_AMOUNT_PATTERN = re.compile(
        r"(?:USD|US\$|\$)\s*(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)",
        flags=re.IGNORECASE,
    )
    PAYMENT_AMOUNT_FALLBACK_PATTERN = re.compile(
        r"\b(\d{1,3}(?:,\d{3})*(?:\.\d{2}))\b",
        flags=re.IGNORECASE,
    )

    ISSUE_PATTERNS: tuple[
        tuple[PaymentIssueType, tuple[str, ...]],
        ...,
    ] = (
        (
            "duplicate_charge",
            (
                r"\bduplicate charge\b",
                r"\bcharged twice\b",
                r"\bdouble charged\b",
                r"\bdouble charge\b",
                r"\bduplicate transaction\b",
                r"\bsame charge twice\b",
            ),
        ),
        (
            "unauthorized_charge",
            (
                r"\bunauthorized charge\b",
                r"\bfraudulent charge\b",
                r"\bunknown charge\b",
                r"\bcard (?:was )?not authorized\b",
                r"\bnot authorized\b",
                r"\bdid not authorize\b",
                r"\bdon['\"]?t recognize (?:the )?charge\b",
                r"\bno authorization\b",
            ),
        ),
        (
            "charged_after_cancellation",
            (
                r"\bcharged after cancellation\b",
                r"\bcharged after cancel(?:ling|lation)?\b",
                r"\bcancelled but charged\b",
                r"\bcanceled but charged\b",
                r"\bcharge.*after (?:the )?order was cancelled\b",
            ),
        ),
        (
            "refund_delay",
            (
                r"\brefund delay\b",
                r"\brefund not received\b",
                r"\bstill waiting for (?:my )?refund\b",
                r"\brefund pending\b",
                r"\brefund taking too long\b",
                r"\brefund has not arrived\b",
            ),
        ),
        (
            "incorrect_amount",
            (
                r"\bincorrect amount\b",
                r"\bwrong amount\b",
                r"\bovercharged\b",
                r"\bundercharged\b",
                r"\bcharged extra\b",
                r"\bbilling mismatch\b",
                r"\bamount does not match\b",
                r"\bamount doesn't match\b",
            ),
        ),
        (
            "payment_pending",
            (
                r"\bpayment pending\b",
                r"\bpending payment\b",
                r"\bawaiting capture\b",
                r"\bnot captured\b",
                r"\bstill processing\b",
                r"\bauthorization pending\b",
            ),
        ),
        (
            "payment_failed",
            (
                r"\bpayment failed\b",
                r"\bpayment error\b",
                r"\btransaction failed\b",
                r"\bcould not process payment\b",
                r"\bprocessing error\b",
            ),
        ),
        (
            "declined_payment",
            (
                r"\bpayment declined\b",
                r"\bcard declined\b",
                r"\bdeclined payment\b",
                r"\bpayment rejected\b",
            ),
        ),
    )

    NOT_SUPPORTED_PATTERNS = (
        r"\bchargeback\b",
        r"\bfile a dispute\b",
        r"\bopen(?:ed)? a dispute\b",
        r"\breverse(?:d)? (?:the )?(?:charge|payment)\b",
        r"\bcontact(?:ed)? (?:the )?(?:bank|card issuer|payment provider|processor)\b",
    )

    @staticmethod
    def _policy_text(
        knowledge_context: list[dict[str, Any]],
    ) -> str:
        return "\n".join(
            str(item.get("content", ""))
            for item in knowledge_context
            if item.get("content")
        )

    @staticmethod
    def _parse_amount(
        value: object,
    ) -> Decimal | None:
        try:
            return Decimal(str(value)).quantize(
                Decimal("0.01"),
            )
        except (
            InvalidOperation,
            TypeError,
            ValueError,
        ):
            return None

    @classmethod
    def _extract_amount_from_text(
        cls,
        text: str,
    ) -> Decimal | None:
        match = cls.PAYMENT_AMOUNT_PATTERN.search(text)

        if match is None:
            match = cls.PAYMENT_AMOUNT_FALLBACK_PATTERN.search(text)

        if match is None:
            return None

        return cls._parse_amount(match.group(1).replace(",", ""))

    @classmethod
    def _detect_issue_type(
        cls,
        text: str,
    ) -> tuple[PaymentIssueType, tuple[str, ...]]:
        lowered = text.lower()

        for issue_type, patterns in cls.ISSUE_PATTERNS:
            for pattern in patterns:
                if re.search(pattern, lowered, flags=re.IGNORECASE):
                    return issue_type, (f"matched:{issue_type}",)

        if any(
            re.search(pattern, lowered, flags=re.IGNORECASE)
            for pattern in cls.NOT_SUPPORTED_PATTERNS
        ):
            return "unknown", ("unsupported_request",)

        return "unknown", ("unclassified_payment_issue",)

    @staticmethod
    def _determine_recommended_action(
        issue_type: PaymentIssueType,
        decision: PaymentIssueDecision,
    ) -> str:
        if decision == "not_supported":
            return "explain_support_limitations"

        if issue_type == "duplicate_charge":
            return "review_duplicate_charge"
        if issue_type == "unauthorized_charge":
            return "review_unauthorized_charge"
        if issue_type == "charged_after_cancellation":
            return "review_post_cancellation_charge"
        if issue_type == "refund_delay":
            return "review_refund_timeline"
        if issue_type == "incorrect_amount":
            return "review_billing_amount"
        if issue_type == "payment_pending":
            return "explain_pending_payment"
        if issue_type == "payment_failed":
            return "explain_payment_failure"
        if issue_type == "declined_payment":
            return "explain_declined_payment"

        return "manual_review"

    def evaluate(
        self,
        *,
        order_context: list[dict[str, Any]],
        knowledge_context: list[dict[str, Any]],
        ownership_verified: bool,
        customer_message: str,
        ticket_subject: str,
        ticket_summary: str | None,
        evaluated_at: datetime | None = None,
    ) -> PaymentIssueAnalysisResult:
        _ = evaluated_at or datetime.now(UTC)

        combined_text = " ".join(
            [
                ticket_subject,
                ticket_summary or "",
                customer_message,
            ]
        )

        issue_type, reason_codes = self._detect_issue_type(
            combined_text
        )

        order_verified = bool(
            ownership_verified and order_context
        )
        currency = None
        expected_amount = None
        reported_amount = self._extract_amount_from_text(
            combined_text
        )

        if order_verified:
            order = order_context[0]
            currency = (
                str(order.get("currency") or "").upper()
                or None
            )
            expected_amount = self._parse_amount(
                order.get("total_amount")
            )

        unsupported_request = "unsupported_request" in reason_codes

        if unsupported_request:
            return PaymentIssueAnalysisResult(
                decision="not_supported",
                issue_type="unknown",
                reason_codes=(
                    "unsupported_payment_request",
                ),
                explanation=(
                    "The request asks for a payment action that "
                    "support should not execute directly."
                ),
                order_verified=order_verified,
                payment_provider_review_required=False,
                payment_currency=currency,
                payment_expected_amount=expected_amount,
                payment_reported_amount=reported_amount,
                payment_recommended_action=(
                    "explain_support_limitations"
                ),
            )

        if issue_type in {
            "payment_pending",
            "payment_failed",
            "declined_payment",
        }:
            decision = "information_only"
            provider_review_required = False
            explanation = (
                "The payment status indicates a processing or "
                "authorization update rather than a payment action."
            )
        elif issue_type in {
            "duplicate_charge",
            "unauthorized_charge",
            "incorrect_amount",
            "refund_delay",
            "charged_after_cancellation",
        }:
            if not order_verified:
                return PaymentIssueAnalysisResult(
                    decision="manual_review",
                    issue_type=issue_type,
                    reason_codes=reason_codes
                    + ("missing_verified_order",),
                    explanation=(
                        "The customer reported a billing discrepancy, "
                        "but the order could not be verified."
                    ),
                    order_verified=False,
                    payment_provider_review_required=True,
                    payment_currency=currency,
                    payment_expected_amount=expected_amount,
                    payment_reported_amount=reported_amount,
                    payment_recommended_action=(
                        self._determine_recommended_action(
                            issue_type,
                            "manual_review",
                        )
                    ),
                )

            decision = "eligible_for_review"
            provider_review_required = True
            explanation = (
                "The payment issue is a verified billing discrepancy "
                "that should be reviewed by support."
            )
        else:
            if order_verified:
                decision = "manual_review"
                provider_review_required = True
                explanation = (
                    "The payment issue could not be classified "
                    "deterministically and needs manual review."
                )
            else:
                decision = "not_supported"
                provider_review_required = False
                explanation = (
                    "The payment issue is not supported without a "
                    "verified customer-owned order."
                )

        recommended_action = self._determine_recommended_action(
            issue_type,
            decision,
        )

        if order_verified and issue_type == "refund_delay":
            reason_codes = reason_codes + ("refund_follow_up_required",)

        return PaymentIssueAnalysisResult(
            decision=decision,
            issue_type=issue_type,
            reason_codes=reason_codes,
            explanation=explanation,
            order_verified=order_verified,
            payment_provider_review_required=provider_review_required,
            payment_currency=currency,
            payment_expected_amount=expected_amount,
            payment_reported_amount=reported_amount,
            payment_recommended_action=recommended_action,
        )
