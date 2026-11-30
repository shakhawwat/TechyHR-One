from types import SimpleNamespace

from app.models.subscription import SubscriptionPlan, SubscriptionStatus
from app.models.support_channel import SupportChannelStatus, SupportChannelType
from app.models.support_queue import QueueAIHandlingMode
from app.services.ai_configuration import AIConfigurationService
from app.services.entitlements import EntitlementService


def _subscription(plan=SubscriptionPlan.BUSINESS):
    return SimpleNamespace(
        plan=plan,
        status=SubscriptionStatus.ACTIVE,
        trial_ends_at=None,
    )


def _tenant(ai_enabled=True):
    return SimpleNamespace(ai_enabled=ai_enabled)


def _channel(status=SupportChannelStatus.CONNECTED, is_enabled=True):
    return SimpleNamespace(
        type=SupportChannelType.WEB_CHAT,
        status=status,
        is_enabled=is_enabled,
    )


def _queue(mode=QueueAIHandlingMode.AI_ALLOWED):
    return SimpleNamespace(ai_handling_mode=mode)


def test_ai_handling_allows_eligible_workspace_channel_and_queue() -> None:
    decision = AIConfigurationService.resolve_ai_handling(
        tenant=_tenant(),
        channel=_channel(),
        queue=_queue(),
        subscription=_subscription(),
    )

    assert decision.allowed is True
    assert decision.effective_mode == "ai_enabled"
    assert decision.reason == "allowed"


def test_ai_handling_blocks_workspace_shutdown() -> None:
    decision = AIConfigurationService.resolve_ai_handling(
        tenant=_tenant(ai_enabled=False),
        channel=_channel(),
        queue=_queue(),
        subscription=_subscription(),
    )

    assert decision.allowed is False
    assert decision.effective_mode == "human_only"
    assert decision.reason == "workspace_ai_disabled"


def test_ai_handling_blocks_queue_human_only() -> None:
    decision = AIConfigurationService.resolve_ai_handling(
        tenant=_tenant(),
        channel=_channel(),
        queue=_queue(QueueAIHandlingMode.HUMAN_ONLY),
        subscription=_subscription(),
    )

    assert decision.allowed is False
    assert decision.reason == "queue_human_only"


def test_ai_handling_blocks_disconnected_channel() -> None:
    decision = AIConfigurationService.resolve_ai_handling(
        tenant=_tenant(),
        channel=_channel(status=SupportChannelStatus.DISCONNECTED),
        queue=_queue(),
        subscription=_subscription(),
    )

    assert decision.allowed is False
    assert decision.reason == "channel_not_connected"


def test_ai_handling_blocks_disabled_channel() -> None:
    decision = AIConfigurationService.resolve_ai_handling(
        tenant=_tenant(),
        channel=_channel(is_enabled=False),
        queue=_queue(),
        subscription=_subscription(),
    )

    assert decision.allowed is False
    assert decision.reason == "channel_disabled"


def test_ai_handling_blocks_plan_without_basic_ai(
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        EntitlementService,
        "is_entitled",
        staticmethod(lambda subscription, capability: False),
    )

    decision = AIConfigurationService.resolve_ai_handling(
        tenant=_tenant(),
        channel=_channel(),
        queue=_queue(),
        subscription=_subscription(),
    )

    assert decision.allowed is False
    assert decision.reason == "plan_restricted"
