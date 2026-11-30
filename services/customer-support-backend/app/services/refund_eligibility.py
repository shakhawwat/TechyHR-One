import re
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Literal


RefundDecision = Literal[
    "eligible",
    "not_eligible",
    "manual_review",
]


@dataclass(frozen=True)
class RefundEligibilityResult:
    decision: RefundDecision
    recommended_amount: Decimal | None
    currency: str | None
    reason_codes: tuple[str, ...]
    explanation: str
    order_verified: bool
    policy_verified: bool
    requires_approval: bool = True

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)

        result["recommended_amount"] = (
            str(self.recommended_amount)
            if self.recommended_amount is not None
            else None
        )
        result["reason_codes"] = list(
            self.reason_codes
        )

        return result


class RefundEligibilityService:
    REFUND_WINDOW_PATTERN = re.compile(
        r"\bwithin\s+(\d{1,3})\s+days?\b",
        flags=re.IGNORECASE,
    )

    @staticmethod
    def _manual_review(
        *,
        reason_codes: tuple[str, ...],
        explanation: str,
        currency: str | None = None,
        order_verified: bool = False,
        policy_verified: bool = False,
    ) -> RefundEligibilityResult:
        return RefundEligibilityResult(
            decision="manual_review",
            recommended_amount=None,
            currency=currency,
            reason_codes=reason_codes,
            explanation=explanation,
            order_verified=order_verified,
            policy_verified=policy_verified,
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
    def _parse_datetime(
        value: object,
    ) -> datetime | None:
        if not value:
            return None

        try:
            parsed = datetime.fromisoformat(
                str(value).replace("Z", "+00:00")
            )
        except ValueError:
            return None

        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)

        return parsed.astimezone(UTC)

    @staticmethod
    def _parse_amount(
        value: object,
    ) -> Decimal | None:
        try:
            return Decimal(str(value)).quantize(
                Decimal("0.01")
            )
        except (
            InvalidOperation,
            TypeError,
            ValueError,
        ):
            return None

    def evaluate(
        self,
        *,
        order_context: list[dict[str, Any]],
        knowledge_context: list[dict[str, Any]],
        ownership_verified: bool,
        evaluated_at: datetime | None = None,
    ) -> RefundEligibilityResult:
        now = evaluated_at or datetime.now(UTC)

        if not ownership_verified or not order_context:
            return self._manual_review(
                reason_codes=(
                    "missing_verified_order",
                ),
                explanation=(
                    "A refund recommendation cannot be made "
                    "without a customer-owned verified order."
                ),
            )

        order = order_context[0]
        currency = str(
            order.get("currency") or ""
        ).upper() or None

        payment_status = str(
            order.get("payment_status") or ""
        ).lower()

        order_status = str(
            order.get("status") or ""
        ).lower()

        if (
            payment_status == "refunded"
            or order_status == "refunded"
        ):
            return RefundEligibilityResult(
                decision="not_eligible",
                recommended_amount=None,
                currency=currency,
                reason_codes=(
                    "already_refunded",
                ),
                explanation=(
                    "The verified order is already marked "
                    "as refunded."
                ),
                order_verified=True,
                policy_verified=False,
            )

        if payment_status == "partially_refunded":
            return self._manual_review(
                reason_codes=(
                    "partially_refunded_order",
                    "remaining_balance_unknown",
                ),
                explanation=(
                    "The order has already been partially "
                    "refunded, but the remaining refundable "
                    "balance is not stored."
                ),
                currency=currency,
                order_verified=True,
            )

        if payment_status not in {
            "paid",
            "authorized",
        }:
            return RefundEligibilityResult(
                decision="not_eligible",
                recommended_amount=None,
                currency=currency,
                reason_codes=(
                    "payment_not_captured",
                ),
                explanation=(
                    "The verified order does not contain a "
                    "captured or authorized payment eligible "
                    "for refund review."
                ),
                order_verified=True,
                policy_verified=False,
            )

        policy_text = self._policy_text(
            knowledge_context
        )

        if not policy_text.strip():
            return self._manual_review(
                reason_codes=(
                    "missing_refund_policy",
                ),
                explanation=(
                    "The order is verified, but no active "
                    "refund policy was retrieved."
                ),
                currency=currency,
                order_verified=True,
            )

        match = self.REFUND_WINDOW_PATTERN.search(
            policy_text
        )

        if match is None:
            return self._manual_review(
                reason_codes=(
                    "policy_not_machine_readable",
                ),
                explanation=(
                    "An active policy was retrieved, but its "
                    "refund window could not be evaluated "
                    "deterministically."
                ),
                currency=currency,
                order_verified=True,
                policy_verified=True,
            )

        window_days = int(match.group(1))
        placed_at = self._parse_datetime(
            order.get("placed_at")
        )

        if placed_at is None:
            return self._manual_review(
                reason_codes=(
                    "missing_order_date",
                ),
                explanation=(
                    "The refund policy contains a time limit, "
                    "but the verified order has no usable "
                    "placement date."
                ),
                currency=currency,
                order_verified=True,
                policy_verified=True,
            )

        age_days = max(
            0,
            (now - placed_at).days,
        )

        if age_days > window_days:
            return RefundEligibilityResult(
                decision="not_eligible",
                recommended_amount=None,
                currency=currency,
                reason_codes=(
                    "outside_refund_window",
                ),
                explanation=(
                    f"The verified order is {age_days} days "
                    f"old, exceeding the active "
                    f"{window_days}-day refund window."
                ),
                order_verified=True,
                policy_verified=True,
            )

        total_amount = self._parse_amount(
            order.get("total_amount")
        )

        if total_amount is None:
            return self._manual_review(
                reason_codes=(
                    "missing_refundable_amount",
                ),
                explanation=(
                    "The order appears to be within the "
                    "policy window, but its total amount "
                    "cannot be verified."
                ),
                currency=currency,
                order_verified=True,
                policy_verified=True,
            )

        return RefundEligibilityResult(
            decision="eligible",
            recommended_amount=total_amount,
            currency=currency,
            reason_codes=(
                "verified_paid_order",
                "within_refund_window",
            ),
            explanation=(
                f"The verified paid order is {age_days} days "
                f"old and falls within the active "
                f"{window_days}-day refund window. This is "
                "a recommendation only and requires human "
                "approval."
            ),
            order_verified=True,
            policy_verified=True,
        )
