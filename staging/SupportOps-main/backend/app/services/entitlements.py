from __future__ import annotations

from dataclasses import dataclass

from app.models.subscription import (
    Subscription,
    SubscriptionPlan,
    SubscriptionStatus,
)
from app.schemas.commercial import EntitlementRead, trial_days_remaining


CapabilityMap = dict[str, bool]
LimitMap = dict[str, int | None]


@dataclass(frozen=True)
class PlanDefinition:
    entitlements: CapabilityMap
    limits: LimitMap


_STARTER_ENTITLEMENTS: CapabilityMap = {
    "web_chat": True,
    "email": True,
    "basic_ai": True,
    "basic_handoff": True,
    "advanced_autonomy": False,
    "basic_analytics": True,
    "simulations": True,
    "advanced_routing": False,
    "custom_handoff": False,
    "approvals": False,
    "sla_features": False,
    "advanced_analytics": False,
    "whatsapp": False,
    "messenger": False,
    "instagram": False,
    "sso": False,
    "scim": False,
    "custom_rbac": False,
    "enterprise_audit": False,
    "custom_data_retention": False,
    "multiple_workspaces": False,
    "custom_integrations": False,
}

_BUSINESS_ENTITLEMENTS: CapabilityMap = {
    **_STARTER_ENTITLEMENTS,
    "advanced_routing": True,
    "advanced_autonomy": True,
    "custom_handoff": True,
    "approvals": True,
    "sla_features": True,
    "advanced_analytics": True,
    "whatsapp": True,
    "messenger": True,
    "instagram": True,
}

_ENTERPRISE_ENTITLEMENTS: CapabilityMap = {
    **_BUSINESS_ENTITLEMENTS,
    "sso": True,
    "scim": True,
    "custom_rbac": True,
    "enterprise_audit": True,
    "custom_data_retention": True,
    "multiple_workspaces": True,
    "custom_integrations": True,
}


PLAN_DEFINITIONS: dict[SubscriptionPlan, PlanDefinition] = {
    SubscriptionPlan.STARTER: PlanDefinition(
        entitlements=_STARTER_ENTITLEMENTS,
        limits={
            "human_agents": 3,
            "ai_resolutions_monthly": 500,
        },
    ),
    SubscriptionPlan.BUSINESS: PlanDefinition(
        entitlements=_BUSINESS_ENTITLEMENTS,
        limits={
            "human_agents": 10,
            "ai_resolutions_monthly": 3000,
        },
    ),
    SubscriptionPlan.ENTERPRISE: PlanDefinition(
        entitlements=_ENTERPRISE_ENTITLEMENTS,
        limits={
            "human_agents": None,
            "ai_resolutions_monthly": None,
        },
    ),
}


class EntitlementService:
    @staticmethod
    def resolve(subscription: Subscription) -> EntitlementRead:
        definition = PLAN_DEFINITIONS[subscription.plan]
        return EntitlementRead(
            plan=subscription.plan,
            status=subscription.status,
            subscription_status=subscription.status,
            trial_ends_at=subscription.trial_ends_at,
            trial_days_remaining=trial_days_remaining(subscription.trial_ends_at),
            entitlements=dict(definition.entitlements),
            limits=dict(definition.limits),
        )

    @staticmethod
    def is_entitled(
        subscription: Subscription,
        capability: str,
    ) -> bool:
        definition = PLAN_DEFINITIONS[subscription.plan]
        return bool(definition.entitlements.get(capability, False))

    @staticmethod
    def resolve_for_plan(
        plan: SubscriptionPlan,
        *,
        status: SubscriptionStatus = SubscriptionStatus.ACTIVE,
    ) -> EntitlementRead:
        subscription = type(
            "_ResolvedPlan",
            (),
            {
                "plan": plan,
                "status": status,
                "trial_ends_at": None,
            },
        )()
        return EntitlementService.resolve(subscription)
