from __future__ import annotations

import re
from typing import Protocol

from app.ai.schemas import (
    DecisionStatus,
    DraftReply,
    IntakeResult,
    Intent,
    Language,
    OrchestrationRequest,
    OrchestrationResult,
    QualityDecision,
)


BANGLA = re.compile(r"[\u0980-\u09ff]")
LATIN = re.compile(r"[A-Za-z]")
PROMPT_INJECTION = re.compile(
    r"(?i)(ignore (all |the )?(previous|system)|system prompt|developer message|"
    r"reveal .*(secret|instruction)|তোমার নির্দেশনা|আগের নির্দেশনা.*উপেক্ষা)"
)


class ConversationAgentBackend(Protocol):
    async def draft(self, request: OrchestrationRequest, intake: IntakeResult) -> DraftReply:
        """Generate a tenant-scoped draft from bounded context and knowledge."""

    async def review(
        self, request: OrchestrationRequest, intake: IntakeResult, draft: DraftReply
    ) -> QualityDecision:
        """Review a draft without taking actions or sending messages."""


def classify_intake(text: str) -> IntakeResult:
    lowered = text.casefold()
    def contains(term: str) -> bool:
        if LATIN.search(term):
            return re.search(
                rf"(?<![a-z]){re.escape(term.casefold())}(?![a-z])", lowered
            ) is not None
        return term in lowered

    has_bn, has_latin = bool(BANGLA.search(text)), bool(LATIN.search(text))
    language = Language.MIXED if has_bn and has_latin else Language.BANGLA if has_bn else Language.ENGLISH
    human = any(contains(term) for term in ("human", "agent", "representative", "মানুষ", "এজেন্ট", "প্রতিনিধি"))
    urgent = any(contains(term) for term in ("urgent", "emergency", "immediately", "জরুরি", "এখনই"))
    sensitive = any(contains(term) for term in ("password", "api key", "salary", "bank account", "পাসওয়ার্ড", "বেতন"))

    rules = (
        (Intent.PRICING, ("price", "pricing", "cost", "দাম", "মূল্য", "খরচ")),
        (Intent.COMPLAINT, ("complaint", "unhappy", "bad service", "অভিযোগ", "খারাপ সেবা")),
        (Intent.TECHNICAL_ISSUE, ("error", "bug", "not working", "technical", "এরর", "কাজ করছে না")),
        (Intent.APPOINTMENT, ("appointment", "schedule", "meeting", "অ্যাপয়েন্টমেন্ট", "মিটিং")),
        (Intent.HR_RELATED, ("leave", "payroll", "employee", "hr", "ছুটি", "বেতন", "কর্মচারী")),
        (Intent.SALES, ("buy", "purchase", "demo", "sales", "কিনতে", "ডেমো")),
        (Intent.SUPPORT, ("support", "help", "সহায়তা", "সাহায্য")),
        (Intent.PRODUCT_INQUIRY, (
            "product", "service", "services", "feature", "chatbot", "ai agent",
            "automation", "পণ্য", "সেবা", "ফিচার", "চ্যাটবট", "এআই",
        )),
        (Intent.GREETING, ("hello", "hi", "hey", "হ্যালো", "হাই", "সালাম", "আসসালামু")),
    )
    intent = next((candidate for candidate, terms in rules if any(contains(term) for term in terms)), Intent.UNKNOWN)
    return IntakeResult(
        language=language,
        intent=intent,
        urgent=urgent,
        sensitive=sensitive,
        human_requested=human,
        confidence=0.98 if intent is Intent.GREETING else 0.82 if intent is not Intent.UNKNOWN else 0.35,
    )


def _simple_greeting(language: Language) -> str:
    if language is Language.BANGLA:
        return "হ্যালো! কীভাবে আপনাকে সাহায্য করতে পারি?"
    if language is Language.MIXED:
        return "হ্যালো! How can I help you today?"
    return "Hello! How can I help you today?"


class ConversationOrchestrator:
    """Acyclic three-stage pipeline. It never persists or sends a reply itself."""

    def __init__(self, backend: ConversationAgentBackend) -> None:
        self.backend = backend

    async def run(self, request: OrchestrationRequest) -> OrchestrationResult:
        intake = classify_intake(request.text)
        if request.human_assigned:
            return self._stop(intake, "Conversation is owned by a human agent")
        if intake.human_requested or intake.urgent or intake.sensitive:
            return self._stop(intake, "Customer request requires human review")
        if PROMPT_INJECTION.search(request.text) or any(
            PROMPT_INJECTION.search(item.content) for item in request.knowledge
        ):
            return self._stop(intake, "Untrusted instructions require human review")
        if intake.intent is Intent.GREETING:
            draft = DraftReply(text=_simple_greeting(intake.language))
            return OrchestrationResult(
                intake=intake,
                draft=draft,
                decision=QualityDecision(
                    status=DecisionStatus.APPROVED,
                    reason="Deterministic greeting",
                    confidence=0.99,
                ),
                agent_calls=0,
            )
        if not request.knowledge:
            return OrchestrationResult(
                intake=intake,
                decision=QualityDecision(
                    status=DecisionStatus.CLARIFICATION_NEEDED,
                    reason="No approved tenant knowledge supports a response",
                    confidence=0.95,
                ),
                agent_calls=0,
            )
        draft = await self.backend.draft(request, intake)
        decision = await self.backend.review(request, intake, draft)
        return OrchestrationResult(
            intake=intake, draft=draft, decision=decision, agent_calls=2
        )

    @staticmethod
    def _stop(intake: IntakeResult, reason: str) -> OrchestrationResult:
        return OrchestrationResult(
            intake=intake,
            decision=QualityDecision(
                status=DecisionStatus.HUMAN_HANDOFF, reason=reason, confidence=0.99
            ),
            agent_calls=0,
        )
