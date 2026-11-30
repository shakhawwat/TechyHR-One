from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime
from typing import Final

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    BusinessRuleError,
    ResourceConflictError,
)
from app.core.permissions import get_role_permissions
from app.models.company_profile import CompanyProfile
from app.models.staff_invitation import StaffInvitation
from app.models.support_channel import SupportChannel, SupportChannelStatus
from app.models.support_queue import SupportQueue
from app.models.tenant import (
    Tenant,
    TenantMembership,
    TenantMembershipRole,
    TenantStatus,
)
from app.models.user import User, UserRole
from app.models.workspace_onboarding import (
    WorkspaceOnboarding,
    WorkspaceOnboardingStatus,
)
from app.repositories.tenant import TenantRepository
from app.schemas.auth import (
    TenantContextResponse,
    TenantMembershipOptionResponse,
)
from app.schemas.workspace_onboarding import (
    CompanyProfileRead,
    CompanyProfileUpdate,
    CompanyProfileUpdateResponse,
    OnboardingStepRead,
    OnboardingStepStatus,
    WorkspaceCreate,
    WorkspaceCreateResponse,
    WorkspaceLaunchResponse,
    WorkspaceMembershipRead,
    WorkspaceOnboardingRead,
    WorkspaceTenantRead,
)
from app.services.company_domain import normalize_company_website
from app.services.ai_configuration import AIConfigurationService
from app.services.knowledge import KnowledgeService
from app.services.simulation_readiness import SimulationReadinessService
from app.services.subscription import SubscriptionService


DEFAULT_QUEUE_NAME: Final = "general_support"
DEFAULT_QUEUE_DISPLAY_NAME: Final = "General Support"

ONBOARDING_STEP_ORDER: Final[tuple[str, ...]] = (
    "company",
    "channel",
    "knowledge",
    "ai_agent",
    "handoff",
    "team",
    "test",
)

REQUIRED_STEP_KEYS: Final[frozenset[str]] = frozenset(
    {
        "company",
        "channel",
        "knowledge",
        "ai_agent",
        "handoff",
        "test",
    }
)


class WorkspaceOnboardingService:
    def __init__(
        self,
        session: AsyncSession,
    ) -> None:
        self.session = session

    # ==================================================================
    # Workspace creation
    # ==================================================================

    async def create_workspace(
        self,
        *,
        creator: User,
        payload: WorkspaceCreate,
    ) -> WorkspaceCreateResponse:
        base_slug = (
            payload.slug
            or self._slugify(payload.name)
        )

        for suffix in range(1, 26):
            slug = self._candidate_slug(
                base_slug,
                suffix,
            )

            existing_tenant = await TenantRepository(
                self.session
            ).get_by_slug(slug)

            if existing_tenant is not None:
                continue

            try:
                tenant = Tenant(
                    name=payload.name,
                    slug=slug,
                    status=TenantStatus.ACTIVE,
                )

                self.session.add(tenant)
                await self.session.flush()

                membership = TenantMembership(
                    tenant_id=tenant.id,
                    user_id=creator.id,
                    role=TenantMembershipRole.ADMINISTRATOR,
                    is_active=True,
                )

                self.session.add(membership)

                default_queue = SupportQueue(
                    tenant_id=tenant.id,
                    name=DEFAULT_QUEUE_NAME,
                    display_name=DEFAULT_QUEUE_DISPLAY_NAME,
                    description=(
                        "Default queue created during "
                        "workspace onboarding."
                    ),
                    is_active=True,
                    requires_supervisor=False,
                    max_active_assignments_per_agent=10,
                )

                self.session.add(default_queue)

                company_profile = CompanyProfile(
                    tenant_id=tenant.id,
                    timezone="UTC",
                    primary_language="English",
                )

                self.session.add(company_profile)

                onboarding_state = WorkspaceOnboarding(
                    tenant_id=tenant.id,
                    status=WorkspaceOnboardingStatus.IN_PROGRESS,
                    current_step="company",
                    team_step_skipped=False,
                    started_at=datetime.now(UTC),
                    completed_at=None,
                )

                self.session.add(onboarding_state)

                subscription = await SubscriptionService(
                    self.session
                ).ensure_business_trial(
                    tenant_id=tenant.id,
                )

                await self.session.flush()

                onboarding = await self.get_onboarding(
                    tenant=tenant,
                    membership=membership,
                )

                await self.session.commit()

            except IntegrityError:
                await self.session.rollback()
                continue

            except Exception:
                await self.session.rollback()
                raise

            await self.session.refresh(tenant)
            await self.session.refresh(membership)

            return WorkspaceCreateResponse(
                tenant=WorkspaceTenantRead.model_validate(
                    tenant
                ),
                membership=WorkspaceMembershipRead.model_validate(
                    membership
                ),
                tenant_context=self._tenant_context(
                    user=creator,
                    tenant=tenant,
                    membership=membership,
                ),
                onboarding=onboarding,
                subscription=SubscriptionService.to_read(
                    subscription
                ),
            )

        raise ResourceConflictError(
            "A workspace with a similar slug already exists. "
            "Choose another name."
        )

    # ==================================================================
    # Company profile update
    # ==================================================================

    async def update_company_profile(
        self,
        *,
        tenant: Tenant,
        membership: TenantMembership,
        payload: CompanyProfileUpdate,
    ) -> CompanyProfileUpdateResponse:
        if (
            membership.role
            != TenantMembershipRole.ADMINISTRATOR
            or not membership.is_active
        ):
            raise BusinessRuleError(
                "Only active workspace administrators can update company onboarding."
            )

        company_profile = await self._get_company_profile(
            tenant.id
        )

        if company_profile is None:
            company_profile = CompanyProfile(
                tenant_id=tenant.id,
                timezone=payload.timezone,
                primary_language=payload.primary_language,
            )

            self.session.add(
                company_profile
            )

        normalized_website = normalize_company_website(
            payload.website
        )

        company_profile.website = normalized_website.canonical_url
        company_profile.company_domain = normalized_website.domain
        company_profile.industry = payload.industry
        company_profile.company_size = payload.company_size
        company_profile.country = payload.country
        company_profile.timezone = payload.timezone
        company_profile.primary_language = (
            payload.primary_language
        )
        company_profile.monthly_support_volume = (
            payload.monthly_support_volume
        )

        onboarding_state = await self._get_onboarding_state(
            tenant.id
        )

        if onboarding_state is None:
            onboarding_state = WorkspaceOnboarding(
                tenant_id=tenant.id,
                status=WorkspaceOnboardingStatus.IN_PROGRESS,
                current_step="channel",
                team_step_skipped=False,
                started_at=datetime.now(UTC),
                completed_at=None,
            )

            self.session.add(
                onboarding_state
            )
        else:
            onboarding_state.current_step = "channel"

            if (
                onboarding_state.status
                == WorkspaceOnboardingStatus.COMPLETED
            ):
                onboarding_state.status = (
                    WorkspaceOnboardingStatus.IN_PROGRESS
                )
                onboarding_state.completed_at = None

        try:
            await self.session.flush()

            onboarding = await self.get_onboarding(
                tenant=tenant,
                membership=membership,
            )

            await self.session.commit()

        except Exception:
            await self.session.rollback()
            raise

        await self.session.refresh(
            company_profile
        )

        return CompanyProfileUpdateResponse(
            company=CompanyProfileRead.model_validate(
                company_profile
            ),
            onboarding=onboarding,
        )

    # ==================================================================
    # Read onboarding state
    # ==================================================================

    async def get_onboarding(
        self,
        *,
        tenant: Tenant,
        membership: TenantMembership,
    ) -> WorkspaceOnboardingRead:
        generated_at = datetime.now(UTC)

        tenant_read = WorkspaceTenantRead.model_validate(
            tenant
        )

        membership_option = TenantMembershipOptionResponse(
            tenant_id=str(membership.tenant_id),
            tenant_slug=tenant.slug,
            tenant_status=tenant.status,
            membership_id=str(membership.id),
            role=membership.role,
            permissions=get_role_permissions(
                UserRole(
                    membership.role.value
                )
            ),
        )

        onboarding_state = await self._get_onboarding_state(
            tenant.id
        )

        persisted_status = (
            onboarding_state.status
            if onboarding_state is not None
            else WorkspaceOnboardingStatus.IN_PROGRESS
        )

        administrator_ready = (
            membership.role
            == TenantMembershipRole.ADMINISTRATOR
            and membership.is_active
        )

        default_queue_ready = await self._exists(
            select(SupportQueue.id)
            .where(
                SupportQueue.tenant_id == tenant.id,
                SupportQueue.name == DEFAULT_QUEUE_NAME,
                SupportQueue.is_active.is_(True),
            )
            .limit(1)
        )

        system_bootstrap_ready = (
            tenant.status == TenantStatus.ACTIVE
            and administrator_ready
            and default_queue_ready
        )

        company_profile = await self._get_company_profile(
            tenant.id
        )

        company_ready = bool(
            company_profile is not None
            and company_profile.website
            and company_profile.website.strip()
            and company_profile.company_domain
            and company_profile.company_domain.strip()
            and company_profile.industry
            and company_profile.industry.strip()
        )

        subscription = await SubscriptionService(
            self.session
        ).get_subscription(
            tenant_id=tenant.id,
        )

        team_invited = await self._exists(
            select(StaffInvitation.id)
            .where(
                StaffInvitation.tenant_id == tenant.id
            )
            .limit(1)
        )

        active_staff_members = await self._count(
            select(
                func.count(TenantMembership.id)
            ).where(
                TenantMembership.tenant_id == tenant.id,
                TenantMembership.is_active.is_(True),
                TenantMembership.role.in_(
                    (
                        TenantMembershipRole.SUPPORT_AGENT,
                        TenantMembershipRole.SUPERVISOR,
                        TenantMembershipRole.ADMINISTRATOR,
                    )
                ),
            )
        )

        team_skipped = bool(
            onboarding_state is not None
            and onboarding_state.team_step_skipped
        )

        team_ready = (
            team_invited
            or active_staff_members > 1
            or team_skipped
        )

        # --------------------------------------------------------------
        # Future onboarding domains
        # --------------------------------------------------------------

        channel_ready = await self._exists(
            select(SupportChannel.id)
            .where(
                SupportChannel.tenant_id == tenant.id,
                SupportChannel.status == SupportChannelStatus.CONNECTED,
                SupportChannel.is_enabled.is_(True),
            )
            .limit(1)
        )
        knowledge_readiness = await KnowledgeService(
            self.session,
        ).get_readiness(
            tenant_id=tenant.id,
        )
        knowledge_ready = knowledge_readiness.ready
        ai_configuration_service = AIConfigurationService(
            self.session,
        )
        ai_agent_ready = await ai_configuration_service.is_ai_agent_ready(
            tenant_id=tenant.id,
        )
        handoff_ready = await ai_configuration_service.is_handoff_ready(
            tenant_id=tenant.id,
        )
        simulation_readiness = await SimulationReadinessService(
            self.session,
        ).get_readiness(
            tenant_id=tenant.id,
        )
        test_ready = simulation_readiness.ready

        completion_map: dict[str, bool] = {
            "company": company_ready,
            "channel": channel_ready,
            "knowledge": knowledge_ready,
            "ai_agent": ai_agent_ready,
            "handoff": handoff_ready,
            "team": team_ready,
            "test": test_ready,
        }

        current_step = self._resolve_current_step(
            completion_map
        )

        steps = [
            self._build_step(
                key="company",
                label="Company",
                description=(
                    "Tell SupGent about your company and "
                    "support operation."
                ),
                complete=company_ready,
                current_step=current_step,
                required=True,
                href="/onboarding/company",
            ),
            self._build_step(
                key="channel",
                label="Connect support",
                description=(
                    "Connect the first channel customers "
                    "use to contact your team."
                ),
                complete=channel_ready,
                current_step=current_step,
                required=True,
                href="/onboarding/connect",
            ),
            self._build_step(
                key="knowledge",
                label="Knowledge",
                description=(
                    "Add reliable company knowledge for "
                    "your AI support agent."
                ),
                complete=knowledge_ready,
                current_step=current_step,
                required=True,
                href="/onboarding/knowledge",
            ),
            self._build_step(
                key="ai_agent",
                label="AI Agent",
                description=(
                    "Configure how your AI agent should "
                    "respond and operate."
                ),
                complete=ai_agent_ready,
                current_step=current_step,
                required=True,
                href="/onboarding/ai-agent",
            ),
            self._build_step(
                key="handoff",
                label="Handoff",
                description=(
                    "Define when AI should involve a "
                    "human teammate."
                ),
                complete=handoff_ready,
                current_step=current_step,
                required=True,
                href="/onboarding/handoff",
            ),
            self._build_step(
                key="team",
                label="Team",
                description=(
                    "Invite supervisors or support agents "
                    "when you're ready."
                ),
                complete=team_ready,
                current_step=current_step,
                required=False,
                href="/dashboard/employees",
            ),
            self._build_step(
                key="test",
                label="Test",
                description=(
                    "Run a safe test conversation before "
                    "activating AI support."
                ),
                complete=test_ready,
                current_step=current_step,
                required=True,
                href="/onboarding/test",
            ),
        ]

        completed_steps = sum(
            1
            for step in steps
            if step.complete
        )

        total_steps = len(
            steps
        )

        completed_required_steps = sum(
            1
            for key in REQUIRED_STEP_KEYS
            if completion_map[key]
        )

        total_required_steps = len(
            REQUIRED_STEP_KEYS
        )

        readiness_score = round(
            (
                completed_required_steps
                / total_required_steps
            )
            * 100
        )

        required_steps_ready = (
            completed_required_steps
            == total_required_steps
        )

        can_launch = (
            system_bootstrap_ready
            and required_steps_ready
        )

        blocking_reasons: list[str] = []

        if not system_bootstrap_ready:
            blocking_reasons.append(
                "Workspace system setup is incomplete."
            )

        if not company_ready:
            blocking_reasons.append(
                "Complete your company profile."
            )

        if not channel_ready:
            blocking_reasons.append(
                "Connect at least one support channel."
            )

        if not knowledge_ready:
            blocking_reasons.append(
                "Add usable support knowledge."
            )

        if not ai_agent_ready:
            blocking_reasons.append(
                "Configure your AI support agent."
            )

        if not handoff_ready:
            blocking_reasons.append(
                "Configure human handoff rules."
            )

        if not test_ready:
            blocking_reasons.append(
                "Complete one successful test conversation."
            )

        complete = (
            persisted_status
            == WorkspaceOnboardingStatus.COMPLETED
            and can_launch
        )

        response_status = (
            persisted_status
        )

        if (
            can_launch
            and persisted_status in (
                WorkspaceOnboardingStatus.IN_PROGRESS,
                WorkspaceOnboardingStatus.READY,
            )
        ):
            response_status = (
                WorkspaceOnboardingStatus.READY
            )

        return WorkspaceOnboardingRead(
            tenant=tenant_read,
            membership=membership_option,
            status=response_status,
            current_step=current_step,
            steps=steps,
            completed_steps=completed_steps,
            total_steps=total_steps,
            readiness_score=readiness_score,
            can_launch=can_launch,
            blocking_reasons=blocking_reasons,
            complete=complete,
            generated_at=generated_at,
            subscription=(
                SubscriptionService.to_read(subscription)
                if subscription is not None
                else None
            ),
        )

    # ==================================================================
    # Launch
    # ==================================================================

    async def launch_workspace(
        self,
        *,
        tenant: Tenant,
        membership: TenantMembership,
    ) -> WorkspaceLaunchResponse:
        if (
            membership.role
            != TenantMembershipRole.ADMINISTRATOR
            or not membership.is_active
        ):
            raise BusinessRuleError(
                "Only active workspace administrators can launch a workspace."
            )

        onboarding = await self.get_onboarding(
            tenant=tenant,
            membership=membership,
        )
        if (
            not onboarding.can_launch
            or onboarding.readiness_score < 100
        ):
            raise BusinessRuleError(
                "Workspace onboarding must be 100% ready before launch."
            )

        onboarding_state = await self._get_onboarding_state(
            tenant.id,
        )
        if onboarding_state is None:
            onboarding_state = WorkspaceOnboarding(
                tenant_id=tenant.id,
                status=WorkspaceOnboardingStatus.IN_PROGRESS,
                current_step="launch",
                team_step_skipped=False,
                started_at=datetime.now(UTC),
                completed_at=None,
            )
            self.session.add(onboarding_state)

        if onboarding_state.completed_at is None:
            onboarding_state.status = WorkspaceOnboardingStatus.COMPLETED
            onboarding_state.completed_at = datetime.now(UTC)
            onboarding_state.current_step = "launch"
            await self.session.commit()
            await self.session.refresh(onboarding_state)

        return WorkspaceLaunchResponse(
            launched=True,
            status=WorkspaceOnboardingStatus.COMPLETED,
            launched_at=onboarding_state.completed_at,
            ai_enabled=tenant.ai_enabled,
            readiness_score=onboarding.readiness_score,
            next_url="/dashboard",
        )

    # ==================================================================
    # Onboarding helpers
    # ==================================================================

    @staticmethod
    def _build_step(
        *,
        key: str,
        label: str,
        description: str,
        complete: bool,
        current_step: str,
        required: bool,
        href: str | None,
    ) -> OnboardingStepRead:
        if complete:
            status = (
                OnboardingStepStatus.COMPLETED
            )

        elif not required:
            status = (
                OnboardingStepStatus.OPTIONAL
            )

        elif key == current_step:
            status = (
                OnboardingStepStatus.CURRENT
            )

        else:
            status = (
                OnboardingStepStatus.PENDING
            )

        return OnboardingStepRead(
            key=key,
            label=label,
            description=description,
            complete=complete,
            status=status,
            required=required,
            href=href,
        )

    @staticmethod
    def _resolve_current_step(
        completion_map: dict[str, bool],
    ) -> str:
        for key in ONBOARDING_STEP_ORDER:
            if key not in REQUIRED_STEP_KEYS:
                continue

            if not completion_map[key]:
                return key

        return "launch"

    # ==================================================================
    # Database reads
    # ==================================================================

    async def _get_company_profile(
        self,
        tenant_id: uuid.UUID,
    ) -> CompanyProfile | None:
        result = await self.session.execute(
            select(CompanyProfile)
            .where(
                CompanyProfile.tenant_id
                == tenant_id
            )
            .limit(1)
        )

        return result.scalar_one_or_none()

    async def _get_onboarding_state(
        self,
        tenant_id: uuid.UUID,
    ) -> WorkspaceOnboarding | None:
        result = await self.session.execute(
            select(WorkspaceOnboarding)
            .where(
                WorkspaceOnboarding.tenant_id
                == tenant_id
            )
            .limit(1)
        )

        return result.scalar_one_or_none()

    async def _exists(
        self,
        statement,
    ) -> bool:
        result = await self.session.execute(
            statement
        )

        return (
            result.scalar_one_or_none()
            is not None
        )

    async def _count(
        self,
        statement,
    ) -> int:
        result = await self.session.execute(
            statement
        )

        return int(
            result.scalar_one()
        )

    # ==================================================================
    # Tenant context
    # ==================================================================

    @staticmethod
    def _tenant_context(
        *,
        user: User,
        tenant: Tenant,
        membership: TenantMembership,
    ) -> TenantContextResponse:
        return TenantContextResponse(
            user_id=str(user.id),
            tenant_id=str(tenant.id),
            tenant_slug=tenant.slug,
            tenant_status=tenant.status,
            membership_id=str(membership.id),
            role=membership.role,
            permissions=get_role_permissions(
                UserRole(
                    membership.role.value
                )
            ),
        )

    # ==================================================================
    # Slug helpers
    # ==================================================================

    @staticmethod
    def _slugify(
        value: str,
    ) -> str:
        normalized = re.sub(
            r"[^a-z0-9]+",
            "-",
            value.strip().lower(),
        )

        normalized = re.sub(
            r"-+",
            "-",
            normalized,
        ).strip("-")

        return (
            normalized[:100].strip("-")
            or "workspace"
        )

    @staticmethod
    def _candidate_slug(
        base_slug: str,
        suffix: int,
    ) -> str:
        if suffix == 1:
            return (
                base_slug[:100].strip("-")
                or "workspace"
            )

        suffix_text = (
            f"-{suffix}"
        )

        prefix = base_slug[
            : 100
            - len(suffix_text)
        ].strip("-")

        return (
            f"{prefix}"
            f"{suffix_text}"
        )
