from app.models.subscription import SubscriptionPlan
from app.services.entitlements import EntitlementService


def test_entitlement_resolution_for_starter() -> None:
    resolved = EntitlementService.resolve_for_plan(SubscriptionPlan.STARTER)

    assert resolved.plan == SubscriptionPlan.STARTER
    assert resolved.entitlements["web_chat"] is True
    assert resolved.entitlements["advanced_routing"] is False
    assert resolved.entitlements["sso"] is False
    assert resolved.limits["human_agents"] == 3
    assert resolved.limits["ai_resolutions_monthly"] == 500


def test_entitlement_resolution_for_business() -> None:
    resolved = EntitlementService.resolve_for_plan(SubscriptionPlan.BUSINESS)

    assert resolved.plan == SubscriptionPlan.BUSINESS
    assert resolved.entitlements["web_chat"] is True
    assert resolved.entitlements["email"] is True
    assert resolved.entitlements["advanced_routing"] is True
    assert resolved.entitlements["custom_handoff"] is True
    assert resolved.entitlements["sso"] is False
    assert resolved.limits["human_agents"] == 10
    assert resolved.limits["ai_resolutions_monthly"] == 3000


def test_entitlement_resolution_for_enterprise() -> None:
    resolved = EntitlementService.resolve_for_plan(SubscriptionPlan.ENTERPRISE)

    assert resolved.plan == SubscriptionPlan.ENTERPRISE
    assert resolved.entitlements["web_chat"] is True
    assert resolved.entitlements["email"] is True
    assert resolved.entitlements["advanced_routing"] is True
    assert resolved.entitlements["sso"] is True
    assert resolved.entitlements["scim"] is True
    assert resolved.entitlements["custom_integrations"] is True
    assert resolved.limits["human_agents"] is None
    assert resolved.limits["ai_resolutions_monthly"] is None
