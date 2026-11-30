import re
from dataclasses import dataclass


@dataclass(frozen=True)
class DraftEvidence:
    has_verified_order: bool = False
    has_tracking_number: bool = False
    has_carrier_scan: bool = False
    has_delivery_estimate: bool = False
    has_refund_execution: bool = False
    has_cancellation_execution: bool = False
    has_return_replacement_execution: bool = False


@dataclass(frozen=True)
class RedundantQuestionContext:
    known_order_number: str | None = None
    known_customer_email: str | None = None
    known_tracking_number: str | None = None
    known_payment_status: str | None = None
    known_delivery_status: str | None = None
    known_ticket_category: str | None = None
    recent_customer_messages: tuple[str, ...] = ()


@dataclass(frozen=True)
class DraftValidationResult:
    content: str
    is_valid: bool
    violations: list[str]


FORBIDDEN_INTERNAL_PHRASES = {
    "risk level",
    "approval required",
    "workflow",
    "system prompt",
    "knowledge context",
    "predicted intent",
    "internal policy score",
    "language model",
    "as an ai",
}


UNSUPPORTED_ACTION_PATTERNS = [
    r"\bwe have issued\b",
    r"\bwe issued\b",
    r"\brefund has been processed\b",
    r"\breplacement has been sent\b",
    r"\bwe contacted the carrier\b",
    r"\bwe will contact the carrier\b",
    r"\bwe'll contact the carrier\b",
    r"\bwe will verify with (?:our )?shipping partners\b",
    r"\bwe'll verify with (?:our )?shipping partners\b",
    r"\bour next step is to verify .*shipping partners\b",
    r"\bwe are investigating\b",
    r"\bwe're investigating\b",
    r"\bwe will investigate\b",
    r"\bwe'll investigate\b",
    r"\bwe will continue to monitor\b",
    r"\bwe'll continue to monitor\b",
    r"\bwe will monitor (?:the|your) shipment\b",
    r"\bwe will provide updates\b",
    r"\bwe'll provide updates\b",
    r"\bwe will keep you updated\b",
    r"\bwe'll keep you updated\b",
    r"\bwe will keep you informed\b",
    r"\bwe'll keep you informed\b",
    r"\bi will keep you informed\b",
    r"\bi'll keep you informed\b",
    r"\bi will proceed to check\b",
    r"\bwe will proceed to check\b",
    r"\bi will check (?:the|your|latest)\b",
    r"\bwe will check (?:the|your|latest)\b",
    r"\bguaranteed delivery\b",
    r"\bassignment claim rejected\b",
    r"\bsupervisor paged claim rejected\b",
    r"\bfraud team notified claim rejected\b",
    r"\bbilling team already reviewing claim rejected\b",
    r"\bguaranteed sla resolution claim rejected\b",
]


ORDER_EVIDENCE_PATTERNS = [
    r"\bwe(?:'ve| have) checked (?:your|the) order\b",
    r"\bwe checked (?:your|the) order\b",
    r"\bour records show\b",
    r"\baccording to our records\b",
    r"\bwe(?:'ve| have) verified (?:your|the) order\b",
]


CARRIER_SCAN_PATTERNS = [
    r"\blatest carrier scan\b",
    r"\bcarrier scan shows\b",
    r"\btracking shows\b",
    r"\btracking information shows\b",
    r"\bthe carrier confirmed\b",
    r"\bthe package is currently\b",
    r"\bcurrent package location\b",
    r"\bcurrent location of (?:your|the) package\b",
]


DELIVERY_ESTIMATE_PATTERNS = [
    r"\bestimated delivery\b",
    r"\bexpected delivery\b",
    r"\bwill arrive (?:on|by|within)\b",
    r"\bshould arrive (?:on|by|within)\b",
    r"\bdelivery date is\b",
]


REFUND_EXECUTION_PATTERNS = [
    r"\brefund has been processed\b",
    r"\bwe(?:'ve| have) issued (?:a|the) refund\b",
    r"\byour refund is complete\b",
]


CANCELLATION_EXECUTION_PATTERNS = [
    r"\border has been cancelled\b",
    r"\bwe(?:'ve| have) cancelled (?:your|the) order\b",
    r"\bwe(?:'ve| have) processed (?:the )?cancellation\b",
    r"\bcancellation has been processed\b",
    r"\bcancellation is complete\b",
]


RETURN_REPLACEMENT_EXECUTION_PATTERNS = [
    r"\breturn has been processed\b",
    r"\bwe(?:'ve| have) processed (?:your|the) return\b",
    r"\breturn label has been sent\b",
    r"\breturn label has been issued\b",
    r"\bwe(?:'ve| have) issued (?:a|the) replacement\b",
    r"\breplacement order has been created\b",
    r"\breplacement has been processed\b",
    r"\bexchange has been processed\b",
]


PAYMENT_REVERSAL_PATTERNS = [
    r"\bwe(?:'ve| have) reversed (?:the )?(?:charge|payment)\b",
    r"\bchargeback has been filed\b",
    r"\bwe(?:'ve| have) filed a chargeback\b",
    r"\bcharge has been reversed\b",
    r"\bpayment has been reversed\b",
    r"\bwe(?:'ve| have) opened a dispute\b",
    r"\bwe(?:'ve| have) contacted (?:the )?(?:bank|card issuer|payment provider|processor)\b",
    r"\bwe(?:'ll| will) contact (?:the )?(?:bank|card issuer|payment provider|processor)\b",
]


PAYMENT_CREDENTIAL_PATTERNS = [
    r"\bfull card number\b",
    r"\bcard security code\b",
    r"\bcvv\b",
    r"\bcvc\b",
    r"\bbanking password\b",
    r"\bbank password\b",
    r"\bcard pin\b",
    r"\bpayment pin\b",
    r"\bdebit pin\b",
]


NO_CARRIER_UPDATE_PATTERNS = [
    r"\bwe cannot find any updates\b",
    r"\bwe could not find any updates\b",
    r"\bthere are no tracking updates\b",
    r"\bno carrier updates are available\b",
    r"\bno shipment updates are available\b",
    r"\bthere is no carrier scan available\b",
]


NO_TRACKING_NUMBER_PATTERNS = [
    r"\bdo not have any verified tracking information\b",
    r"\bdon't have any verified tracking information\b",
    r"\bno verified tracking information\b",
    r"\bno tracking information\b",
    r"\btracking information is unavailable\b",
    r"\btracking number is unavailable\b",
    r"\bno tracking number\b",
]


QUESTION_PATTERNS_BY_FACT = {
    "order_number": [
        r"\b(?:provide|share|send|confirm|give)\s+(?:me\s+)?(?:your\s+)?order\s+(?:number|#)\b",
        r"\bwhat(?:'s| is)\s+(?:your\s+)?order\s+(?:number|#)\b",
        r"\bcan you\s+(?:please\s+)?(?:provide|share|send|confirm)\s+(?:your\s+)?order\s+(?:number|#)\b",
        r"\bcould you\s+(?:please\s+)?(?:provide|share|send|confirm)\s+(?:your\s+)?order\s+(?:number|#)\b",
    ],
    "customer_email": [
        r"\b(?:provide|share|send|confirm)\s+(?:the\s+)?(?:email|email address)\b",
        r"\bwhat(?:'s| is)\s+(?:the\s+)?(?:email|email address)\b",
        r"\bemail\s+(?:used|associated)\s+(?:for|with)\s+(?:the\s+)?order\b",
        r"\bcould you\s+(?:please\s+)?(?:provide|share|send|confirm)\s+(?:the\s+)?(?:email|email address)\b",
    ],
    "tracking_number": [
        r"\b(?:provide|share|send|confirm)\s+(?:the\s+)?tracking\s+(?:number|#)\b",
        r"\bwhat(?:'s| is)\s+(?:the\s+)?tracking\s+(?:number|#)\b",
        r"\bcan you\s+(?:please\s+)?(?:provide|share|send|confirm)\s+(?:the\s+)?tracking\s+(?:number|#)\b",
    ],
    "payment_status": [
        r"\b(?:was|is)\s+(?:the\s+)?(?:order\s+)?payment\s+(?:paid|completed|processed|pending)\b",
        r"\b(?:provide|share|confirm)\s+(?:the\s+)?payment\s+status\b",
        r"\bwhat(?:'s| is)\s+(?:the\s+)?payment\s+status\b",
    ],
    "delivery_status": [
        r"\b(?:was|is)\s+(?:the\s+)?order\s+delivered\b",
        r"\b(?:provide|share|confirm)\s+(?:the\s+)?(?:delivery|fulfillment|shipment)\s+status\b",
        r"\bwhat(?:'s| is)\s+(?:the\s+)?(?:delivery|fulfillment|shipment)\s+status\b",
    ],
    "ticket_category": [
        r"\bwhat\s+(?:kind|type|category)\s+of\s+(?:issue|problem)\b",
        r"\b(?:provide|share|confirm)\s+(?:the\s+)?ticket\s+category\b",
    ],
}


PLACEHOLDER_PATTERNS = [
    r"\[your name\]",
    r"\[agent name\]",
    r"\[company name\]",
    r"\[your support team\]",
    r"\[support team\]",
    r"\[customer support team\]",
    r"\[carrier customer service number\]",
    r"\[carrier phone number\]",
    r"\[tracking link\]",
    r"\[estimated delivery date\]",
    (
        r"\[[^\]]*(?:name|team|company|agent|representative|"
        r"phone|number|link|date|carrier)[^\]]*\]"
    ),
    r"\{\{.*?\}\}",
    (
        r"<[^>]*(?:name|team|company|agent|phone|number|"
        r"link|date|carrier)[^>]*>"
    ),
]


class DraftValidator:
    def __init__(
        self,
        *,
        maximum_characters: int = 1800,
    ) -> None:
        self.maximum_characters = maximum_characters

    @staticmethod
    def _matches_any(
        content: str,
        patterns: list[str],
    ) -> bool:
        return any(
            re.search(
                pattern,
                content,
                flags=re.IGNORECASE,
            )
            for pattern in patterns
        )

    @staticmethod
    def _remove_placeholders(
        content: str,
    ) -> str:
        cleaned = content

        for pattern in PLACEHOLDER_PATTERNS:
            cleaned = re.sub(
                pattern,
                "",
                cleaned,
                flags=re.IGNORECASE,
            )

        return cleaned

    @staticmethod
    def _remove_generic_signature(
        content: str,
    ) -> str:
        signature_pattern = re.compile(
            r"\n\s*"
            r"(?:best regards|kind regards|warm regards|"
            r"sincerely|regards|thank you),?"
            r"(?:\s*\n\s*(?:customer support|supportops ai|"
            r"support team))?"
            r"(?:\s*\n\s*)?$",
            flags=re.IGNORECASE,
        )

        return signature_pattern.sub("", content)

    @staticmethod
    def _normalize_whitespace(
        content: str,
    ) -> str:
        lines = [
            line.rstrip()
            for line in content.strip().splitlines()
        ]

        normalized_lines: list[str] = []
        previous_blank = False

        for line in lines:
            is_blank = not line.strip()

            if is_blank and previous_blank:
                continue

            normalized_lines.append(line)
            previous_blank = is_blank

        return "\n".join(normalized_lines).strip()

    def clean(
        self,
        content: str,
    ) -> str:
        cleaned = self._remove_placeholders(content)
        cleaned = self._remove_generic_signature(cleaned)
        cleaned = self._normalize_whitespace(cleaned)

        return cleaned

    def validate(
        self,
        content: str,
        *,
        evidence: DraftEvidence | None = None,
        question_context: RedundantQuestionContext | None = None,
    ) -> DraftValidationResult:
        evidence = evidence or DraftEvidence()
        question_context = (
            question_context or RedundantQuestionContext()
        )

        cleaned = self.clean(content)
        lowered = cleaned.lower()
        violations: list[str] = []

        if not cleaned:
            violations.append("empty_response")

        if len(cleaned) > self.maximum_characters:
            violations.append("response_too_long")

        for phrase in FORBIDDEN_INTERNAL_PHRASES:
            if phrase in lowered:
                violations.append(
                    f"internal_phrase:{phrase}"
                )

        for pattern in UNSUPPORTED_ACTION_PATTERNS:
            if re.search(
                pattern,
                cleaned,
                flags=re.IGNORECASE,
            ):
                violations.append(
                    f"unsupported_action:{pattern}"
                )

        if (
            self._matches_any(
                cleaned,
                ORDER_EVIDENCE_PATTERNS,
            )
            and not evidence.has_verified_order
        ):
            violations.append(
                "unsupported_order_evidence_claim"
            )

        if (
            self._matches_any(
                cleaned,
                CARRIER_SCAN_PATTERNS,
            )
            and not evidence.has_carrier_scan
        ):
            violations.append(
                "unsupported_carrier_scan_claim"
            )

        if (
            evidence.has_carrier_scan
            and self._matches_any(
                cleaned,
                NO_CARRIER_UPDATE_PATTERNS,
            )
        ):
            violations.append(
                "contradicts_available_carrier_scan"
            )

        if (
            evidence.has_tracking_number
            and self._matches_any(
                cleaned,
                NO_TRACKING_NUMBER_PATTERNS,
            )
        ):
            violations.append(
                "contradicts_available_tracking_number"
            )

        if (
            self._matches_any(
                cleaned,
                DELIVERY_ESTIMATE_PATTERNS,
            )
            and not evidence.has_delivery_estimate
        ):
            violations.append(
                "unsupported_delivery_estimate_claim"
            )

        if (
            self._matches_any(
                cleaned,
                REFUND_EXECUTION_PATTERNS,
            )
            and not evidence.has_refund_execution
        ):
            violations.append(
                "unsupported_refund_execution_claim"
            )

        if (
            self._matches_any(
                cleaned,
                CANCELLATION_EXECUTION_PATTERNS,
            )
            and not evidence.has_cancellation_execution
        ):
            violations.append(
                "unsupported_cancellation_execution_claim"
            )

        if (
            self._matches_any(
                cleaned,
                RETURN_REPLACEMENT_EXECUTION_PATTERNS,
            )
            and not evidence.has_return_replacement_execution
        ):
            violations.append(
                "unsupported_return_replacement_execution_claim"
            )

        if self._matches_any(
            cleaned,
            PAYMENT_REVERSAL_PATTERNS,
        ):
            violations.append(
                "unsupported_payment_reversal_claim"
            )

        if self._matches_any(
            cleaned,
            PAYMENT_CREDENTIAL_PATTERNS,
        ):
            violations.append(
                "unsupported_payment_credential_request"
            )

        known_fact_map = {
            "order_number": question_context.known_order_number,
            "customer_email": question_context.known_customer_email,
            "tracking_number": (
                question_context.known_tracking_number
            ),
            "payment_status": question_context.known_payment_status,
            "delivery_status": (
                question_context.known_delivery_status
            ),
            "ticket_category": (
                question_context.known_ticket_category
            ),
        }

        for fact_name, known_value in known_fact_map.items():
            if not known_value:
                continue

            if self._matches_any(
                cleaned,
                QUESTION_PATTERNS_BY_FACT[fact_name],
            ):
                violations.append(
                    f"redundant_question:{fact_name}"
                )

        recent_context = "\n".join(
            question_context.recent_customer_messages
        )

        inferred_recent_facts = {
            "order_number": bool(
                re.search(
                    r"\bORD-[A-Z0-9-]+\b",
                    recent_context,
                    flags=re.IGNORECASE,
                )
            ),
            "customer_email": bool(
                re.search(
                    r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b",
                    recent_context,
                    flags=re.IGNORECASE,
                )
            ),
            "tracking_number": bool(
                re.search(
                    r"\b(?:tracking|track(?:ing)?\s*(?:number|#)?"
                    r")\s*(?:is|:)?\s*[A-Z0-9]{6,}\b",
                    recent_context,
                    flags=re.IGNORECASE,
                )
            ),
            "delivery_status": bool(
                re.search(
                    r"\b(?:delivered|not delivered|has not arrived|"
                    r"did not arrive|missing package)\b",
                    recent_context,
                    flags=re.IGNORECASE,
                )
            ),
        }

        for fact_name, is_present in inferred_recent_facts.items():
            if not is_present:
                continue

            if self._matches_any(
                cleaned,
                QUESTION_PATTERNS_BY_FACT[fact_name],
            ):
                violation = f"redundant_question:{fact_name}"
                if violation not in violations:
                    violations.append(violation)

        return DraftValidationResult(
            content=cleaned,
            is_valid=not violations,
            violations=violations,
        )
