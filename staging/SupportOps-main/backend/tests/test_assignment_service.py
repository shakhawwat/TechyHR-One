import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.core.exceptions import BusinessRuleError, ResourceConflictError
from app.models.agent_queue_membership import AgentQueueMembership
from app.models.support_agent import SupportAgentProfile
from app.models.support_queue import QueueAIHandlingMode, SupportQueue
from app.models.tenant import TenantMembershipRole
from app.models.user import User, UserRole
from app.schemas.assignment import AssignmentCandidateRead
from app.services.assignment import AssignmentService
from app.services.queue_bootstrap import (
    CANONICAL_ESCALATION_QUEUES,
    QUEUE_BOOTSTRAP_DEFINITIONS,
)


def make_queue(
    name: str = "general_support",
    *,
    is_active: bool = True,
    requires_supervisor: bool = False,
    capacity: int | None = 10,
) -> SupportQueue:
    now = datetime.now(timezone.utc)
    return SupportQueue(
        id=uuid4(),
        name=name,
        display_name=name.replace("_", " ").title(),
        description=None,
        is_active=is_active,
        requires_supervisor=requires_supervisor,
        ai_handling_mode=QueueAIHandlingMode.AI_ALLOWED,
        max_active_assignments_per_agent=capacity,
        created_at=now,
        updated_at=now,
    )


def make_profile(
    *,
    role: UserRole = UserRole.SUPPORT_AGENT,
    availability: str = "available",
    is_assignable: bool = True,
    user_active: bool = True,
    capacity: int | None = 10,
) -> SupportAgentProfile:
    now = datetime.now(timezone.utc)
    user = User(
        id=uuid4(),
        email=f"{uuid4()}@example.com",
        hashed_password="not-used",
        full_name="Assignment Agent",
        role=role,
        is_active=user_active,
        created_at=now,
        updated_at=now,
    )
    profile = SupportAgentProfile(
        id=uuid4(),
        user_id=user.id,
        availability_status=availability,
        is_assignable=is_assignable,
        max_active_assignments=capacity,
        created_at=now,
        updated_at=now,
    )
    profile.user = user
    profile.memberships = []
    return profile


def add_membership(
    profile: SupportAgentProfile,
    queue: SupportQueue,
    *,
    skill_level: str = "standard",
    is_active: bool = True,
) -> AgentQueueMembership:
    now = datetime.now(timezone.utc)
    membership = AgentQueueMembership(
        id=uuid4(),
        agent_profile_id=profile.id,
        queue_id=queue.id,
        skill_level=skill_level,
        is_active=is_active,
        created_at=now,
        updated_at=now,
    )
    membership.queue = queue
    membership.agent_profile = profile
    profile.memberships.append(membership)
    return membership


@pytest.mark.parametrize(
    ("name", "valid"),
    [
        ("general_support", True),
        ("billing_support", True),
        ("refund_review", True),
        ("returns_team", True),
        ("payment_risk", True),
        ("fraud_review", True),
        ("shipping_support", True),
        ("supervisor_review", True),
        ("General_Support", False),
        ("unknown_queue", False),
        ("bad-name", False),
    ],
)
def test_queue_name_validation(name: str, valid: bool) -> None:
    if valid:
        AssignmentService._validate_queue_name(name)
        return

    with pytest.raises(BusinessRuleError):
        AssignmentService._validate_queue_name(name)


def test_queue_bootstrap_definitions_match_canonical_queues() -> None:
    assert {
        definition.name
        for definition in QUEUE_BOOTSTRAP_DEFINITIONS
    } == CANONICAL_ESCALATION_QUEUES


def test_effective_capacity_uses_most_conservative_limit() -> None:
    service = AssignmentService(session=SimpleNamespace())
    queue = make_queue(capacity=6)
    profile = make_profile(capacity=3)

    assert service._effective_capacity(profile, queue) == 3

    profile.max_active_assignments = None
    assert service._effective_capacity(profile, queue) == 6

    queue.max_active_assignments_per_agent = None
    assert service._effective_capacity(profile, queue) == 10


def test_ticket_sla_risk_from_persisted_values() -> None:
    service = AssignmentService(session=SimpleNamespace())
    now = datetime.now(timezone.utc)

    assert service._ticket_sla_risk_from_values(
        created_at=now - timedelta(minutes=10),
        sla_due_at=None,
    ) == "not_tracked"
    assert service._ticket_sla_risk_from_values(
        created_at=now,
        sla_due_at=now + timedelta(hours=4),
    ) == "healthy"
    assert service._ticket_sla_risk_from_values(
        created_at=now - timedelta(hours=3),
        sla_due_at=now + timedelta(hours=1),
    ) == "warning"
    assert service._ticket_sla_risk_from_values(
        created_at=now - timedelta(hours=5),
        sla_due_at=now - timedelta(minutes=1),
    ) == "breached"


@pytest.mark.parametrize(
    ("queue_name", "skill_level", "allowed"),
    [
        ("general_support", "trainee", True),
        ("shipping_support", "trainee", True),
        ("payment_risk", "trainee", False),
        ("payment_risk", "standard", True),
        ("fraud_review", "trainee", False),
        ("fraud_review", "senior", True),
        ("fraud_review", "specialist", True),
        ("supervisor_review", "trainee", False),
        ("supervisor_review", "standard", True),
    ],
)
def test_automatic_skill_restrictions(
    queue_name: str,
    skill_level: str,
    allowed: bool,
) -> None:
    assert (
        AssignmentService._skill_allowed_for_auto(queue_name, skill_level)
        is allowed
    )


def test_fraud_queue_excludes_trainee_membership() -> None:
    service = AssignmentService(session=SimpleNamespace())
    queue = make_queue("fraud_review")
    profile = make_profile()

    with pytest.raises(ResourceConflictError):
        service._validate_membership_restriction(
            profile=profile,
            queue=queue,
            tenant_role=TenantMembershipRole.SUPPORT_AGENT,
            skill_level="trainee",
            responsibility_type="primary",
        )


def test_supervisor_queue_excludes_normal_staff() -> None:
    service = AssignmentService(session=SimpleNamespace())
    queue = make_queue(
        "supervisor_review",
        requires_supervisor=True,
    )
    profile = make_profile(role=UserRole.SUPPORT_AGENT)

    with pytest.raises(ResourceConflictError):
        service._validate_membership_restriction(
            profile=profile,
            queue=queue,
            tenant_role=TenantMembershipRole.SUPPORT_AGENT,
            skill_level="senior",
            responsibility_type="primary",
        )


def test_supervisor_queue_accepts_supervisor() -> None:
    service = AssignmentService(session=SimpleNamespace())
    queue = make_queue(
        "supervisor_review",
        requires_supervisor=True,
    )
    profile = make_profile(role=UserRole.SUPERVISOR)

    service._validate_membership_restriction(
        profile=profile,
        queue=queue,
        tenant_role=TenantMembershipRole.SUPERVISOR,
        skill_level="senior",
        responsibility_type="primary",
    )


def test_active_membership_excludes_inactive_membership() -> None:
    queue = make_queue()
    profile = make_profile()
    add_membership(profile, queue, is_active=False)

    assert AssignmentService._active_membership(profile, queue.id) is None


def test_sensitive_assignment_event_metadata_is_removed() -> None:
    sanitized = AssignmentService._sanitize_metadata(
        {
            "recommended_queue": "payment_risk",
            "triggering_message": "My card number is 4111...",
            "api_token": "secret",
            "nested": {
                "customer_message": "private",
                "safe": "ok",
            },
        }
    )

    assert sanitized == {
        "recommended_queue": "payment_risk",
        "nested": {"safe": "ok"},
    }


def test_normal_queue_selection_reason_prioritizes_workload() -> None:
    queue = make_queue("billing_support")

    assert "weighted workload" in AssignmentService._selection_reason(
        queue
    )


def test_fraud_queue_selection_reason_prioritizes_skill() -> None:
    queue = make_queue("fraud_review")

    assert "highest suitable skill" in AssignmentService._selection_reason(
        queue
    )


def test_deterministic_candidate_sort_for_normal_queue() -> None:
    first = AssignmentCandidateRead(
        agent_profile_id=uuid4(),
        agent_user_id=uuid4(),
        agent_full_name="First",
        user_role="support_agent",
        skill_level="standard",
        responsibility_type="primary",
        active_workload=0,
        capacity=5,
        remaining_capacity=5,
    )
    second = AssignmentCandidateRead(
        agent_profile_id=uuid4(),
        agent_user_id=uuid4(),
        agent_full_name="Second",
        user_role="support_agent",
        skill_level="specialist",
        responsibility_type="primary",
        active_workload=1,
        capacity=5,
        remaining_capacity=4,
    )

    sorted_candidates = sorted(
        [second, first],
        key=lambda candidate: (
            candidate.active_workload,
            -{"standard": 2, "specialist": 4}[candidate.skill_level],
            str(candidate.agent_profile_id),
        ),
    )

    assert sorted_candidates[0] == first


def test_deterministic_candidate_sort_for_fraud_queue_prefers_skill() -> None:
    senior = AssignmentCandidateRead(
        agent_profile_id=uuid4(),
        agent_user_id=uuid4(),
        agent_full_name="Senior",
        user_role="support_agent",
        skill_level="senior",
        responsibility_type="primary",
        active_workload=0,
        capacity=5,
        remaining_capacity=5,
    )
    specialist = AssignmentCandidateRead(
        agent_profile_id=uuid4(),
        agent_user_id=uuid4(),
        agent_full_name="Specialist",
        user_role="support_agent",
        skill_level="specialist",
        responsibility_type="primary",
        active_workload=1,
        capacity=5,
        remaining_capacity=4,
    )

    sorted_candidates = sorted(
        [senior, specialist],
        key=lambda candidate: (
            -{"senior": 3, "specialist": 4}[candidate.skill_level],
            candidate.active_workload,
            str(candidate.agent_profile_id),
        ),
    )

    assert sorted_candidates[0] == specialist


def test_preview_uses_selection_without_mutating_assignment_state() -> None:
    async def run() -> None:
        service = AssignmentService(session=SimpleNamespace())
        queue = make_queue()
        candidate = AssignmentCandidateRead(
            agent_profile_id=uuid4(),
            agent_user_id=uuid4(),
            agent_full_name="Preview Agent",
            user_role="support_agent",
            skill_level="standard",
        responsibility_type="primary",
        active_workload=0,
            capacity=5,
            remaining_capacity=5,
        )

        async def select_stub(**_: object) -> SimpleNamespace:
            return SimpleNamespace(
                queue=queue,
                candidates=[candidate],
                selected=candidate,
                recommended_queue="general_support",
                warnings=[],
            )

        async def count_stub(_: object) -> int:
            return 0

        service._select_automatic_agent = select_stub  # type: ignore[method-assign]
        service._count_active_queue_assignments = count_stub  # type: ignore[method-assign]

        preview = await service.preview_assignment(
            ticket_id=uuid4(),
            explicit_queue_id=queue.id,
        )

        assert preview.selected_agent == candidate
        assert preview.eligible_agents == [candidate]

    asyncio.run(run())
