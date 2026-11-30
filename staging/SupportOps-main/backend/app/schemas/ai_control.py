from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.ai_control import AIAutonomyLevel


class WorkspaceAISettingsUpdate(BaseModel):
    display_name: str = Field(default="SupGent AI", min_length=2, max_length=120)
    enabled_for_new_conversations: bool = True
    default_autonomy_level: AIAutonomyLevel = AIAutonomyLevel.APPROVAL_GATED
    tone: str = Field(default="professional", min_length=2, max_length=80)
    primary_language: str = Field(default="English", min_length=2, max_length=40)
    response_style: str = Field(default="concise", min_length=2, max_length=80)
    require_citations_when_available: bool = True
    max_tool_iterations: int = Field(default=5, ge=1, le=20)
    max_runtime_seconds: int = Field(default=60, ge=5, le=300)
    allow_proactive_messages: bool = False


class WorkspaceAISettingsRead(WorkspaceAISettingsUpdate):
    id: UUID | None = None
    tenant_id: UUID
    workspace_ai_enabled: bool
    effective_enabled: bool
    effective_ai_mode: str
    blocking_reason: str | None = None
    configured_at: datetime | None = None
    master_ai_state_acknowledged_at: datetime | None = None
    ready: bool
    reason: str

    model_config = ConfigDict(from_attributes=True, use_enum_values=True)


class ActionPolicyUpdate(BaseModel):
    autonomy_level: AIAutonomyLevel
    is_enabled: bool = True
    approval_required: bool | None = None
    approval_threshold: float | None = Field(default=None, ge=0.0, le=1.0)


class ActionPolicyRead(BaseModel):
    id: UUID | None = None
    tenant_id: UUID
    action_type: str
    autonomy_level: AIAutonomyLevel
    is_enabled: bool
    approval_required: bool
    approval_threshold: float | None = None
    effective_autonomy_level: AIAutonomyLevel
    effective_enabled: bool
    effective_ai_mode: str
    reason: str

    model_config = ConfigDict(from_attributes=True, use_enum_values=True)


class HandoffPolicyUpdate(BaseModel):
    enabled: bool = True
    handoff_on_customer_request: bool = True
    handoff_on_tool_failure: bool = True
    handoff_on_ai_error: bool = True
    handoff_on_approval_required: bool = True
    low_confidence_threshold: float = Field(default=0.65, ge=0.0, le=1.0)
    default_queue_id: UUID | None = None
    notes: str | None = Field(default=None, max_length=1000)


class HandoffPolicyRead(HandoffPolicyUpdate):
    id: UUID | None = None
    tenant_id: UUID
    default_queue_name: str | None = None
    configured_at: datetime | None = None
    ready: bool
    reason: str

    model_config = ConfigDict(from_attributes=True)


class HandoffDecisionRead(BaseModel):
    required: bool
    reason: str
    target_queue_id: UUID | None = None
    target_queue_name: str | None = None
    urgency: str = "normal"
