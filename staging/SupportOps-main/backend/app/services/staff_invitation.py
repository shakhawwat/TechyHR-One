import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BusinessRuleError, ResourceConflictError, ResourceNotFoundError
from app.models.agent_queue_membership import AgentQueueMembership
from app.models.staff_invitation import StaffInvitation, StaffInvitationStatus
from app.models.staff_lifecycle_audit_event import (
    StaffLifecycleAuditEvent,
    StaffLifecycleEventType,
)
from app.models.support_agent import SupportAgentProfile
from app.models.support_queue import SupportQueue
from app.models.tenant import Tenant, TenantMembership, TenantMembershipRole, TenantStatus
from app.models.user import User, UserAuthProvider, UserIdentityKind, UserRole
from app.repositories.staff_invitation import StaffInvitationRepository
from app.repositories.user import UserRepository
from app.schemas.staff_invitation import StaffInvitationCreate
from app.services.assignment import AVAILABILITY_STATUSES, RESPONSIBILITY_RANK, SKILL_LEVELS
from app.services.firebase_identity import VerifiedFirebaseToken
from app.services.staff_invitation_delivery import StaffInvitationDeliveryService


class StaffInvitationService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repository = StaffInvitationRepository(session)
        self.user_repository = UserRepository(session)

    @staticmethod
    def _now() -> datetime:
        return datetime.now(timezone.utc)

    @staticmethod
    def _hash_token(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    @staticmethod
    def _role_value(role: TenantMembershipRole | str) -> TenantMembershipRole:
        if isinstance(role, TenantMembershipRole):
            return role
        return TenantMembershipRole(role)

    @staticmethod
    def _new_token() -> str:
        return secrets.token_urlsafe(48)

    @staticmethod
    def ensure_invite_allowed(
        *,
        actor_role: TenantMembershipRole,
        requested_role: TenantMembershipRole,
    ) -> None:
        if requested_role == TenantMembershipRole.CUSTOMER:
            raise BusinessRuleError("Customer accounts are not created through staff invitations.")

        if actor_role == TenantMembershipRole.ADMINISTRATOR:
            return

        if (
            actor_role == TenantMembershipRole.SUPERVISOR
            and requested_role == TenantMembershipRole.SUPPORT_AGENT
        ):
            return

        raise BusinessRuleError(
            "You do not have permission to invite a staff member with this role."
        )

    async def _support_agent_provisioning_json(
        self,
        *,
        tenant_id: uuid.UUID,
        payload: StaffInvitationCreate,
    ) -> dict[str, object]:
        if payload.support_agent is None:
            return {}
        support_agent = payload.support_agent
        if support_agent.availability_status not in AVAILABILITY_STATUSES:
            raise BusinessRuleError("Invalid availability status.")

        queue_ids = [item.queue_id for item in support_agent.queue_memberships]
        if len(set(queue_ids)) != len(queue_ids):
            raise BusinessRuleError("Duplicate queue memberships are not allowed.")
        if queue_ids:
            result = await self.session.execute(
                select(SupportQueue.id).where(
                    SupportQueue.tenant_id == tenant_id,
                    SupportQueue.id.in_(queue_ids),
                )
            )
            found = set(result.scalars().all())
            missing = set(queue_ids) - found
            if missing:
                raise ResourceNotFoundError("Support queue not found.")

        memberships: list[dict[str, object]] = []
        for item in support_agent.queue_memberships:
            if item.skill_level not in SKILL_LEVELS:
                raise BusinessRuleError("Invalid skill level.")
            if item.responsibility_type not in RESPONSIBILITY_RANK:
                raise BusinessRuleError("Invalid responsibility type.")
            memberships.append(
                {
                    "queue_id": str(item.queue_id),
                    "skill_level": item.skill_level,
                    "responsibility_type": item.responsibility_type,
                    "is_active": item.is_active,
                }
            )

        return {
            "availability_status": support_agent.availability_status,
            "is_assignable": support_agent.is_assignable,
            "max_active_assignments": support_agent.max_active_assignments,
            "queue_memberships": memberships,
        }

    async def _record_delivery(
        self,
        *,
        invitation: StaffInvitation,
        raw_token: str,
    ) -> str:
        tenant = await self.session.get(Tenant, invitation.tenant_id)
        inviter = await self.user_repository.get_by_id(invitation.invited_by_user_id)
        result = await StaffInvitationDeliveryService().deliver(
            invitation=invitation,
            invitation_token=raw_token,
            workspace_name=tenant.name if tenant is not None else "your workspace",
            inviter_name=inviter.full_name if inviter is not None else "A SupportOps administrator",
        )
        invitation.delivery_status = result.status
        invitation.delivery_error = result.error
        invitation.delivery_attempted_at = self._now()
        await self.session.commit()
        await self.session.refresh(invitation)
        return result.invitation_url

    async def preview_invitation(
        self,
        *,
        invitation_token: str,
    ) -> StaffInvitation:
        token_hash = self._hash_token(invitation_token)
        invitation = await self.repository.get_by_token_hash(token_hash)
        if invitation is None:
            raise ResourceNotFoundError("Staff invitation not found.")

        now = self._now()
        if invitation.status == StaffInvitationStatus.PENDING and invitation.expires_at <= now:
            invitation.status = StaffInvitationStatus.EXPIRED
            await self.session.commit()
            await self.session.refresh(invitation)

        if invitation.status != StaffInvitationStatus.PENDING:
            raise BusinessRuleError("This staff invitation is no longer usable.")
        if invitation.tenant.status != TenantStatus.ACTIVE:
            raise BusinessRuleError("This staff invitation belongs to an inactive tenant.")

        return invitation

    async def create_invitation(
        self,
        *,
        tenant_id: uuid.UUID,
        tenant_status: TenantStatus,
        actor_user_id: uuid.UUID,
        actor_role: TenantMembershipRole,
        payload: StaffInvitationCreate,
    ) -> tuple[StaffInvitation, str, str]:
        if tenant_status != TenantStatus.ACTIVE:
            raise BusinessRuleError("Cannot invite staff into an inactive tenant.")

        self.ensure_invite_allowed(
            actor_role=actor_role,
            requested_role=payload.role,
        )

        email = str(payload.email).strip().lower()
        now = self._now()
        existing = await self.repository.get_active_for_email(
            tenant_id=tenant_id,
            email=email,
            now=now,
        )
        if existing is not None:
            raise ResourceConflictError(
                "An active invitation already exists for this email in this tenant."
            )

        existing_user = await self.user_repository.get_by_email(email)
        if existing_user is not None:
            membership_result = await self.session.execute(
                select(TenantMembership).where(
                    TenantMembership.tenant_id == tenant_id,
                    TenantMembership.user_id == existing_user.id,
                )
            )
            existing_membership = membership_result.scalar_one_or_none()
            if existing_membership is not None and existing_membership.is_active:
                raise ResourceConflictError(
                    "This user is already an active member of the tenant."
                )

        provisioning_json = await self._support_agent_provisioning_json(
            tenant_id=tenant_id,
            payload=payload,
        )

        raw_token = self._new_token()
        invitation = StaffInvitation(
            tenant_id=tenant_id,
            invited_email=email,
            intended_role=payload.role.value,
            invited_by_user_id=actor_user_id,
            token_hash=self._hash_token(raw_token),
            status=StaffInvitationStatus.PENDING,
            expires_at=now + timedelta(hours=payload.expires_in_hours),
            provisioning_json=provisioning_json,
        )
        self.session.add(invitation)
        await self.session.flush()
        self._record_invitation_event(
            tenant_id=tenant_id,
            event_type=StaffLifecycleEventType.INVITATION_CREATED,
            actor_user_id=actor_user_id,
            invitation=invitation,
            new_role=payload.role,
        )

        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ResourceConflictError("Staff invitation could not be created safely.") from exc

        await self.session.refresh(invitation)
        invitation_url = await self._record_delivery(
            invitation=invitation,
            raw_token=raw_token,
        )
        return invitation, raw_token, invitation_url

    async def list_invitations(self, *, tenant_id: uuid.UUID) -> list[StaffInvitation]:
        invitations = await self.repository.list_for_tenant(tenant_id)
        now = self._now()
        changed = False
        for invitation in invitations:
            if (
                invitation.status == StaffInvitationStatus.PENDING
                and invitation.expires_at <= now
            ):
                invitation.status = StaffInvitationStatus.EXPIRED
                changed = True
        if changed:
            await self.session.commit()
            invitations = await self.repository.list_for_tenant(tenant_id)
        return invitations

    async def revoke_invitation(
        self,
        *,
        tenant_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        actor_role: TenantMembershipRole,
        invitation_id: uuid.UUID,
    ) -> StaffInvitation:
        invitation = await self.repository.get_by_id(invitation_id)
        if invitation is None or invitation.tenant_id != tenant_id:
            raise ResourceNotFoundError("Staff invitation not found.")
        self.ensure_invite_allowed(
            actor_role=actor_role,
            requested_role=self._role_value(invitation.intended_role),
        )

        now = self._now()
        if invitation.status == StaffInvitationStatus.PENDING and invitation.expires_at <= now:
            invitation.status = StaffInvitationStatus.EXPIRED
            await self.session.commit()
            raise BusinessRuleError("Expired invitations cannot be revoked.")

        if invitation.status != StaffInvitationStatus.PENDING:
            raise BusinessRuleError("Only pending invitations can be revoked.")

        invitation.status = StaffInvitationStatus.REVOKED
        invitation.revoked_at = now
        self._record_invitation_event(
            tenant_id=tenant_id,
            event_type=StaffLifecycleEventType.INVITATION_REVOKED,
            actor_user_id=actor_user_id,
            invitation=invitation,
            new_role=self._role_value(invitation.intended_role),
        )
        await self.session.commit()
        await self.session.refresh(invitation)
        return invitation

    async def resend_invitation(
        self,
        *,
        tenant_id: uuid.UUID,
        tenant_status: TenantStatus,
        actor_user_id: uuid.UUID,
        actor_role: TenantMembershipRole,
        invitation_id: uuid.UUID,
        expires_in_hours: int = 72,
    ) -> tuple[StaffInvitation, str, str]:
        if tenant_status != TenantStatus.ACTIVE:
            raise BusinessRuleError("Cannot resend staff invitations for an inactive tenant.")

        invitation = await self.repository.get_by_id(invitation_id)
        if invitation is None or invitation.tenant_id != tenant_id:
            raise ResourceNotFoundError("Staff invitation not found.")
        self.ensure_invite_allowed(
            actor_role=actor_role,
            requested_role=self._role_value(invitation.intended_role),
        )
        if invitation.status == StaffInvitationStatus.ACCEPTED:
            raise BusinessRuleError("Accepted invitations cannot be resent.")
        if invitation.status == StaffInvitationStatus.REVOKED:
            raise BusinessRuleError("Revoked invitations cannot be resent.")

        now = self._now()
        raw_token = self._new_token()
        invitation.token_hash = self._hash_token(raw_token)
        invitation.status = StaffInvitationStatus.PENDING
        invitation.expires_at = now + timedelta(hours=expires_in_hours)
        invitation.revoked_at = None
        invitation.accepted_at = None
        invitation.accepted_by_user_id = None
        invitation.reissued_at = now
        invitation.delivery_status = "not_attempted"
        invitation.delivery_error = None
        invitation.delivery_attempted_at = None
        self._record_invitation_event(
            tenant_id=tenant_id,
            event_type=StaffLifecycleEventType.INVITATION_REISSUED,
            actor_user_id=actor_user_id,
            invitation=invitation,
            new_role=self._role_value(invitation.intended_role),
        )

        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ResourceConflictError("Staff invitation could not be reissued safely.") from exc

        await self.session.refresh(invitation)
        invitation_url = await self._record_delivery(
            invitation=invitation,
            raw_token=raw_token,
        )
        return invitation, raw_token, invitation_url

    async def _apply_support_agent_provisioning(
        self,
        *,
        invitation: StaffInvitation,
        user: User,
    ) -> None:
        provisioning = invitation.provisioning_json or {}
        profile_result = await self.session.execute(
            select(SupportAgentProfile).where(
                SupportAgentProfile.tenant_id == invitation.tenant_id,
                SupportAgentProfile.user_id == user.id,
            )
        )
        profile = profile_result.scalar_one_or_none()
        if profile is None:
            profile = SupportAgentProfile(
                tenant_id=invitation.tenant_id,
                user_id=user.id,
                availability_status=str(provisioning.get("availability_status") or "offline"),
                is_assignable=bool(provisioning.get("is_assignable", True)),
                max_active_assignments=provisioning.get("max_active_assignments"),
            )
            self.session.add(profile)
            await self.session.flush()
        else:
            if "availability_status" in provisioning:
                status = str(provisioning["availability_status"])
                if status not in AVAILABILITY_STATUSES:
                    raise BusinessRuleError("Invalid availability status.")
                profile.availability_status = status
            if "is_assignable" in provisioning:
                profile.is_assignable = bool(provisioning["is_assignable"])
            if "max_active_assignments" in provisioning:
                max_active_assignments = provisioning["max_active_assignments"]
                profile.max_active_assignments = (
                    int(max_active_assignments)
                    if max_active_assignments is not None
                    else None
                )

        requested_memberships = provisioning.get("queue_memberships") or []
        if not isinstance(requested_memberships, list):
            raise BusinessRuleError("Invalid support-agent provisioning metadata.")

        existing_result = await self.session.execute(
            select(AgentQueueMembership).where(
                AgentQueueMembership.agent_profile_id == profile.id,
            )
        )
        existing_by_queue = {
            membership.queue_id: membership
            for membership in existing_result.scalars().all()
        }
        for item in requested_memberships:
            if not isinstance(item, dict):
                raise BusinessRuleError("Invalid support-agent provisioning metadata.")
            queue_id = uuid.UUID(str(item["queue_id"]))
            queue_result = await self.session.execute(
                select(SupportQueue.id).where(
                    SupportQueue.id == queue_id,
                    SupportQueue.tenant_id == invitation.tenant_id,
                )
            )
            if queue_result.scalar_one_or_none() is None:
                raise ResourceNotFoundError("Support queue not found.")

            skill_level = str(item.get("skill_level") or "standard")
            responsibility_type = str(item.get("responsibility_type") or "secondary")
            if skill_level not in SKILL_LEVELS:
                raise BusinessRuleError("Invalid skill level.")
            if responsibility_type not in RESPONSIBILITY_RANK:
                raise BusinessRuleError("Invalid responsibility type.")

            existing = existing_by_queue.get(queue_id)
            if existing is None:
                self.session.add(
                    AgentQueueMembership(
                        agent_profile_id=profile.id,
                        queue_id=queue_id,
                        skill_level=skill_level,
                        responsibility_type=responsibility_type,
                        is_active=bool(item.get("is_active", True)),
                    )
                )
            else:
                existing.skill_level = skill_level
                existing.responsibility_type = responsibility_type
                existing.is_active = bool(item.get("is_active", True))

    async def exchange_invitation(
        self,
        *,
        invitation_token: str,
        firebase_identity: VerifiedFirebaseToken,
        full_name: str | None,
    ) -> tuple[User, TenantMembership, StaffInvitation]:
        if not firebase_identity.email_verified or not firebase_identity.email:
            raise BusinessRuleError(
                "A verified Firebase email is required to accept a staff invitation."
            )

        token_hash = self._hash_token(invitation_token)
        invitation = await self.repository.get_by_token_hash(token_hash)
        if invitation is None:
            raise ResourceNotFoundError("Staff invitation not found.")

        now = self._now()
        if invitation.status != StaffInvitationStatus.PENDING:
            raise BusinessRuleError("This staff invitation is no longer usable.")
        if invitation.expires_at <= now:
            invitation.status = StaffInvitationStatus.EXPIRED
            await self.session.commit()
            raise BusinessRuleError("This staff invitation has expired.")

        if invitation.tenant.status != TenantStatus.ACTIVE:
            raise BusinessRuleError("This staff invitation belongs to an inactive tenant.")

        verified_email = firebase_identity.email.strip().lower()
        if verified_email != invitation.invited_email:
            raise BusinessRuleError(
                "The verified Firebase email does not match the invited email."
            )

        role = self._role_value(invitation.intended_role)
        user_by_uid = await self.user_repository.get_by_firebase_uid(firebase_identity.uid)
        user_by_email = await self.user_repository.get_by_email(verified_email)

        if user_by_uid is not None and user_by_uid.email.lower() != verified_email:
            raise ResourceConflictError(
                "This Firebase identity is already linked to another SupportOps account."
            )
        if (
            user_by_email is not None
            and user_by_email.firebase_uid is not None
            and user_by_email.firebase_uid != firebase_identity.uid
        ):
            raise ResourceConflictError(
                "The invited SupportOps account is already linked to another Firebase identity."
            )

        user = user_by_uid or user_by_email
        if user is None:
            resolved_name = (full_name or verified_email.split("@", 1)[0]).strip()
            if len(resolved_name) < 2:
                resolved_name = "SupportOps User"
            user = User(
                email=verified_email,
                firebase_uid=firebase_identity.uid,
                hashed_password=None,
                full_name=resolved_name,
                role=UserRole(role.value),
                identity_kind=UserIdentityKind.STAFF,
                auth_provider=UserAuthProvider.FIREBASE,
                password_login_enabled=False,
                is_active=True,
            )
            self.session.add(user)
            await self.session.flush()
        else:
            if not user.is_active:
                raise BusinessRuleError("The SupportOps user account is inactive.")
            if user.firebase_uid is None:
                user.firebase_uid = firebase_identity.uid
            user.auth_provider = UserAuthProvider.FIREBASE

        membership_result = await self.session.execute(
            select(TenantMembership).where(
                TenantMembership.tenant_id == invitation.tenant_id,
                TenantMembership.user_id == user.id,
            )
        )
        membership = membership_result.scalar_one_or_none()
        if membership is None:
            membership = TenantMembership(
                tenant_id=invitation.tenant_id,
                user_id=user.id,
                role=role,
                is_active=True,
            )
            self.session.add(membership)
            await self.session.flush()
        elif membership.is_active:
            if membership.role != role:
                raise ResourceConflictError(
                    "This user already has a different active role in the tenant."
                )
        else:
            membership.role = role
            membership.is_active = True

        if role == TenantMembershipRole.SUPPORT_AGENT:
            await self._apply_support_agent_provisioning(
                invitation=invitation,
                user=user,
            )

        invitation.status = StaffInvitationStatus.ACCEPTED
        invitation.accepted_at = now
        invitation.accepted_by_user_id = user.id
        self._record_invitation_event(
            tenant_id=invitation.tenant_id,
            event_type=StaffLifecycleEventType.INVITATION_ACCEPTED,
            actor_user_id=user.id,
            subject_user_id=user.id,
            membership_id=membership.id,
            invitation=invitation,
            new_role=role,
        )

        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ResourceConflictError(
                "Staff invitation could not be accepted safely."
            ) from exc

        await self.session.refresh(user)
        await self.session.refresh(membership)
        await self.session.refresh(invitation)
        return user, membership, invitation

    def _record_invitation_event(
        self,
        *,
        tenant_id: uuid.UUID,
        event_type: str,
        actor_user_id: uuid.UUID | None,
        invitation: StaffInvitation,
        new_role: TenantMembershipRole,
        subject_user_id: uuid.UUID | None = None,
        membership_id: uuid.UUID | None = None,
    ) -> None:
        self.session.add(
            StaffLifecycleAuditEvent(
                tenant_id=tenant_id,
                event_type=event_type,
                actor_user_id=actor_user_id,
                subject_user_id=subject_user_id,
                membership_id=membership_id,
                invitation_id=invitation.id,
                old_role=None,
                new_role=new_role.value,
                metadata_json={},
            )
        )
