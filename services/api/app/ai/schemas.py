from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ImmutableModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


class Language(StrEnum):
    BANGLA = "bn"
    ENGLISH = "en"
    MIXED = "mixed"


class Intent(StrEnum):
    GREETING = "greeting"
    PRODUCT_INQUIRY = "product_inquiry"
    PRICING = "pricing"
    SALES = "sales"
    SUPPORT = "support"
    COMPLAINT = "complaint"
    HR_RELATED = "hr_related"
    TECHNICAL_ISSUE = "technical_issue"
    APPOINTMENT = "appointment"
    UNKNOWN = "unknown"


class DecisionStatus(StrEnum):
    DRAFT = "draft"
    APPROVED = "approved"
    CLARIFICATION_NEEDED = "clarification_needed"
    HUMAN_HANDOFF = "human_handoff"


class ConversationTurn(ImmutableModel):
    role: str = Field(pattern="^(customer|assistant|human_agent)$")
    text: str = Field(min_length=1, max_length=4096)


class KnowledgeItem(ImmutableModel):
    id: UUID
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=4000)
    category: str = Field(min_length=1, max_length=64)


class HandoverRule(ImmutableModel):
    id: UUID
    name: str = Field(min_length=1, max_length=200)
    priority: int = Field(ge=1, le=10000)
    match_type: str
    match_conditions: dict[str, object]
    action: str = "human_handoff"
    target_department: str | None = None


class ProviderUsage(ImmutableModel):
    provider: str = Field(min_length=1, max_length=32)
    model: str = Field(min_length=1, max_length=128)
    prompt_tokens: int = Field(ge=0)
    completion_tokens: int = Field(ge=0)
    total_tokens: int = Field(ge=0)
    latency_ms: int = Field(ge=0)
    estimated_cost_usd: float = Field(ge=0)


class OrchestrationRequest(ImmutableModel):
    tenant_id: UUID
    conversation_id: UUID
    incoming_message_id: UUID
    provider_message_id: str = Field(min_length=1, max_length=255)
    text: str = Field(min_length=1, max_length=4096)
    recent_context: tuple[ConversationTurn, ...] = Field(default=(), max_length=8)
    knowledge: tuple[KnowledgeItem, ...] = Field(default=(), max_length=6)
    handover_rules: tuple[HandoverRule, ...] = Field(default=(), max_length=100)
    unresolved_count: int = Field(default=0, ge=0, le=100)
    failure_count: int = Field(default=0, ge=0, le=100)
    human_assigned: bool = False

    @field_validator("text")
    @classmethod
    def normalize_text(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if not normalized:
            raise ValueError("message text cannot be blank")
        return normalized


class IntakeResult(ImmutableModel):
    language: Language
    intent: Intent
    urgent: bool = False
    sensitive: bool = False
    human_requested: bool = False
    entities: dict[str, str] = Field(default_factory=dict)
    confidence: float = Field(ge=0, le=1)


class DraftReply(ImmutableModel):
    text: str = Field(min_length=1, max_length=2000)
    grounded_knowledge_ids: tuple[UUID, ...] = ()
    usage: ProviderUsage | None = None


class QualityDecision(ImmutableModel):
    status: DecisionStatus
    reason: str = Field(min_length=1, max_length=300)
    confidence: float = Field(ge=0, le=1)
    usage: ProviderUsage | None = None


class OrchestrationResult(ImmutableModel):
    intake: IntakeResult
    draft: DraftReply | None = None
    decision: QualityDecision
    agent_calls: int = Field(ge=0, le=3)
    matched_rule_id: UUID | None = None
    conversation_summary: str | None = Field(default=None, max_length=1000)

    @property
    def usage(self) -> tuple[ProviderUsage, ...]:
        values = []
        if self.draft and self.draft.usage:
            values.append(self.draft.usage)
        if self.decision.usage:
            values.append(self.decision.usage)
        return tuple(values)
