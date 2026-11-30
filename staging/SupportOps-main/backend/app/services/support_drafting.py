import logging
from collections.abc import Awaitable, Callable
from time import perf_counter

from app.core.config import settings
from app.services.draft_validation import (
    DraftEvidence,
    DraftValidator,
    RedundantQuestionContext,
)
from app.services.llm import (
    DraftRequest,
    DraftResult,
    get_llm_provider,
)


logger = logging.getLogger(__name__)


FallbackFactory = Callable[[], str | Awaitable[str]]


class SupportDraftingService:
    fallback_model_name = "deterministic-rules"
    fallback_prompt_version = "rules-v1"

    def __init__(self) -> None:
        self.validator = DraftValidator()

    @staticmethod
    async def _resolve_fallback(
        fallback_factory: FallbackFactory,
    ) -> str:
        result = fallback_factory()

        if hasattr(result, "__await__"):
            result = await result  # type: ignore[misc]

        if not isinstance(result, str):
            raise TypeError(
                "Deterministic fallback must return a string, "
                f"got {type(result).__name__}."
            )

        return result

    @staticmethod
    def _first_value(
        records: list[dict[str, object]],
        *keys: str,
    ) -> object | None:
        for record in records:
            for key in keys:
                value = record.get(key)
                if value not in (None, "", [], {}):
                    return value
        return None

    @staticmethod
    def _context_value(
        context: dict[str, object],
        *keys: str,
    ) -> object | None:
        for key in keys:
            value = context.get(key)
            if value not in (None, "", [], {}):
                return value
        return None

    def _build_question_context(
        self,
        request: DraftRequest,
    ) -> RedundantQuestionContext:
        latest_event = request.latest_shipment_event or {}
        order_context = request.order_context
        customer_context = request.customer_context

        delivery_status = (
            self._first_value(
                order_context,
                "delivery_status",
                "fulfillment_status",
                "shipment_status",
                "status",
            )
            or latest_event.get("status")
        )

        return RedundantQuestionContext(
            known_order_number=self._string_or_none(
                self._first_value(
                    order_context,
                    "order_number",
                    "number",
                )
            ),
            known_customer_email=self._string_or_none(
                self._context_value(
                    customer_context,
                    "email",
                    "customer_email",
                )
            ),
            known_tracking_number=self._string_or_none(
                self._first_value(
                    order_context,
                    "tracking_number",
                    "tracking",
                )
            ),
            known_payment_status=self._string_or_none(
                self._first_value(
                    order_context,
                    "payment_status",
                    "payment_state",
                )
            ),
            known_delivery_status=self._string_or_none(
                delivery_status
            ),
            known_ticket_category=self._string_or_none(
                request.ticket_category
            ),
            recent_customer_messages=(
                request.customer_message,
            ),
        )

    @staticmethod
    def _string_or_none(value: object | None) -> str | None:
        if value in (None, "", [], {}):
            return None
        return str(value)

    async def generate(
        self,
        *,
        request: DraftRequest,
        fallback_factory: FallbackFactory,
    ) -> DraftResult:
        started_counter = perf_counter()

        if not settings.llm_draft_enabled:
            fallback = await self._resolve_fallback(
                fallback_factory
            )

            latency_ms = int(
                (perf_counter() - started_counter) * 1000
            )

            return DraftResult(
                content=fallback,
                model_name=self.fallback_model_name,
                provider="deterministic",
                prompt_version=self.fallback_prompt_version,
                used_fallback=True,
                latency_ms=latency_ms,
                fallback_reason="llm_disabled",
                validation_violations=(),
                was_cleaned=False,
            )

        validation_violations: tuple[str, ...] = ()

        try:
            result = (
                await get_llm_provider()
                .draft_support_response(request)
            )

            validation = self.validator.validate(
                result.content,
                evidence=DraftEvidence(
                    has_verified_order=(
                        request.has_verified_order
                    ),
                    has_tracking_number=(
                        request.has_tracking_number
                    ),
                    has_carrier_scan=(
                        request.has_carrier_scan
                    ),
                    has_delivery_estimate=(
                        request.has_delivery_estimate
                    ),
                    has_refund_execution=(
                        request.has_refund_execution
                    ),
                    has_cancellation_execution=(
                        request.has_cancellation_execution
                    ),
                    has_return_replacement_execution=(
                        request.has_return_replacement_execution
                    ),
                ),
                question_context=(
                    self._build_question_context(request)
                ),
            )

            validation_violations = tuple(
                validation.violations
            )

            if not validation.is_valid:
                logger.warning(
                    "LLM draft rejected: %s",
                    validation.violations,
                )
                raise ValueError(
                    "Generated draft failed validation."
                )

            latency_ms = int(
                (perf_counter() - started_counter) * 1000
            )

            return DraftResult(
                content=validation.content,
                model_name=result.model_name,
                provider=result.provider,
                prompt_version=result.prompt_version,
                used_fallback=False,
                latency_ms=latency_ms,
                fallback_reason=None,
                validation_violations=tuple(
                    validation.violations
                ),
                was_cleaned=(
                    validation.content != result.content
                ),
            )

        except Exception as exc:
            logger.exception(
                "LLM drafting failed; using deterministic "
                "fallback."
            )

            fallback = await self._resolve_fallback(
                fallback_factory
            )

            latency_ms = int(
                (perf_counter() - started_counter) * 1000
            )

            return DraftResult(
                content=fallback,
                model_name=self.fallback_model_name,
                provider="deterministic",
                prompt_version=self.fallback_prompt_version,
                used_fallback=True,
                latency_ms=latency_ms,
                fallback_reason=type(exc).__name__,
                validation_violations=(
                    validation_violations
                ),
                was_cleaned=False,
            )
