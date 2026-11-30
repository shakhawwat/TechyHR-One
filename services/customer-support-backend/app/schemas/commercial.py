from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.subscription import SubscriptionPlan, SubscriptionStatus
from app.models.support_queue import QueueAIHandlingMode


class SubscriptionRead(BaseModel):
    id: UUID
    tenant_id: UUID
    plan: SubscriptionPlan
    status: SubscriptionStatus
    trial_started_at: datetime | None
    trial_ends_at: datetime | None
    trial_days_remaining: int | None
    current_period_start: datetime | None
    current_period_end: datetime | None
    cancel_at_period_end: bool
    billing_provider: str | None
    billing_customer_id: str | None
    billing_subscription_id: str | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(
        from_attributes=True,
        use_enum_values=True,
    )


class EntitlementRead(BaseModel):
    plan: SubscriptionPlan
    status: SubscriptionStatus
    subscription_status: SubscriptionStatus
    trial_ends_at: datetime | None
    trial_days_remaining: int | None
    entitlements: dict[str, bool]
    limits: dict[str, int | None]

    model_config = ConfigDict(use_enum_values=True)


class WorkspaceAIConfigurationRead(BaseModel):
    tenant_id: UUID
    ai_enabled: bool
    effective_ai_mode: str
    blocking_reason: str | None = None


class WorkspaceAIConfigurationUpdate(BaseModel):
    ai_enabled: bool


class QueueAIConfigurationUpdate(BaseModel):
    ai_handling_mode: QueueAIHandlingMode

    model_config = ConfigDict(use_enum_values=True)


class QueueAIConfigurationRead(BaseModel):
    queue_id: UUID
    tenant_id: UUID
    ai_enabled: bool
    ai_handling_mode: QueueAIHandlingMode
    effective_ai_mode: str
    blocking_reason: str | None = None

    model_config = ConfigDict(use_enum_values=True)


class AIHandlingDecisionRead(BaseModel):
    allowed: bool
    effective_mode: str
    reason: str


def trial_days_remaining(trial_ends_at: datetime | None) -> int | None:
    if trial_ends_at is None:
        return None

    now = datetime.now(UTC)
    if trial_ends_at.tzinfo is None:
        trial_ends_at = trial_ends_at.replace(tzinfo=UTC)

    seconds = (trial_ends_at - now).total_seconds()
    if seconds <= 0:
        return 0

    return max(1, int((seconds + 86399) // 86400))
