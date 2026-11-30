from __future__ import annotations

from app.models.ai_control import AIAutonomyLevel
from app.models.support_channel import SupportChannel
from app.models.support_queue import SupportQueue
from app.models.tenant import Tenant
from app.schemas.runtime import SupportRuntimeDecisionRead
from app.services.ai_configuration import AIConfigurationService
from app.services.subscription import SubscriptionService


HUMAN_ONLY_MODE = "human_only"


class SupportRuntimeDecisionService:
    def __init__(
        self,
        session,
    ) -> None:
        self.session = session
        self.ai_configuration = AIConfigurationService(session)

    async def decide(
        self,
        *,
        tenant: Tenant,
        action_type: str,
        channel: SupportChannel | None = None,
        queue: SupportQueue | None = None,
        handoff_trigger: str | None = None,
        confidence: float | None = None,
    ) -> SupportRuntimeDecisionRead:
        subscription = await SubscriptionService(
            self.session
        ).ensure_business_trial(
            tenant_id=tenant.id,
        )
        await self.session.flush()

        base_decision = AIConfigurationService.resolve_ai_handling(
            tenant=tenant,
            channel=channel,
            queue=queue,
            subscription=subscription,
        )
        if not base_decision.allowed:
            return self._blocked(
                reason=base_decision.reason,
            )

        settings = await self.ai_configuration.get_effective_ai_configuration(
            tenant=tenant,
        )
        if not settings.ready:
            return self._blocked(
                reason="ai_not_configured",
            )
        if not settings.effective_enabled:
            return self._blocked(
                reason=settings.blocking_reason
                or "workspace_ai_disabled",
            )

        action_decision = await self.ai_configuration.resolve_action_autonomy(
            tenant=tenant,
            action_type=action_type,
            queue=queue,
        )
        if not action_decision.effective_enabled:
            return self._blocked(
                reason=action_decision.reason,
            )

        autonomy = AIAutonomyLevel(
            action_decision.effective_autonomy_level,
        )
        requires_approval = (
            autonomy == AIAutonomyLevel.DRAFT
            or (
                action_decision.approval_required
                and autonomy == AIAutonomyLevel.APPROVAL_GATED
            )
        )

        trigger = handoff_trigger
        if trigger is None and requires_approval:
            trigger = "approval_required"

        if trigger is not None:
            handoff = await self.ai_configuration.resolve_handoff_policy(
                tenant_id=tenant.id,
                trigger=trigger,
                confidence=confidence,
            )
            if handoff.required:
                return SupportRuntimeDecisionRead(
                    ai_allowed=False,
                    effective_mode=HUMAN_ONLY_MODE,
                    autonomy_level=autonomy,
                    requires_approval=False,
                    handoff_required=True,
                    handoff_reason=handoff.reason,
                    target_queue_id=handoff.target_queue_id,
                    blocking_reason="handoff_required",
                )

        return SupportRuntimeDecisionRead(
            ai_allowed=True,
            effective_mode=autonomy.value,
            autonomy_level=autonomy,
            requires_approval=requires_approval,
            handoff_required=False,
            handoff_reason=None,
            target_queue_id=None,
            blocking_reason=None,
        )

    @staticmethod
    def _blocked(
        *,
        reason: str,
    ) -> SupportRuntimeDecisionRead:
        return SupportRuntimeDecisionRead(
            ai_allowed=False,
            effective_mode=HUMAN_ONLY_MODE,
            autonomy_level=AIAutonomyLevel.SUGGEST_ONLY,
            requires_approval=False,
            handoff_required=reason == "handoff_required",
            handoff_reason=None,
            target_queue_id=None,
            blocking_reason=reason,
        )
