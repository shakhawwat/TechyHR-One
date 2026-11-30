import re
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Literal


CancellationDecision = Literal[
    "eligible",
    "not_eligible",
    "manual_review",
]


@dataclass(frozen=True)
class CancellationEligibilityResult:
    decision: CancellationDecision
    reason_codes: tuple[str, ...]
    explanation: str
    order_verified: bool
    policy_verified: bool
    requires_approval: bool = True
    cancellation_requires_refund: bool = False
    recommended_refund_amount: Decimal | None = None
    currency: str | None = None

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)

        result["reason_codes"] = list(self.reason_codes)
        result["recommended_refund_amount"] = (
            str(self.recommended_refund_amount)
            if self.recommended_refund_amount is not None
            else None
        )

        return result


class CancellationEligibilityService:
    POLICY_TIME_WINDOW_PATTERN = re.compile(
        r"\bwithin\s+(\d{1,3})\s+(hours?|days?)\b",
        flags=re.IGNORECASE,
    )
    BEFORE_SHIPMENT_PATTERN = re.compile(
        r"\bbefore\s+shipment\b|\bbefore\s+they\s+ship\b|\bbefore\s+it\s+ships\b",
        flags=re.IGNORECASE,
    )
    POST_SHIPMENT_ALLOWED_PATTERN = re.compile(
        r"\bpost[-\s]?shipment\s+cancellation\b|\bafter\s+shipment\b.*\ballowed\b|\bcan\s+be\s+cancelled\s+after\s+shipment\b",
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
    ) -> CancellationEligibilityResult:
        return CancellationEligibilityResult(
            decision="manual_review",
            reason_codes=reason_codes,
            explanation=explanation,
            order_verified=order_verified,
            policy_verified=policy_verified,
            currency=currency,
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

    @classmethod
    def _policy_allows_post_shipment_cancellation(
        cls,
        policy_text: str,
    ) -> bool:
        return bool(cls.POST_SHIPMENT_ALLOWED_PATTERN.search(policy_text))

    @classmethod
    def _policy_is_machine_readable(
        cls,
        policy_text: str,
    ) -> bool:
        return bool(
            cls.BEFORE_SHIPMENT_PATTERN.search(policy_text)
            or cls.POLICY_TIME_WINDOW_PATTERN.search(policy_text)
            or cls.POST_SHIPMENT_ALLOWED_PATTERN.search(policy_text)
            or "cancel" in policy_text.lower()
        )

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

    def evaluate(
        self,
        *,
        order_context: list[dict[str, Any]],
        knowledge_context: list[dict[str, Any]],
        ownership_verified: bool,
        evaluated_at: datetime | None = None,
    ) -> CancellationEligibilityResult:
        _ = evaluated_at or datetime.now(UTC)

        if not ownership_verified or not order_context:
            return self._manual_review(
                reason_codes=(
                    "missing_verified_order",
                ),
                explanation=(
                    "A cancellation recommendation cannot be made "
                    "without a customer-owned verified order."
                ),
            )

        order = order_context[0]
        currency = str(order.get("currency") or "").upper() or None
        policy_text = self._policy_text(knowledge_context)
        policy_present = bool(policy_text.strip())
        policy_machine_readable = (
            self._policy_is_machine_readable(policy_text)
            if policy_present
            else False
        )
        allows_post_shipment = (
            self._policy_allows_post_shipment_cancellation(policy_text)
            if policy_present
            else False
        )

        order_status = str(order.get("status") or "").lower()
        payment_status = str(order.get("payment_status") or "").lower()
        fulfillment_status = str(
            order.get("fulfillment_status") or ""
        ).lower()
        shipped_at = self._parse_datetime(order.get("shipped_at"))
        delivered_at = self._parse_datetime(order.get("delivered_at"))
        has_carrier_scan = bool(order.get("has_carrier_scan", False))
        latest_shipment_event = order.get("latest_shipment_event")
        shipment_started = bool(
            order_status == "shipped"
            or shipped_at is not None
            or has_carrier_scan
            or latest_shipment_event is not None
        )
        fulfillment_in_progress = fulfillment_status in {
            "processing",
            "partially_fulfilled",
            "fulfilled",
        }
        pre_fulfillment = not shipment_started and not delivered_at

        if order_status == "cancelled" or fulfillment_status == "cancelled":
            return CancellationEligibilityResult(
                decision="not_eligible",
                reason_codes=("already_cancelled",),
                explanation=(
                    "The verified order is already marked as cancelled."
                ),
                order_verified=True,
                policy_verified=policy_machine_readable,
            )

        if (
            payment_status == "refunded"
            or order_status == "refunded"
        ):
            return CancellationEligibilityResult(
                decision="not_eligible",
                reason_codes=("already_refunded",),
                explanation=(
                    "The verified order is already fully refunded and "
                    "cannot be cancelled again."
                ),
                order_verified=True,
                policy_verified=policy_machine_readable,
            )

        if payment_status == "partially_refunded":
            return self._manual_review(
                reason_codes=(
                    "partially_refunded_order",
                    "remaining_balance_unknown",
                ),
                explanation=(
                    "The order has already been partially refunded, "
                    "so the remaining cancellation effect must be "
                    "reviewed manually."
                ),
                currency=currency,
                order_verified=True,
                policy_verified=policy_machine_readable,
            )

        if order_status == "delivered" or delivered_at is not None:
            return CancellationEligibilityResult(
                decision="not_eligible",
                reason_codes=("already_delivered",),
                explanation=(
                    "The verified order has already been delivered, so "
                    "standard cancellation is not available."
                ),
                order_verified=True,
                policy_verified=policy_machine_readable,
            )

        if shipment_started:
            if allows_post_shipment:
                return self._manual_review(
                    reason_codes=(
                        "shipment_already_started",
                        "policy_allows_post_shipment_cancellation",
                    ),
                    explanation=(
                        "Shipment has already started, and the active "
                        "policy indicates this case requires supervisor "
                        "review."
                    ),
                    currency=currency,
                    order_verified=True,
                    policy_verified=True,
                )

            return CancellationEligibilityResult(
                decision="not_eligible",
                reason_codes=("shipment_already_started",),
                explanation=(
                    "Shipment has already started, so standard "
                    "cancellation is not available."
                ),
                order_verified=True,
                policy_verified=policy_machine_readable,
            )

        if fulfillment_in_progress:
            if not policy_present:
                return self._manual_review(
                    reason_codes=(
                        "fulfillment_in_progress",
                        "missing_cancellation_policy",
                    ),
                    explanation=(
                        "Fulfillment has already started and no active "
                        "cancellation policy was retrieved for safe "
                        "deterministic evaluation."
                    ),
                    currency=currency,
                    order_verified=True,
                    policy_verified=False,
                )

            if not policy_machine_readable:
                return self._manual_review(
                    reason_codes=(
                        "fulfillment_in_progress",
                        "policy_not_machine_readable",
                    ),
                    explanation=(
                        "Fulfillment has already started, but the active "
                        "cancellation policy could not be evaluated "
                        "deterministically."
                    ),
                    currency=currency,
                    order_verified=True,
                    policy_verified=True,
                )

            return self._manual_review(
                reason_codes=(
                    "fulfillment_in_progress",
                ),
                explanation=(
                    "Fulfillment has already started and the order "
                    "requires supervisor review before any action."
                ),
                currency=currency,
                order_verified=True,
                policy_verified=True,
            )

        if payment_status == "pending" and order_status in {
            "pending",
            "confirmed",
        }:
            return CancellationEligibilityResult(
                decision="eligible",
                reason_codes=(
                    "verified_order",
                    "pre_fulfillment",
                    "payment_not_captured",
                ),
                explanation=(
                    "The verified order has not been captured and is "
                    "still pre-fulfillment, so cancellation can be "
                    "recommended for supervisor review."
                ),
                order_verified=True,
                policy_verified=policy_machine_readable,
                cancellation_requires_refund=False,
                recommended_refund_amount=None,
                currency=currency,
            )

        if payment_status == "failed" and pre_fulfillment:
            return CancellationEligibilityResult(
                decision="eligible",
                reason_codes=(
                    "payment_failed",
                    "pre_fulfillment",
                ),
                explanation=(
                    "The payment failed and the order has not started "
                    "fulfillment, so cancellation can be recommended "
                    "for supervisor review."
                ),
                order_verified=True,
                policy_verified=policy_machine_readable,
                cancellation_requires_refund=False,
                recommended_refund_amount=None,
                currency=currency,
            )

        if payment_status in {"authorized", "paid"} and pre_fulfillment:
            total_amount = self._parse_amount(order.get("total_amount"))

            if total_amount is None:
                return self._manual_review(
                    reason_codes=(
                        "missing_cancellation_amount",
                    ),
                    explanation=(
                        "The order is otherwise eligible for a "
                        "cancellation recommendation, but the total "
                        "amount is not usable for review."
                    ),
                    currency=currency,
                    order_verified=True,
                    policy_verified=policy_machine_readable,
                )

            return CancellationEligibilityResult(
                decision="eligible",
                reason_codes=(
                    "verified_order",
                    "pre_fulfillment",
                    (
                        "authorized_payment_release_required"
                        if payment_status == "authorized"
                        else "captured_payment_refund_required"
                    ),
                ),
                explanation=(
                    "The verified order has not started fulfillment "
                    "and the payment can still be released through "
                    "supervisory review."
                ),
                order_verified=True,
                policy_verified=policy_machine_readable,
                cancellation_requires_refund=True,
                recommended_refund_amount=total_amount,
                currency=currency,
            )

        if not policy_present and pre_fulfillment:
            return self._manual_review(
                reason_codes=(
                    "missing_cancellation_policy",
                ),
                explanation=(
                    "The order has not started shipment, but no active "
                    "cancellation policy was retrieved for the "
                    "remaining evaluation."
                ),
                currency=currency,
                order_verified=True,
                policy_verified=False,
            )

        if policy_present and not policy_machine_readable:
            return self._manual_review(
                reason_codes=(
                    "policy_not_machine_readable",
                ),
                explanation=(
                    "An active cancellation policy was retrieved, but "
                    "it could not be evaluated deterministically."
                ),
                currency=currency,
                order_verified=True,
                policy_verified=True,
            )

        return self._manual_review(
            reason_codes=(
                "cancellation_requires_manual_review",
            ),
            explanation=(
                "The available evidence is insufficient for a "
                "deterministic cancellation recommendation."
            ),
            currency=currency,
            order_verified=True,
            policy_verified=policy_machine_readable,
        )
