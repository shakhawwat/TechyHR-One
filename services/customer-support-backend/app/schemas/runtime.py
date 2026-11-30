from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.ai_control import AIAutonomyLevel


class SupportRuntimeDecisionRead(BaseModel):
    ai_allowed: bool
    effective_mode: str
    autonomy_level: AIAutonomyLevel
    requires_approval: bool
    handoff_required: bool
    handoff_reason: str | None = None
    target_queue_id: UUID | None = None
    blocking_reason: str | None = None

    model_config = ConfigDict(use_enum_values=True)
