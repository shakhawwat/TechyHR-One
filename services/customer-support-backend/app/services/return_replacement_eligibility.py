import json
import re
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Literal


ReturnReplacementDecision = Literal[
    "eligible",
    "not_eligible",
    "manual_review",
]


RecommendedResolution = Literal[
    "return",
    "replacement",
    "return_or_replacement",
    "refund_only",
    "manual_review",
]


IssueType = Literal[
    "damaged",
    "defective",
    "wrong_item",
    "missing_item",
    "not_as_described",
    "change_of_mind",
    "size_or_fit",
    "unknown",
]


@dataclass(frozen=True)
class ReturnReplacementEligibilityResult:
    decision: ReturnReplacementDecision
    recommended_resolution: RecommendedResolution
    issue_type: IssueType
    reason_codes: tuple[str, ...]
    explanation: str
    order_verified: bool
    items_verified: bool
    policy_verified: bool
    requires_approval: bool = True
    affected_items: tuple[dict[str, Any], ...] = ()
    evidence_requirements: tuple[str, ...] = ()
    days_since_delivery: int | None = None
    return_window_days: int | None = None
    refund_may_be_required: bool = False
    replacement_inventory_verified: bool = False
    currency: str | None = None
    estimated_refund_amount: Decimal | None = None

    def to_dict(self) -> dict[str, Any]:
        result = json.loads(json.dumps(asdict(self), default=str))

        result["affected_items"] = list(result.get("affected_items") or [])
        result["reason_codes"] = list(result.get("reason_codes") or [])
        result["evidence_requirements"] = list(
            result.get("evidence_requirements") or []
        )

        return result


class ReturnReplacementEligibilityService:
    RETURN_WINDOW_PATTERNS = (
        re.compile(
            r"\bwithin\s+(\d{1,3})\s+days?\b",
            flags=re.IGNORECASE,
        ),
        re.compile(
            r"\breturns?\s+accepted\s+within\s+(\d{1,3})\s+days?\b",
            flags=re.IGNORECASE,
        ),
        re.compile(
            r"\breturn\s+window\s+of\s+(\d{1,3})\s+days?\b",
            flags=re.IGNORECASE,
        ),
    )

    ISSUE_PATTERNS: tuple[tuple[IssueType, tuple[str, ...]], ...] = (
        (
            "damaged",
            (
                r"\bdamaged\b",
                r"\bbroken\b",
                r"\bcracked\b",
                r"\bdented\b",
                r"\btorn\b",
                r"\barrived damaged\b",
            ),
        ),
        (
            "defective",
            (
                r"\bdefective\b",
                r"\bfaulty\b",
                r"\bnot working\b",
                r"\bdoesn['\"]?t work\b",
                r"\bmalfunction(?:ing)?\b",
            ),
        ),
        (
            "wrong_item",
            (
                r"\bwrong item\b",
                r"\bincorrect item\b",
                r"\bsent the wrong\b",
                r"\breceived the wrong\b",
                r"\bitem mismatch\b",
            ),
        ),
        (
            "missing_item",
            (
                r"\bmissing item\b",
                r"\bmissing part\b",
                r"\bincomplete order\b",
                r"\bnot included\b",
                r"\bonly received\b",
            ),
        ),
        (
            "not_as_described",
            (
                r"\bnot as described\b",
                r"\bdifferent from description\b",
                r"\bnot what i ordered\b",
                r"\bproduct description\b",
            ),
        ),
        (
            "size_or_fit",
            (
                r"\bsize\b",
                r"\bfit\b",
                r"\btoo small\b",
                r"\btoo big\b",
                r"\btoo large\b",
                r"\btoo tight\b",
            ),
        ),
        (
            "change_of_mind",
            (
                r"\bchanged my mind\b",
                r"\bno longer want\b",
                r"\bordered by mistake\b",
                r"\baccidental(?:ly)? ordered\b",
                r"\bdo not need\b",
                r"\bdon['\"]?t need\b",
            ),
        ),
    )

    ITEM_MATCH_PATTERNS = (
        r"\bsku[-\s:]?{sku}\b",
        r"\b{sku}\b",
        r"\b{product}\b",
    )

    RELEVANT_POLICY_PATTERNS = (
        r"\breturn policy\b",
        r"\breplacement policy\b",
        r"\breturn window\b",
        r"\breturned or replaced\b",
        r"\bdamaged items?\b",
        r"\bdefective items?\b",
        r"\bdamaged item return\b",
        r"\bdefective item replacement\b",
    )

    @staticmethod
    def _manual_review(
        *,
        issue_type: IssueType,
        reason_codes: tuple[str, ...],
        explanation: str,
        currency: str | None = None,
        order_verified: bool = False,
        items_verified: bool = False,
        policy_verified: bool = False,
        affected_items: tuple[dict[str, Any], ...] = (),
        evidence_requirements: tuple[str, ...] = (),
        days_since_delivery: int | None = None,
        return_window_days: int | None = None,
        refund_may_be_required: bool = False,
        replacement_inventory_verified: bool = False,
        estimated_refund_amount: Decimal | None = None,
    ) -> ReturnReplacementEligibilityResult:
        return ReturnReplacementEligibilityResult(
            decision="manual_review",
            recommended_resolution="manual_review",
            issue_type=issue_type,
            reason_codes=reason_codes,
            explanation=explanation,
            order_verified=order_verified,
            items_verified=items_verified,
            policy_verified=policy_verified,
            currency=currency,
            affected_items=affected_items,
            evidence_requirements=evidence_requirements,
            days_since_delivery=days_since_delivery,
            return_window_days=return_window_days,
            refund_may_be_required=refund_may_be_required,
            replacement_inventory_verified=(
                replacement_inventory_verified
            ),
            estimated_refund_amount=estimated_refund_amount,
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
    def _policy_is_relevant(
        cls,
        policy_text: str,
    ) -> bool:
        lowered = policy_text.lower()

        return any(
            re.search(
                pattern,
                lowered,
                flags=re.IGNORECASE,
            )
            for pattern in cls.RELEVANT_POLICY_PATTERNS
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

    @staticmethod
    def _normalize_text(value: object) -> str:
        return re.sub(
            r"\s+",
            " ",
            str(value or "").strip().lower(),
        )

    @classmethod
    def _classify_issue_type(
        cls,
        text: str,
    ) -> IssueType:
        for issue_type, patterns in cls.ISSUE_PATTERNS:
            if any(
                re.search(
                    pattern,
                    text,
                    flags=re.IGNORECASE,
                )
                for pattern in patterns
            ):
                return issue_type

        return "unknown"

    @staticmethod
    def _extract_requested_quantity(text: str) -> int | None:
        number_patterns = [
            r"\b(?:for|need|want|request|return|replace)\s+(\d{1,3})\b",
            r"\b(\d{1,3})\s+(?:item|items|unit|units|piece|pieces|of them)\b",
        ]

        for pattern in number_patterns:
            match = re.search(pattern, text, flags=re.IGNORECASE)
            if match is not None:
                try:
                    return max(1, int(match.group(1)))
                except ValueError:
                    continue

        return None

    def _match_items(
        self,
        *,
        order: dict[str, Any],
        text: str,
    ) -> tuple[list[dict[str, Any]], bool]:
        items = list(order.get("items") or [])
        matched: list[dict[str, Any]] = []
        lowered = self._normalize_text(text)
        requested_quantity = self._extract_requested_quantity(text)

        for item in items:
            product_name = str(
                item.get("product_name") or ""
            ).strip()
            sku = str(item.get("sku") or "").strip()

            product_lower = product_name.lower()
            sku_lower = sku.lower()

            matched_item = False

            if sku_lower and sku_lower in lowered:
                matched_item = True
            elif product_lower and product_lower in lowered:
                matched_item = True
            else:
                for pattern in self.ITEM_MATCH_PATTERNS:
                    if re.search(
                        pattern.format(
                            sku=re.escape(sku_lower),
                            product=re.escape(product_lower),
                        ),
                        lowered,
                        flags=re.IGNORECASE,
                    ):
                        matched_item = True
                        break

            if not matched_item:
                continue

            quantity = int(item.get("quantity") or 0)
            unit_price = self._parse_amount(
                item.get("unit_price")
            )
            total_price = self._parse_amount(
                item.get("total_price")
            )

            if total_price is None and unit_price is not None:
                total_price = (
                    unit_price * Decimal(str(quantity))
                ).quantize(Decimal("0.01"))

            if requested_quantity is None:
                requested_quantity = quantity

            matched.append(
                {
                    "item_ref": sku or product_name,
                    "product_name": product_name,
                    "sku": sku or None,
                    "quantity": quantity,
                    "requested_qty": requested_quantity,
                    "unit_price": (
                        str(unit_price)
                        if unit_price is not None
                        else None
                    ),
                    "total_price": (
                        str(total_price)
                        if total_price is not None
                        else None
                    ),
                }
            )

        if not matched and len(items) == 1:
            sole_item = items[0]
            product_name = str(
                sole_item.get("product_name") or ""
            ).strip()
            sku = str(sole_item.get("sku") or "").strip()
            quantity = int(sole_item.get("quantity") or 0)
            unit_price = self._parse_amount(
                sole_item.get("unit_price")
            )
            total_price = self._parse_amount(
                sole_item.get("total_price")
            )

            if total_price is None and unit_price is not None:
                total_price = (
                    unit_price * Decimal(str(quantity))
                ).quantize(Decimal("0.01"))

            if requested_quantity is None:
                requested_quantity = quantity

            matched.append(
                {
                    "item_ref": sku or product_name,
                    "product_name": product_name,
                    "sku": sku or None,
                    "quantity": quantity,
                    "requested_qty": requested_quantity,
                    "unit_price": (
                        str(unit_price)
                        if unit_price is not None
                        else None
                    ),
                    "total_price": (
                        str(total_price)
                        if total_price is not None
                        else None
                    ),
                }
            )

        return matched, bool(matched)

    def _return_window_days(
        self,
        policy_text: str,
    ) -> int | None:
        for pattern in self.RETURN_WINDOW_PATTERNS:
            match = pattern.search(policy_text)
            if match is not None:
                try:
                    return int(match.group(1))
                except ValueError:
                    return None

        return None

    def _issue_evidence_requirements(
        self,
        issue_type: IssueType,
        *,
        replacement_inventory_verified: bool,
    ) -> tuple[str, ...]:
        requirements = {
            "verified_order",
            "delivery_timestamp",
            "policy_text",
            "item_reference_match",
        }

        if issue_type in {"damaged", "defective"}:
            requirements.update(
                {
                    "photos_of_item",
                    "photos_of_packaging",
                }
            )
        elif issue_type in {
            "wrong_item",
            "missing_item",
            "not_as_described",
        }:
            requirements.update(
                {
                    "photos_of_received_item",
                    "packing_slip_or_label",
                }
            )
        elif issue_type in {"change_of_mind", "size_or_fit"}:
            requirements.update(
                {
                    "return_window_confirmation",
                }
            )
        else:
            requirements.update(
                {
                    "manual_review_required",
                }
            )

        if not replacement_inventory_verified:
            requirements.add("replacement_inventory_check")

        return tuple(sorted(requirements))

    def evaluate(
        self,
        *,
        order_context: list[dict[str, Any]],
        knowledge_context: list[dict[str, Any]],
        ownership_verified: bool,
        customer_message: str,
        ticket_subject: str = "",
        ticket_summary: str | None = None,
        evaluated_at: datetime | None = None,
    ) -> ReturnReplacementEligibilityResult:
        now = evaluated_at or datetime.now(UTC)

        if not ownership_verified or not order_context:
            return self._manual_review(
                issue_type="unknown",
                reason_codes=("missing_verified_order",),
                explanation=(
                    "A return or replacement recommendation "
                    "cannot be made without a customer-owned "
                    "verified order."
                ),
            )

        order = order_context[0]
        currency = str(order.get("currency") or "").upper() or None

        payment_status = str(
            order.get("payment_status") or ""
        ).lower()
        order_status = str(order.get("status") or "").lower()
        fulfillment_status = str(
            order.get("fulfillment_status") or ""
        ).lower()

        if (
            payment_status == "refunded"
            or order_status == "refunded"
        ):
            return ReturnReplacementEligibilityResult(
                decision="not_eligible",
                recommended_resolution="refund_only",
                issue_type="unknown",
                reason_codes=("already_refunded",),
                explanation=(
                    "The verified order is already marked as refunded."
                ),
                order_verified=True,
                items_verified=False,
                policy_verified=False,
                currency=currency,
            )

        if (
            order_status == "cancelled"
            or fulfillment_status == "cancelled"
        ):
            return ReturnReplacementEligibilityResult(
                decision="not_eligible",
                recommended_resolution="manual_review",
                issue_type="unknown",
                reason_codes=("already_cancelled",),
                explanation=(
                    "The verified order is already cancelled."
                ),
                order_verified=True,
                items_verified=False,
                policy_verified=False,
                currency=currency,
            )

        if payment_status == "partially_refunded":
            return self._manual_review(
                issue_type="unknown",
                reason_codes=(
                    "partially_refunded_order",
                    "remaining_balance_unknown",
                ),
                explanation=(
                    "The order has already been partially refunded, "
                    "but the remaining value is not stored."
                ),
                currency=currency,
                order_verified=True,
            )

        if payment_status not in {"paid", "authorized"}:
            return self._manual_review(
                issue_type="unknown",
                reason_codes=("payment_not_captured",),
                explanation=(
                    "The verified order does not contain a captured "
                    "or authorized payment suitable for return or "
                    "replacement review."
                ),
                currency=currency,
                order_verified=True,
            )

        policy_text = self._policy_text(knowledge_context)

        if not policy_text.strip():
            return self._manual_review(
                issue_type="unknown",
                reason_codes=("missing_return_policy",),
                explanation=(
                    "The order is verified, but no active return or "
                    "replacement policy was retrieved."
                ),
                currency=currency,
                order_verified=True,
            )

        if not self._policy_is_relevant(policy_text):
            return self._manual_review(
                issue_type="unknown",
                reason_codes=("missing_return_policy",),
                explanation=(
                    "The order is verified, but no relevant active "
                    "return or replacement policy was retrieved."
                ),
                currency=currency,
                order_verified=True,
            )

        window_days = self._return_window_days(policy_text)

        if window_days is None:
            return self._manual_review(
                issue_type="unknown",
                reason_codes=("policy_not_machine_readable",),
                explanation=(
                    "An active policy was retrieved, but its return "
                    "window could not be evaluated deterministically."
                ),
                currency=currency,
                order_verified=True,
                policy_verified=True,
            )

        combined_text = " ".join(
            [
                ticket_subject,
                ticket_summary or "",
                customer_message,
            ]
        ).strip()

        issue_type = self._classify_issue_type(combined_text)

        if issue_type == "unknown":
            return self._manual_review(
                issue_type=issue_type,
                reason_codes=("issue_not_classified",),
                explanation=(
                    "The order and policy are available, but the "
                    "return or replacement issue could not be "
                    "classified deterministically."
                ),
                currency=currency,
                order_verified=True,
                policy_verified=True,
            )

        delivered_at = self._parse_datetime(
            order.get("delivered_at")
        )

        if delivered_at is None:
            return self._manual_review(
                issue_type=issue_type,
                reason_codes=("missing_delivery_timestamp",),
                explanation=(
                    "The return window is based on delivery, but the "
                    "verified order has no usable delivery timestamp."
                ),
                currency=currency,
                order_verified=True,
                policy_verified=True,
            )

        days_since_delivery = max(0, (now - delivered_at).days)

        if days_since_delivery > window_days:
            return ReturnReplacementEligibilityResult(
                decision="not_eligible",
                recommended_resolution="refund_only",
                issue_type=issue_type,
                reason_codes=("outside_return_window",),
                explanation=(
                    f"The verified order was delivered {days_since_delivery} "
                    f"days ago, exceeding the active {window_days}-day "
                    "return window."
                ),
                order_verified=True,
                items_verified=False,
                policy_verified=True,
                days_since_delivery=days_since_delivery,
                return_window_days=window_days,
                currency=currency,
            )

        affected_items, items_verified = self._match_items(
            order=order,
            text=combined_text,
        )

        if not items_verified:
            return self._manual_review(
                issue_type=issue_type,
                reason_codes=("missing_affected_item",),
                explanation=(
                    "The order and policy are verified, but the "
                    "affected item could not be matched deterministically."
                ),
                currency=currency,
                order_verified=True,
                policy_verified=True,
                days_since_delivery=days_since_delivery,
                return_window_days=window_days,
            )

        replacement_inventory_verified = bool(
            order.get("replacement_inventory_verified", False)
        )

        if issue_type in {"change_of_mind", "size_or_fit"}:
            recommended_resolution: RecommendedResolution = "return"
            refund_may_be_required = True
        elif issue_type in {
            "damaged",
            "defective",
            "wrong_item",
            "missing_item",
            "not_as_described",
        }:
            recommended_resolution = (
                "replacement"
                if replacement_inventory_verified
                else "return_or_replacement"
            )
            refund_may_be_required = not replacement_inventory_verified
        else:
            recommended_resolution = "manual_review"
            refund_may_be_required = False

        if recommended_resolution == "manual_review":
            return self._manual_review(
                issue_type=issue_type,
                reason_codes=("resolution_not_determined",),
                explanation=(
                    "The verified order is in policy, but the "
                    "recommended resolution could not be determined."
                ),
                currency=currency,
                order_verified=True,
                items_verified=True,
                policy_verified=True,
                affected_items=tuple(affected_items),
                days_since_delivery=days_since_delivery,
                return_window_days=window_days,
            )

        matched_item_total = sum(
            (
                self._parse_amount(item.get("total_price"))
                or Decimal("0.00")
            )
            for item in affected_items
        ).quantize(Decimal("0.01"))

        evidence_requirements = self._issue_evidence_requirements(
            issue_type,
            replacement_inventory_verified=(
                replacement_inventory_verified
            ),
        )

        reason_codes = [
            "verified_order",
            "policy_within_return_window",
            f"issue_{issue_type}",
            "matched_affected_item",
        ]

        if recommended_resolution == "return":
            reason_codes.append("return_recommended")
        elif recommended_resolution == "replacement":
            reason_codes.append("replacement_recommended")
        else:
            reason_codes.append("return_or_replacement_recommended")

        if refund_may_be_required:
            reason_codes.append("refund_may_be_required")

        if replacement_inventory_verified:
            reason_codes.append("replacement_inventory_verified")
        else:
            reason_codes.append("replacement_inventory_unverified")

        return ReturnReplacementEligibilityResult(
            decision="eligible",
            recommended_resolution=recommended_resolution,
            issue_type=issue_type,
            reason_codes=tuple(reason_codes),
            explanation=(
                f"The verified order is {days_since_delivery} days old "
                f"and falls within the active {window_days}-day return "
                "window. This is a recommendation only and requires "
                "human approval."
            ),
            order_verified=True,
            items_verified=True,
            policy_verified=True,
            affected_items=tuple(affected_items),
            evidence_requirements=evidence_requirements,
            days_since_delivery=days_since_delivery,
            return_window_days=window_days,
            refund_may_be_required=refund_may_be_required,
            replacement_inventory_verified=(
                replacement_inventory_verified
            ),
            currency=currency,
            estimated_refund_amount=(
                matched_item_total
                if refund_may_be_required or recommended_resolution == "return"
                else None
            ),
        )
