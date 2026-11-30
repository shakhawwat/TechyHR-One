from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import BusinessRuleError, ResourceNotFoundError
from app.core.security import create_access_token
from app.models.conversation import Conversation
from app.models.customer import Customer
from app.models.customer_portal_claim import CustomerPortalClaim
from app.models.ticket import Ticket
from app.models.user import User, UserAuthProvider, UserIdentityKind, UserRole


class CustomerPortalClaimService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def _hash_token(self, token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    async def create_claim(
        self,
        *,
        user: User,
        customer: Customer,
        ticket: Ticket,
        conversation: Conversation,
    ) -> tuple[CustomerPortalClaim, str]:
        token = secrets.token_urlsafe(32)
        claim = CustomerPortalClaim(
            token_hash=self._hash_token(token),
            user_id=user.id,
            customer_id=customer.id,
            ticket_id=ticket.id,
            conversation_id=conversation.id,
            expires_at=datetime.now(timezone.utc)
            + timedelta(minutes=settings.customer_portal_claim_ttl_minutes),
        )
        self.session.add(claim)
        await self.session.flush()
        return claim, token

    async def revoke_claim(
        self,
        claim: CustomerPortalClaim,
    ) -> None:
        if claim.revoked_at is None:
            claim.revoked_at = datetime.now(timezone.utc)
            await self.session.flush()

    async def revoke_active_claims_for_ticket(
        self,
        *,
        ticket_id: uuid.UUID,
    ) -> None:
        result = await self.session.execute(
            select(CustomerPortalClaim).where(
                CustomerPortalClaim.ticket_id == ticket_id,
                CustomerPortalClaim.used_at.is_(None),
                CustomerPortalClaim.revoked_at.is_(None),
                CustomerPortalClaim.expires_at
                > datetime.now(timezone.utc),
            )
        )
        for claim in result.scalars().all():
            claim.revoked_at = datetime.now(timezone.utc)
        await self.session.flush()

    async def validate_claim(
        self,
        *,
        token: str,
    ) -> CustomerPortalClaim:
        token_hash = self._hash_token(token)
        result = await self.session.execute(
            select(CustomerPortalClaim).where(
                CustomerPortalClaim.token_hash == token_hash
            )
        )
        claim = result.scalar_one_or_none()
        if claim is None:
            raise ResourceNotFoundError("Portal claim not found.")

        if not hmac.compare_digest(claim.token_hash, token_hash):
            raise ResourceNotFoundError("Portal claim not found.")

        if claim.revoked_at is not None:
            raise BusinessRuleError("Portal claim is no longer valid.")

        if claim.used_at is not None:
            raise BusinessRuleError("Portal claim has already been used.")

        if claim.expires_at <= datetime.now(timezone.utc):
            raise BusinessRuleError("Portal claim has expired.")

        return claim

    async def exchange_claim(
        self,
        *,
        token: str,
    ) -> tuple[CustomerPortalClaim, str, int]:
        claim = await self.validate_claim(token=token)

        user = await self.session.get(User, claim.user_id)
        customer = await self.session.get(Customer, claim.customer_id)
        ticket = await self.session.get(Ticket, claim.ticket_id)
        conversation = await self.session.get(
            Conversation, claim.conversation_id
        )

        if (
            user is None
            or customer is None
            or ticket is None
            or conversation is None
        ):
            raise ResourceNotFoundError("Portal claim not found.")

        if (
            user.role != UserRole.CUSTOMER
            or user.identity_kind != UserIdentityKind.CUSTOMER
            or user.auth_provider
            not in {
                UserAuthProvider.CUSTOMER_PORTAL,
                UserAuthProvider.LEGACY_PASSWORD,
                UserAuthProvider.FIREBASE,
            }
        ):
            raise BusinessRuleError("Portal claim is invalid.")

        if customer.user_id != user.id:
            raise BusinessRuleError("Portal claim is invalid.")

        if ticket.customer_id != customer.id:
            raise BusinessRuleError("Portal claim is invalid.")

        if conversation.ticket_id != ticket.id:
            raise BusinessRuleError("Portal claim is invalid.")

        claim.used_at = datetime.now(timezone.utc)
        token_value, expires_in = create_access_token(
            user_id=user.id,
            role=user.role.value,
            auth_scope="customer_portal",
            additional_claims={
                "tenant_id": str(customer.tenant_id),
                "customer_id": str(customer.id),
                "ticket_id": str(ticket.id),
                "conversation_id": str(conversation.id),
                "claim_id": str(claim.id),
            },
        )
        await self.session.commit()
        return claim, token_value, expires_in

    async def get_active_claim_for_ticket(
        self,
        *,
        ticket_id: uuid.UUID,
    ) -> CustomerPortalClaim | None:
        result = await self.session.execute(
            select(CustomerPortalClaim)
            .where(
                CustomerPortalClaim.ticket_id == ticket_id,
                CustomerPortalClaim.used_at.is_(None),
                CustomerPortalClaim.revoked_at.is_(None),
                CustomerPortalClaim.expires_at
                > datetime.now(timezone.utc),
            )
            .order_by(CustomerPortalClaim.created_at.desc())
        )
        return result.scalars().first()
