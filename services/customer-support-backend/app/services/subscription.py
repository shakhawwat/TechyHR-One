from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.subscription import (
    Subscription,
    SubscriptionPlan,
    SubscriptionStatus,
)
from app.schemas.commercial import SubscriptionRead, trial_days_remaining


TRIAL_LENGTH_DAYS = 14


class SubscriptionService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_subscription(
        self,
        *,
        tenant_id: uuid.UUID,
    ) -> Subscription | None:
        result = await self.session.execute(
            select(Subscription)
            .where(Subscription.tenant_id == tenant_id)
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def ensure_business_trial(
        self,
        *,
        tenant_id: uuid.UUID,
        now: datetime | None = None,
    ) -> Subscription:
        existing = await self.get_subscription(tenant_id=tenant_id)
        if existing is not None:
            return existing

        started_at = now or datetime.now(UTC)
        subscription = Subscription(
            tenant_id=tenant_id,
            plan=SubscriptionPlan.BUSINESS,
            status=SubscriptionStatus.TRIALING,
            trial_started_at=started_at,
            trial_ends_at=started_at + timedelta(days=TRIAL_LENGTH_DAYS),
            current_period_start=started_at,
            current_period_end=started_at + timedelta(days=TRIAL_LENGTH_DAYS),
            cancel_at_period_end=False,
            billing_provider=None,
            billing_customer_id=None,
            billing_subscription_id=None,
        )
        self.session.add(subscription)
        await self.session.flush()
        return subscription

    @staticmethod
    def to_read(subscription: Subscription) -> SubscriptionRead:
        return SubscriptionRead.model_validate(
            {
                "id": subscription.id,
                "tenant_id": subscription.tenant_id,
                "plan": subscription.plan,
                "status": subscription.status,
                "trial_started_at": subscription.trial_started_at,
                "trial_ends_at": subscription.trial_ends_at,
                "trial_days_remaining": trial_days_remaining(
                    subscription.trial_ends_at
                ),
                "current_period_start": subscription.current_period_start,
                "current_period_end": subscription.current_period_end,
                "cancel_at_period_end": subscription.cancel_at_period_end,
                "billing_provider": subscription.billing_provider,
                "billing_customer_id": subscription.billing_customer_id,
                "billing_subscription_id": subscription.billing_subscription_id,
                "created_at": subscription.created_at,
                "updated_at": subscription.updated_at,
            }
        )
