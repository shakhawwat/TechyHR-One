from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BusinessRuleError, ResourceNotFoundError
from app.models.ai_control import (
    AIAutonomyLevel,
    HandoffPolicy,
    WorkspaceAIActionPolicy,
    WorkspaceAISettings,
)
from app.models.support_queue import QueueAIHandlingMode, SupportQueue
from app.models.subscription import Subscription
from app.models.support_channel import SupportChannel, SupportChannelStatus
from app.models.tenant import Tenant
from app.schemas.ai_control import (
    ActionPolicyRead,
    ActionPolicyUpdate,
    HandoffDecisionRead,
    HandoffPolicyRead,
    HandoffPolicyUpdate,
    WorkspaceAISettingsRead,
    WorkspaceAISettingsUpdate,
)
from app.schemas.commercial import (
    AIHandlingDecisionRead,
    QueueAIConfigurationRead,
    WorkspaceAIConfigurationRead,
)
from app.services.approval_action_types import normalize_approval_action_type
from app.services.entitlements import EntitlementService
from app.services.subscription import SubscriptionService


AI_MODE_ENABLED = "ai_enabled"
AI_MODE_HUMAN_ONLY = "human_only"

SUPPORTED_AI_ACTION_TYPES = {
    "order_tracking",
    "faq",
    "address_change",
    "refund_recommendation",
    "return_replacement_recommendation",
    "payment_issue_recommendation",
    "cancellation_recommendation",
    "escalation_handoff",
    "draft_review",
    "account_deletion",
}

DEFAULT_ACTION_AUTONOMY: dict[str, AIAutonomyLevel] = {
    "order_tracking": AIAutonomyLevel.AUTONOMOUS,
    "faq": AIAutonomyLevel.AUTONOMOUS,
    "address_change": AIAutonomyLevel.APPROVAL_GATED,
    "refund_recommendation": AIAutonomyLevel.APPROVAL_GATED,
    "return_replacement_recommendation": AIAutonomyLevel.APPROVAL_GATED,
    "payment_issue_recommendation": AIAutonomyLevel.APPROVAL_GATED,
    "cancellation_recommendation": AIAutonomyLevel.APPROVAL_GATED,
    "escalation_handoff": AIAutonomyLevel.APPROVAL_GATED,
    "draft_review": AIAutonomyLevel.DRAFT,
    "account_deletion": AIAutonomyLevel.SUGGEST_ONLY,
}

APPROVAL_GATED_LEVELS = {
    AIAutonomyLevel.APPROVAL_GATED,
}


class AIConfigurationService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_effective_ai_configuration(
        self,
        *,
        tenant: Tenant,
    ) -> WorkspaceAISettingsRead:
        settings = await self._get_settings(
            tenant.id,
        )
        return self._settings_read(
            tenant=tenant,
            settings=settings,
        )

    async def update_ai_settings(
        self,
        *,
        tenant: Tenant,
        payload: WorkspaceAISettingsUpdate,
    ) -> WorkspaceAISettingsRead:
        settings = await self._get_settings(
            tenant.id,
        )
        now = datetime.now(UTC)

        if settings is None:
            settings = WorkspaceAISettings(
                tenant_id=tenant.id,
            )
            self.session.add(settings)

        settings.display_name = payload.display_name.strip()
        settings.enabled_for_new_conversations = (
            payload.enabled_for_new_conversations
        )
        settings.default_autonomy_level = payload.default_autonomy_level
        settings.tone = payload.tone.strip()
        settings.primary_language = payload.primary_language.strip()
        settings.response_style = payload.response_style.strip()
        settings.require_citations_when_available = (
            payload.require_citations_when_available
        )
        settings.max_tool_iterations = payload.max_tool_iterations
        settings.max_runtime_seconds = payload.max_runtime_seconds
        settings.allow_proactive_messages = payload.allow_proactive_messages
        settings.master_ai_state_acknowledged_at = now
        settings.configured_at = now

        await self.session.commit()
        await self.session.refresh(settings)
        return self._settings_read(
            tenant=tenant,
            settings=settings,
        )

    async def list_action_policies(
        self,
        *,
        tenant: Tenant,
        queue: SupportQueue | None = None,
    ) -> list[ActionPolicyRead]:
        rows = await self._list_action_policy_rows(
            tenant.id,
        )
        by_action = {
            row.action_type: row
            for row in rows
        }

        return [
            await self.resolve_action_autonomy(
                tenant=tenant,
                action_type=action_type,
                queue=queue,
                policy=by_action.get(action_type),
            )
            for action_type in sorted(SUPPORTED_AI_ACTION_TYPES)
        ]

    async def update_action_policy(
        self,
        *,
        tenant: Tenant,
        action_type: str,
        payload: ActionPolicyUpdate,
    ) -> ActionPolicyRead:
        normalized_action_type = self.normalize_action_type(
            action_type,
        )
        await self._ensure_advanced_autonomy_entitlement(
            tenant.id,
        )

        policy = await self._get_action_policy(
            tenant.id,
            normalized_action_type,
        )
        if policy is None:
            policy = WorkspaceAIActionPolicy(
                tenant_id=tenant.id,
                action_type=normalized_action_type,
            )
            self.session.add(policy)

        policy.autonomy_level = payload.autonomy_level
        policy.is_enabled = payload.is_enabled
        policy.approval_required = (
            payload.approval_required
            if payload.approval_required is not None
            else self.default_approval_required(payload.autonomy_level)
        )
        policy.approval_threshold = payload.approval_threshold

        await self.session.commit()
        await self.session.refresh(policy)
        return await self.resolve_action_autonomy(
            tenant=tenant,
            action_type=normalized_action_type,
            policy=policy,
        )

    async def resolve_action_autonomy(
        self,
        *,
        tenant: Tenant,
        action_type: str,
        queue: SupportQueue | None = None,
        policy: WorkspaceAIActionPolicy | None = None,
    ) -> ActionPolicyRead:
        normalized_action_type = self.normalize_action_type(
            action_type,
        )
        if policy is None:
            policy = await self._get_action_policy(
                tenant.id,
                normalized_action_type,
            )

        if policy is None:
            autonomy_level = DEFAULT_ACTION_AUTONOMY[
                normalized_action_type
            ]
            is_enabled = True
            approval_required = self.default_approval_required(
                autonomy_level,
            )
            approval_threshold = None
            policy_id = None
        else:
            autonomy_level = policy.autonomy_level
            is_enabled = policy.is_enabled
            approval_required = policy.approval_required
            approval_threshold = (
                float(policy.approval_threshold)
                if policy.approval_threshold is not None
                else None
            )
            policy_id = policy.id

        reason = "allowed"
        effective_enabled = True
        effective_autonomy = autonomy_level

        if not tenant.ai_enabled:
            reason = "workspace_ai_disabled"
            effective_enabled = False
            effective_autonomy = AIAutonomyLevel.SUGGEST_ONLY
        elif queue is not None and queue.ai_handling_mode == QueueAIHandlingMode.HUMAN_ONLY:
            reason = "queue_human_only"
            effective_enabled = False
            effective_autonomy = AIAutonomyLevel.SUGGEST_ONLY
        elif not is_enabled:
            reason = "action_disabled"
            effective_enabled = False
            effective_autonomy = AIAutonomyLevel.SUGGEST_ONLY
        else:
            subscription = await self._get_subscription(
                tenant.id,
            )
            if not EntitlementService.is_entitled(subscription, "basic_ai"):
                reason = "plan_restricted"
                effective_enabled = False
                effective_autonomy = AIAutonomyLevel.SUGGEST_ONLY

        return ActionPolicyRead(
            id=policy_id,
            tenant_id=tenant.id,
            action_type=normalized_action_type,
            autonomy_level=autonomy_level,
            is_enabled=is_enabled,
            approval_required=approval_required,
            approval_threshold=approval_threshold,
            effective_autonomy_level=effective_autonomy,
            effective_enabled=effective_enabled,
            effective_ai_mode=(
                AI_MODE_ENABLED
                if effective_enabled
                else AI_MODE_HUMAN_ONLY
            ),
            reason=reason,
        )

    async def should_require_approval(
        self,
        *,
        tenant: Tenant,
        action_type: str,
        queue: SupportQueue | None = None,
    ) -> bool:
        decision = await self.resolve_action_autonomy(
            tenant=tenant,
            action_type=action_type,
            queue=queue,
        )
        return (
            decision.effective_enabled
            and decision.approval_required
            and decision.effective_autonomy_level
            == AIAutonomyLevel.APPROVAL_GATED
        )

    async def get_handoff_policy(
        self,
        *,
        tenant_id: uuid.UUID,
    ) -> HandoffPolicyRead:
        policy = await self._get_handoff_policy(
            tenant_id,
        )
        return await self._handoff_read(
            tenant_id=tenant_id,
            policy=policy,
        )

    async def update_handoff_policy(
        self,
        *,
        tenant_id: uuid.UUID,
        payload: HandoffPolicyUpdate,
    ) -> HandoffPolicyRead:
        await self._ensure_handoff_entitlement(
            tenant_id,
        )
        queue = None
        if payload.default_queue_id is not None:
            queue = await self.get_queue(
                payload.default_queue_id,
            )
            if queue is None:
                raise ResourceNotFoundError(
                    "Support queue not found.",
                )
            if queue.tenant_id != tenant_id:
                raise ResourceNotFoundError(
                    "Support queue not found.",
                )
            if not queue.is_active:
                raise BusinessRuleError(
                    "Default handoff queue must be active.",
                )

        policy = await self._get_handoff_policy(
            tenant_id,
        )
        if policy is None:
            policy = HandoffPolicy(
                tenant_id=tenant_id,
            )
            self.session.add(policy)

        policy.enabled = payload.enabled
        policy.handoff_on_customer_request = (
            payload.handoff_on_customer_request
        )
        policy.handoff_on_tool_failure = payload.handoff_on_tool_failure
        policy.handoff_on_ai_error = payload.handoff_on_ai_error
        policy.handoff_on_approval_required = (
            payload.handoff_on_approval_required
        )
        policy.low_confidence_threshold = payload.low_confidence_threshold
        policy.default_queue_id = payload.default_queue_id
        policy.notes = payload.notes
        policy.configured_at = datetime.now(UTC)

        await self.session.commit()
        await self.session.refresh(policy)
        return await self._handoff_read(
            tenant_id=tenant_id,
            policy=policy,
            default_queue=queue,
        )

    async def resolve_handoff_policy(
        self,
        *,
        tenant_id: uuid.UUID,
        trigger: str,
        confidence: float | None = None,
    ) -> HandoffDecisionRead:
        policy = await self._get_handoff_policy(
            tenant_id,
        )
        if policy is None or not policy.enabled:
            return HandoffDecisionRead(
                required=False,
                reason="handoff_not_configured",
            )

        normalized_trigger = trigger.strip().lower()
        required = False
        reason = "no_handoff"

        if (
            normalized_trigger == "customer_requests_human"
            and policy.handoff_on_customer_request
        ):
            required = True
            reason = "customer_requests_human"
        elif (
            normalized_trigger == "tool_failure"
            and policy.handoff_on_tool_failure
        ):
            required = True
            reason = "tool_failure"
        elif (
            normalized_trigger == "ai_error"
            and policy.handoff_on_ai_error
        ):
            required = True
            reason = "ai_error"
        elif (
            normalized_trigger == "approval_required"
            and policy.handoff_on_approval_required
        ):
            required = True
            reason = "approval_required"
        elif (
            normalized_trigger == "low_confidence"
            and confidence is not None
            and confidence < float(policy.low_confidence_threshold)
        ):
            required = True
            reason = "low_confidence"

        queue = (
            await self.session.get(
                SupportQueue,
                policy.default_queue_id,
            )
            if policy.default_queue_id is not None
            else None
        )
        return HandoffDecisionRead(
            required=required,
            reason=reason,
            target_queue_id=(
                policy.default_queue_id
                if required
                else None
            ),
            target_queue_name=(
                queue.name
                if required and queue is not None
                else None
            ),
            urgency=(
                "high"
                if reason in {"ai_error", "tool_failure"}
                else "normal"
            ),
        )

    async def update_workspace_ai(
        self,
        *,
        tenant: Tenant,
        ai_enabled: bool,
    ) -> WorkspaceAIConfigurationRead:
        tenant.ai_enabled = ai_enabled
        await self.session.commit()
        await self.session.refresh(tenant)
        return self.workspace_read(tenant)

    async def update_queue_ai(
        self,
        *,
        queue: SupportQueue,
        mode: QueueAIHandlingMode,
    ) -> QueueAIConfigurationRead:
        queue.ai_handling_mode = mode
        await self.session.commit()
        await self.session.refresh(queue)
        return self.queue_read(queue.tenant, queue)

    @staticmethod
    def is_ai_enabled_for_workspace(tenant: Tenant) -> bool:
        return bool(tenant.ai_enabled)

    @staticmethod
    def is_ai_enabled_for_queue(
        tenant: Tenant,
        queue: SupportQueue,
    ) -> bool:
        return (
            AIConfigurationService.is_ai_enabled_for_workspace(tenant)
            and queue.ai_handling_mode == QueueAIHandlingMode.AI_ALLOWED
        )

    @staticmethod
    def resolve_ai_handling(
        *,
        tenant: Tenant,
        channel: SupportChannel | None,
        queue: SupportQueue | None,
        subscription: Subscription,
    ) -> AIHandlingDecisionRead:
        if not tenant.ai_enabled:
            return AIConfigurationService._decision("workspace_ai_disabled")

        if channel is not None:
            if not channel.is_enabled:
                return AIConfigurationService._decision("channel_disabled")
            if channel.status != SupportChannelStatus.CONNECTED:
                return AIConfigurationService._decision("channel_not_connected")

        if queue is not None and queue.ai_handling_mode == QueueAIHandlingMode.HUMAN_ONLY:
            return AIConfigurationService._decision("queue_human_only")

        if not EntitlementService.is_entitled(subscription, "basic_ai"):
            return AIConfigurationService._decision("plan_restricted")

        return AIConfigurationService._decision("allowed", allowed=True)

    @staticmethod
    def workspace_read(tenant: Tenant) -> WorkspaceAIConfigurationRead:
        ai_enabled = AIConfigurationService.is_ai_enabled_for_workspace(tenant)
        return WorkspaceAIConfigurationRead(
            tenant_id=tenant.id,
            ai_enabled=ai_enabled,
            effective_ai_mode=AI_MODE_ENABLED if ai_enabled else AI_MODE_HUMAN_ONLY,
            blocking_reason=None if ai_enabled else "workspace_ai_disabled",
        )

    @staticmethod
    def queue_read(
        tenant: Tenant,
        queue: SupportQueue,
    ) -> QueueAIConfigurationRead:
        queue_ai_enabled = AIConfigurationService.is_ai_enabled_for_queue(
            tenant,
            queue,
        )
        blocking_reason = None
        if not tenant.ai_enabled:
            blocking_reason = "workspace_ai_disabled"
        elif queue.ai_handling_mode == QueueAIHandlingMode.HUMAN_ONLY:
            blocking_reason = "queue_human_only"

        return QueueAIConfigurationRead(
            queue_id=queue.id,
            tenant_id=queue.tenant_id,
            ai_enabled=queue_ai_enabled,
            ai_handling_mode=queue.ai_handling_mode,
            effective_ai_mode=(
                AI_MODE_ENABLED if queue_ai_enabled else AI_MODE_HUMAN_ONLY
            ),
            blocking_reason=blocking_reason,
        )

    async def get_queue(
        self,
        queue_id: uuid.UUID,
    ) -> SupportQueue | None:
        return await self.session.get(SupportQueue, queue_id)

    @staticmethod
    def normalize_action_type(
        action_type: str,
    ) -> str:
        normalized = normalize_approval_action_type(
            action_type.strip().lower(),
        )
        if normalized not in SUPPORTED_AI_ACTION_TYPES:
            raise BusinessRuleError(
                "Unsupported AI action type.",
            )
        return normalized

    @staticmethod
    def default_approval_required(
        autonomy_level: AIAutonomyLevel,
    ) -> bool:
        return autonomy_level in APPROVAL_GATED_LEVELS

    async def is_ai_agent_ready(
        self,
        *,
        tenant_id: uuid.UUID,
    ) -> bool:
        settings = await self._get_settings(
            tenant_id,
        )
        return bool(
            settings is not None
            and settings.configured_at is not None
            and settings.master_ai_state_acknowledged_at is not None
            and settings.display_name.strip()
            and settings.tone.strip()
            and settings.primary_language.strip()
            and settings.response_style.strip()
            and settings.max_tool_iterations > 0
            and settings.max_runtime_seconds > 0
        )

    async def is_handoff_ready(
        self,
        *,
        tenant_id: uuid.UUID,
    ) -> bool:
        policy = await self._get_handoff_policy(
            tenant_id,
        )
        return bool(
            policy is not None
            and policy.configured_at is not None
        )

    async def _get_settings(
        self,
        tenant_id: uuid.UUID,
    ) -> WorkspaceAISettings | None:
        result = await self.session.execute(
            select(WorkspaceAISettings).where(
                WorkspaceAISettings.tenant_id == tenant_id,
            )
        )
        return result.scalar_one_or_none()

    async def _list_action_policy_rows(
        self,
        tenant_id: uuid.UUID,
    ) -> list[WorkspaceAIActionPolicy]:
        result = await self.session.execute(
            select(WorkspaceAIActionPolicy).where(
                WorkspaceAIActionPolicy.tenant_id == tenant_id,
            )
        )
        return list(result.scalars().all())

    async def _get_action_policy(
        self,
        tenant_id: uuid.UUID,
        action_type: str,
    ) -> WorkspaceAIActionPolicy | None:
        result = await self.session.execute(
            select(WorkspaceAIActionPolicy).where(
                WorkspaceAIActionPolicy.tenant_id == tenant_id,
                WorkspaceAIActionPolicy.action_type == action_type,
            )
        )
        return result.scalar_one_or_none()

    async def _get_handoff_policy(
        self,
        tenant_id: uuid.UUID,
    ) -> HandoffPolicy | None:
        result = await self.session.execute(
            select(HandoffPolicy).where(
                HandoffPolicy.tenant_id == tenant_id,
            )
        )
        return result.scalar_one_or_none()

    async def _get_subscription(
        self,
        tenant_id: uuid.UUID,
    ) -> Subscription:
        subscription = await SubscriptionService(
            self.session,
        ).get_subscription(
            tenant_id=tenant_id,
        )
        if subscription is not None:
            return subscription
        subscription = await SubscriptionService(
            self.session,
        ).ensure_business_trial(
            tenant_id=tenant_id,
        )
        await self.session.flush()
        return subscription

    async def _ensure_advanced_autonomy_entitlement(
        self,
        tenant_id: uuid.UUID,
    ) -> None:
        subscription = await self._get_subscription(
            tenant_id,
        )
        if not EntitlementService.is_entitled(subscription, "advanced_autonomy"):
            raise BusinessRuleError(
                "Your plan does not include advanced autonomy controls.",
            )

    async def _ensure_handoff_entitlement(
        self,
        tenant_id: uuid.UUID,
    ) -> None:
        subscription = await self._get_subscription(
            tenant_id,
        )
        capability = (
            "custom_handoff"
            if EntitlementService.is_entitled(subscription, "custom_handoff")
            else "basic_handoff"
        )
        if not EntitlementService.is_entitled(subscription, capability):
            raise BusinessRuleError(
                "Your plan does not include handoff controls.",
            )

    def _settings_read(
        self,
        *,
        tenant: Tenant,
        settings: WorkspaceAISettings | None,
    ) -> WorkspaceAISettingsRead:
        if settings is None:
            defaults = WorkspaceAISettingsUpdate()
            return WorkspaceAISettingsRead(
                tenant_id=tenant.id,
                workspace_ai_enabled=tenant.ai_enabled,
                effective_enabled=tenant.ai_enabled,
                effective_ai_mode=(
                    AI_MODE_ENABLED
                    if tenant.ai_enabled
                    else AI_MODE_HUMAN_ONLY
                ),
                blocking_reason=(
                    None
                    if tenant.ai_enabled
                    else "workspace_ai_disabled"
                ),
                ready=False,
                reason="not_configured",
                **defaults.model_dump(),
            )

        ready = bool(
            settings.configured_at is not None
            and settings.master_ai_state_acknowledged_at is not None
        )
        effective_enabled = (
            tenant.ai_enabled
            and settings.enabled_for_new_conversations
        )
        blocking_reason = None
        if not tenant.ai_enabled:
            blocking_reason = "workspace_ai_disabled"
        elif not settings.enabled_for_new_conversations:
            blocking_reason = "ai_disabled_for_new_conversations"

        return WorkspaceAISettingsRead(
            id=settings.id,
            tenant_id=tenant.id,
            display_name=settings.display_name,
            enabled_for_new_conversations=settings.enabled_for_new_conversations,
            default_autonomy_level=settings.default_autonomy_level,
            tone=settings.tone,
            primary_language=settings.primary_language,
            response_style=settings.response_style,
            require_citations_when_available=settings.require_citations_when_available,
            max_tool_iterations=settings.max_tool_iterations,
            max_runtime_seconds=settings.max_runtime_seconds,
            allow_proactive_messages=settings.allow_proactive_messages,
            workspace_ai_enabled=tenant.ai_enabled,
            effective_enabled=effective_enabled,
            effective_ai_mode=(
                AI_MODE_ENABLED
                if effective_enabled
                else AI_MODE_HUMAN_ONLY
            ),
            blocking_reason=blocking_reason,
            configured_at=settings.configured_at,
            master_ai_state_acknowledged_at=settings.master_ai_state_acknowledged_at,
            ready=ready,
            reason="ready" if ready else "not_configured",
        )

    async def _handoff_read(
        self,
        *,
        tenant_id: uuid.UUID,
        policy: HandoffPolicy | None,
        default_queue: SupportQueue | None = None,
    ) -> HandoffPolicyRead:
        if policy is None:
            return HandoffPolicyRead(
                tenant_id=tenant_id,
                ready=False,
                reason="not_configured",
            )

        queue = default_queue
        if queue is None and policy.default_queue_id is not None:
            queue = await self.session.get(
                SupportQueue,
                policy.default_queue_id,
            )
        ready = policy.configured_at is not None
        return HandoffPolicyRead(
            id=policy.id,
            tenant_id=tenant_id,
            enabled=policy.enabled,
            handoff_on_customer_request=policy.handoff_on_customer_request,
            handoff_on_tool_failure=policy.handoff_on_tool_failure,
            handoff_on_ai_error=policy.handoff_on_ai_error,
            handoff_on_approval_required=policy.handoff_on_approval_required,
            low_confidence_threshold=float(policy.low_confidence_threshold),
            default_queue_id=policy.default_queue_id,
            default_queue_name=queue.name if queue is not None else None,
            configured_at=policy.configured_at,
            notes=policy.notes,
            ready=ready,
            reason="ready" if ready else "not_configured",
        )

    @staticmethod
    def _decision(
        reason: str,
        *,
        allowed: bool = False,
    ) -> AIHandlingDecisionRead:
        return AIHandlingDecisionRead(
            allowed=allowed,
            effective_mode=AI_MODE_ENABLED if allowed else AI_MODE_HUMAN_ONLY,
            reason=reason,
        )
