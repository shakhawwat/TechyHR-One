from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    BusinessRuleError,
    ResourceConflictError,
    ResourceNotFoundError,
)
from app.models.subscription import Subscription
from app.models.support_channel import (
    SupportChannel,
    SupportChannelStatus,
    SupportChannelType,
)
from app.models.tenant import Tenant
from app.schemas.support_channel import (
    SupportChannelCreate,
    SupportChannelRead,
    SupportChannelUpdate,
)
from app.services.ai_configuration import AIConfigurationService
from app.services.entitlements import EntitlementService
from app.services.subscription import SubscriptionService


CHANNEL_CAPABILITY: dict[SupportChannelType, str] = {
    SupportChannelType.WEB_CHAT: "web_chat",
    SupportChannelType.EMAIL: "email",
    SupportChannelType.WHATSAPP: "whatsapp",
    SupportChannelType.FACEBOOK_MESSENGER: "messenger",
    SupportChannelType.INSTAGRAM: "instagram",
    SupportChannelType.SHOPIFY: "custom_integrations",
    SupportChannelType.API: "custom_integrations",
    SupportChannelType.OTHER: "custom_integrations",
}


class SupportChannelService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_channels(
        self,
        *,
        tenant: Tenant,
    ) -> list[SupportChannelRead]:
        subscription = await self._subscription(tenant.id)
        result = await self.session.execute(
            select(SupportChannel)
            .where(SupportChannel.tenant_id == tenant.id)
            .order_by(SupportChannel.is_primary.desc(), SupportChannel.created_at)
        )
        return [
            self.to_read(channel, tenant=tenant, subscription=subscription)
            for channel in result.scalars().all()
        ]

    async def create_channel(
        self,
        *,
        tenant: Tenant,
        payload: SupportChannelCreate,
    ) -> SupportChannelRead:
        subscription = await self._subscription(tenant.id)
        self._ensure_entitled(subscription, payload.type)
        self._reject_secret_configuration(payload.configuration)

        if payload.is_primary:
            await self._clear_other_primary_channels(tenant.id, except_id=None)

        channel = SupportChannel(
            tenant_id=tenant.id,
            type=payload.type,
            name=payload.name,
            status=SupportChannelStatus.PENDING,
            is_primary=payload.is_primary,
            is_enabled=payload.is_enabled,
            external_account_id=payload.external_account_id,
            external_account_name=payload.external_account_name,
            configuration=payload.configuration,
        )
        self.session.add(channel)

        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ResourceConflictError("Support channel conflicts with existing data.") from exc

        await self.session.refresh(channel)
        return self.to_read(channel, tenant=tenant, subscription=subscription)

    async def get_channel(
        self,
        *,
        tenant: Tenant,
        channel_id: uuid.UUID,
    ) -> SupportChannelRead:
        subscription = await self._subscription(tenant.id)
        channel = await self._get_channel_model(tenant_id=tenant.id, channel_id=channel_id)
        return self.to_read(channel, tenant=tenant, subscription=subscription)

    async def update_channel(
        self,
        *,
        tenant: Tenant,
        channel_id: uuid.UUID,
        payload: SupportChannelUpdate,
    ) -> SupportChannelRead:
        subscription = await self._subscription(tenant.id)
        channel = await self._get_channel_model(tenant_id=tenant.id, channel_id=channel_id)
        fields = payload.model_fields_set

        if "configuration" in fields and payload.configuration is not None:
            self._reject_secret_configuration(payload.configuration)
            channel.configuration = payload.configuration
        if "name" in fields and payload.name is not None:
            channel.name = payload.name
        if "is_enabled" in fields and payload.is_enabled is not None:
            channel.is_enabled = payload.is_enabled
        if "external_account_id" in fields:
            channel.external_account_id = payload.external_account_id
        if "external_account_name" in fields:
            channel.external_account_name = payload.external_account_name
        if "is_primary" in fields and payload.is_primary is not None:
            channel.is_primary = payload.is_primary
            if payload.is_primary:
                await self._clear_other_primary_channels(tenant.id, except_id=channel.id)

        await self.session.commit()
        await self.session.refresh(channel)
        return self.to_read(channel, tenant=tenant, subscription=subscription)

    async def connect_channel(
        self,
        *,
        tenant: Tenant,
        channel_id: uuid.UUID,
    ) -> SupportChannelRead:
        subscription = await self._subscription(tenant.id)
        channel = await self._get_channel_model(tenant_id=tenant.id, channel_id=channel_id)
        self._ensure_entitled(subscription, channel.type)

        if channel.type == SupportChannelType.WEB_CHAT:
            now = datetime.now(UTC)
            channel.status = SupportChannelStatus.CONNECTED
            channel.connected_at = now
            channel.disconnected_at = None
            channel.last_error = None
        elif channel.type == SupportChannelType.EMAIL:
            channel.status = SupportChannelStatus.PENDING
            channel.last_error = "email_provider_not_configured"
        else:
            raise BusinessRuleError(
                "This channel type does not have a Phase 2 local connector."
            )

        await self.session.commit()
        await self.session.refresh(channel)
        return self.to_read(channel, tenant=tenant, subscription=subscription)

    async def disconnect_channel(
        self,
        *,
        tenant: Tenant,
        channel_id: uuid.UUID,
    ) -> SupportChannelRead:
        subscription = await self._subscription(tenant.id)
        channel = await self._get_channel_model(tenant_id=tenant.id, channel_id=channel_id)
        channel.status = SupportChannelStatus.DISCONNECTED
        channel.disconnected_at = datetime.now(UTC)
        await self.session.commit()
        await self.session.refresh(channel)
        return self.to_read(channel, tenant=tenant, subscription=subscription)

    async def find_connected_channel_for_intake(
        self,
        *,
        tenant_id: uuid.UUID,
        channel_type: SupportChannelType,
    ) -> SupportChannel | None:
        result = await self.session.execute(
            select(SupportChannel)
            .where(
                SupportChannel.tenant_id == tenant_id,
                SupportChannel.type == channel_type,
                SupportChannel.status == SupportChannelStatus.CONNECTED,
                SupportChannel.is_enabled.is_(True),
            )
            .order_by(SupportChannel.is_primary.desc(), SupportChannel.created_at)
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def has_connected_enabled_channel(self, *, tenant_id: uuid.UUID) -> bool:
        result = await self.session.execute(
            select(SupportChannel.id)
            .where(
                SupportChannel.tenant_id == tenant_id,
                SupportChannel.status == SupportChannelStatus.CONNECTED,
                SupportChannel.is_enabled.is_(True),
            )
            .limit(1)
        )
        return result.scalar_one_or_none() is not None

    def to_read(
        self,
        channel: SupportChannel,
        *,
        tenant: Tenant,
        subscription: Subscription,
    ) -> SupportChannelRead:
        entitlement_available = self.is_channel_entitled(subscription, channel.type)
        decision = AIConfigurationService.resolve_ai_handling(
            tenant=tenant,
            channel=channel,
            queue=None,
            subscription=subscription,
        )
        return SupportChannelRead(
            id=channel.id,
            tenant_id=channel.tenant_id,
            type=channel.type,
            name=channel.name,
            display_name=channel.name,
            public_identifier=channel.public_identifier,
            status=channel.status,
            is_primary=channel.is_primary,
            is_enabled=channel.is_enabled,
            external_account_id=channel.external_account_id,
            external_account_name=channel.external_account_name,
            configuration=channel.configuration,
            connected_at=channel.connected_at,
            disconnected_at=channel.disconnected_at,
            last_health_check_at=channel.last_health_check_at,
            last_error=channel.last_error,
            health=self._health(channel),
            ai_eligible=decision.allowed,
            ai_block_reason=None if decision.reason == "allowed" else decision.reason,
            entitlement_available=entitlement_available,
            entitlement_block_reason=None if entitlement_available else "upgrade_required",
            created_at=channel.created_at,
            updated_at=channel.updated_at,
        )

    @staticmethod
    def is_channel_entitled(
        subscription: Subscription,
        channel_type: SupportChannelType,
    ) -> bool:
        capability = CHANNEL_CAPABILITY[channel_type]
        return EntitlementService.is_entitled(subscription, capability)

    async def _subscription(self, tenant_id: uuid.UUID) -> Subscription:
        subscription = await SubscriptionService(self.session).ensure_business_trial(
            tenant_id=tenant_id,
        )
        await self.session.flush()
        return subscription

    def _ensure_entitled(
        self,
        subscription: Subscription,
        channel_type: SupportChannelType,
    ) -> None:
        if not self.is_channel_entitled(subscription, channel_type):
            raise BusinessRuleError(
                "This subscription does not include the requested support channel."
            )

    async def _get_channel_model(
        self,
        *,
        tenant_id: uuid.UUID,
        channel_id: uuid.UUID,
    ) -> SupportChannel:
        result = await self.session.execute(
            select(SupportChannel).where(
                SupportChannel.id == channel_id,
                SupportChannel.tenant_id == tenant_id,
            )
        )
        channel = result.scalar_one_or_none()
        if channel is None:
            raise ResourceNotFoundError("Support channel not found.")
        return channel

    async def _clear_other_primary_channels(
        self,
        tenant_id: uuid.UUID,
        *,
        except_id: uuid.UUID | None,
    ) -> None:
        result = await self.session.execute(
            select(SupportChannel).where(
                SupportChannel.tenant_id == tenant_id,
                SupportChannel.is_primary.is_(True),
            )
        )
        for channel in result.scalars().all():
            if except_id is None or channel.id != except_id:
                channel.is_primary = False

    @staticmethod
    def _health(channel: SupportChannel) -> str:
        if channel.status == SupportChannelStatus.ERROR:
            return "error"
        if channel.last_health_check_at is None:
            return "unknown"
        return "ok" if channel.last_error is None else "error"

    @staticmethod
    def _reject_secret_configuration(configuration: dict[str, object]) -> None:
        forbidden = {"password", "secret", "token", "api_key", "access_token"}
        lower_keys = {key.lower() for key in configuration}
        if forbidden & lower_keys:
            raise BusinessRuleError(
                "Channel configuration cannot store plaintext provider secrets."
            )
