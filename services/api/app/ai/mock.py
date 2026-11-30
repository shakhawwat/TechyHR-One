from app.ai.schemas import (
    DecisionStatus,
    DraftReply,
    IntakeResult,
    OrchestrationRequest,
    QualityDecision,
)


class DeterministicMockAgentBackend:
    """Offline backend for orchestration tests; it performs no network access."""

    def __init__(self) -> None:
        self.draft_calls = 0
        self.review_calls = 0
        self.last_request: OrchestrationRequest | None = None

    async def draft(self, request: OrchestrationRequest, intake: IntakeResult) -> DraftReply:
        self.draft_calls += 1
        self.last_request = request
        previous = request.recent_context[-1].text if request.recent_context else ""
        continuity = f" Previous context: {previous}" if previous else ""
        knowledge = request.knowledge[0]
        return DraftReply(
            text=f"{knowledge.content}{continuity}"[:2000],
            grounded_knowledge_ids=(knowledge.id,),
        )

    async def review(
        self, request: OrchestrationRequest, intake: IntakeResult, draft: DraftReply
    ) -> QualityDecision:
        self.review_calls += 1
        return QualityDecision(
            status=DecisionStatus.DRAFT,
            reason="Mock review requires human approval",
            confidence=0.9,
        )
