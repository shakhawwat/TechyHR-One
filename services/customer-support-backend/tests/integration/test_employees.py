from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.security import hash_password
from app.models.agent_queue_membership import AgentQueueMembership
from app.models.staff_lifecycle_audit_event import StaffLifecycleAuditEvent
from app.models.support_agent import SupportAgentProfile
from app.models.support_queue import SupportQueue
from app.models.tenant import LEGACY_TENANT_ID, Tenant, TenantMembership, TenantMembershipRole, TenantStatus
from app.models.user import UserRole
from app.repositories.user import UserRepository


PASSWORD = "StrongPassword123!"


async def _create_staff_member(
    *,
    tenant_id: str,
    role: TenantMembershipRole = TenantMembershipRole.SUPPORT_AGENT,
    full_name: str = "Employee Lifecycle User",
) -> dict[str, str]:
    async with AsyncSessionLocal() as session:
        email = f"employee-{uuid4()}@example.com"
        user = await UserRepository(session).create(
            email=email,
            hashed_password=hash_password(PASSWORD),
            full_name=full_name,
            role=UserRole.SUPPORT_AGENT,
        )
        membership = TenantMembership(
            tenant_id=UUID(tenant_id),
            user_id=user.id,
            role=role,
            is_active=True,
        )
        session.add(membership)
        profile = SupportAgentProfile(
            tenant_id=UUID(tenant_id),
            user_id=user.id,
            availability_status="available",
            is_assignable=True,
            max_active_assignments=6,
        )
        session.add(profile)
        await session.flush()
        queue = SupportQueue(
            tenant_id=UUID(tenant_id),
            name=f"employee_queue_{uuid4().hex[:8]}",
            display_name="Employee Queue",
            is_active=True,
        )
        session.add(queue)
        await session.flush()
        session.add(
            AgentQueueMembership(
                agent_profile_id=profile.id,
                queue_id=queue.id,
                skill_level="standard",
                responsibility_type="primary",
                is_active=True,
            )
        )
        await session.commit()
        return {
            "user_id": str(user.id),
            "email": email,
            "membership_id": str(membership.id),
            "profile_id": str(profile.id),
            "queue_id": str(queue.id),
        }


async def _create_tenant_admin(*, admin_user_id: str) -> str:
    async with AsyncSessionLocal() as session:
        tenant = Tenant(
            name=f"Employee Tenant {uuid4()}",
            slug=f"employee-{uuid4()}",
            status=TenantStatus.ACTIVE,
        )
        session.add(tenant)
        await session.flush()
        session.add(
            TenantMembership(
                tenant_id=tenant.id,
                user_id=UUID(admin_user_id),
                role=TenantMembershipRole.ADMINISTRATOR,
                is_active=True,
            )
        )
        await session.commit()
        return str(tenant.id)


async def _membership_state(*, membership_id: str) -> tuple[bool, str]:
    async with AsyncSessionLocal() as session:
        membership = await session.get(TenantMembership, UUID(membership_id))
        assert membership is not None
        return membership.is_active, membership.role.value


async def _agent_disabled(*, profile_id: str) -> bool:
    async with AsyncSessionLocal() as session:
        profile = await session.get(SupportAgentProfile, UUID(profile_id))
        assert profile is not None
        active_membership = (
            await session.execute(
                select(AgentQueueMembership).where(
                    AgentQueueMembership.agent_profile_id == profile.id,
                    AgentQueueMembership.is_active.is_(True),
                )
            )
        ).scalar_one_or_none()
        return (
            not profile.is_assignable
            and profile.availability_status == "offline"
            and active_membership is None
        )


async def _staff_lifecycle_events_for_membership(
    *,
    membership_id: str,
) -> list[dict[str, object]]:
    async with AsyncSessionLocal() as session:
        events = (
            await session.execute(
                select(StaffLifecycleAuditEvent)
                .where(StaffLifecycleAuditEvent.membership_id == UUID(membership_id))
                .order_by(StaffLifecycleAuditEvent.created_at, StaffLifecycleAuditEvent.id)
            )
        ).scalars().all()
        return [
            {
                "event_type": event.event_type,
                "tenant_id": str(event.tenant_id),
                "actor_user_id": str(event.actor_user_id) if event.actor_user_id else None,
                "subject_user_id": str(event.subject_user_id) if event.subject_user_id else None,
                "membership_id": str(event.membership_id) if event.membership_id else None,
                "old_role": event.old_role,
                "new_role": event.new_role,
                "metadata_json": event.metadata_json,
            }
            for event in events
        ]


def _headers(token: str, *, tenant_id: str | None = None) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {token}"}
    if tenant_id:
        headers["X-Tenant-ID"] = tenant_id
    return headers


def _tenant_context(client: TestClient, *, headers: dict[str, str] | None = None) -> dict[str, object]:
    response = client.get("/auth/tenant-context", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def test_admin_lists_and_deactivates_tenant_local_employee(client: TestClient) -> None:
    tenant_id = str(_tenant_context(client)["tenant_id"])
    actor_user_id = client.get("/auth/me").json()["user"]["id"]
    created = client.portal.call(_create_staff_member, tenant_id=tenant_id)

    unfiltered = client.get("/employees")
    assert unfiltered.status_code == 200, unfiltered.text
    assert unfiltered.json()["page"] == 1
    assert unfiltered.json()["page_size"] == 50
    assert "total" in unfiltered.json()
    assert "employees" in unfiltered.json()

    listed = client.get(
        "/employees",
        params={"search": created["email"]},
    )
    assert listed.status_code == 200, listed.text
    assert listed.json()["page"] == 1
    assert listed.json()["page_size"] == 50
    assert listed.json()["total"] == 1
    assert len(listed.json()["employees"]) == 1
    assert listed.json()["employees"][0]["membership_id"] == created["membership_id"]

    role_changed = client.patch(
        f"/employees/{created['membership_id']}",
        json={"role": "supervisor"},
    )
    assert role_changed.status_code == 200, role_changed.text
    assert role_changed.json()["role"] == "supervisor"

    updated = client.patch(
        f"/employees/{created['membership_id']}",
        json={"is_active": False},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["is_active"] is False
    assert client.portal.call(
        _membership_state,
        membership_id=created["membership_id"],
    ) == (False, "supervisor")
    assert client.portal.call(
        _agent_disabled,
        profile_id=created["profile_id"],
    )

    reactivated = client.patch(
        f"/employees/{created['membership_id']}",
        json={"is_active": True},
    )
    assert reactivated.status_code == 200, reactivated.text
    assert reactivated.json()["is_active"] is True

    events = client.portal.call(
        _staff_lifecycle_events_for_membership,
        membership_id=created["membership_id"],
    )
    assert [event["event_type"] for event in events] == [
        "employee_role_changed",
        "employee_deactivated",
        "employee_reactivated",
    ]
    assert all(event["tenant_id"] == tenant_id for event in events)
    assert all(event["actor_user_id"] == actor_user_id for event in events)
    assert all(event["subject_user_id"] == created["user_id"] for event in events)
    assert events[0]["old_role"] == "support_agent"
    assert events[0]["new_role"] == "supervisor"
    assert all("token" not in str(event["metadata_json"]).lower() for event in events)


def test_employee_management_is_tenant_scoped(client: TestClient) -> None:
    me = client.get("/auth/me")
    admin_user_id = me.json()["user"]["id"]
    tenant_id = client.portal.call(_create_tenant_admin, admin_user_id=admin_user_id)
    created = client.portal.call(_create_staff_member, tenant_id=tenant_id)
    token = str(client.headers["authorization"]).split(" ", 1)[1]

    wrong_tenant = client.patch(
        f"/employees/{created['membership_id']}",
        headers=_headers(token, tenant_id=str(LEGACY_TENANT_ID)),
        json={"is_active": False},
    )
    assert wrong_tenant.status_code == 404


def test_employee_list_is_paginated_and_searches_inside_selected_tenant(
    client: TestClient,
) -> None:
    tenant_id = str(_tenant_context(client)["tenant_id"])
    alpha = client.portal.call(
        _create_staff_member,
        tenant_id=tenant_id,
        full_name="Alpha Employee Search",
    )
    beta = client.portal.call(
        _create_staff_member,
        tenant_id=tenant_id,
        full_name="Beta Employee Search",
    )
    other_tenant = client.portal.call(
        _create_tenant_admin,
        admin_user_id=client.get("/auth/me").json()["user"]["id"],
    )
    other = client.portal.call(
        _create_staff_member,
        tenant_id=other_tenant,
        full_name="Alpha Employee Search",
    )
    token = str(client.headers["authorization"]).split(" ", 1)[1]
    headers = _headers(token, tenant_id=tenant_id)

    first_page = client.get(
        "/employees",
        headers=headers,
        params={"page": 1, "page_size": 1},
    )
    assert first_page.status_code == 200, first_page.text
    assert first_page.json()["page"] == 1
    assert first_page.json()["page_size"] == 1
    assert first_page.json()["total"] >= 2
    assert first_page.json()["total_pages"] >= 2
    assert len(first_page.json()["employees"]) == 1

    searched = client.get(
        "/employees",
        headers=headers,
        params={
            "page": 1,
            "page_size": 50,
            "search": "Alpha Employee Search",
        },
    )
    assert searched.status_code == 200, searched.text
    membership_ids = {
        item["membership_id"]
        for item in searched.json()["employees"]
    }
    assert alpha["membership_id"] in membership_ids
    assert beta["membership_id"] not in membership_ids
    assert other["membership_id"] not in membership_ids


def test_last_active_administrator_cannot_be_deactivated(client: TestClient) -> None:
    me = client.get("/auth/me")
    assert me.status_code == 200
    tenant_id = client.portal.call(
        _create_tenant_admin,
        admin_user_id=str(me.json()["user"]["id"]),
    )
    token = str(client.headers["authorization"]).split(" ", 1)[1]
    context = _tenant_context(client, headers=_headers(token, tenant_id=tenant_id))
    membership_id = str(context["membership_id"])

    response = client.patch(
        f"/employees/{membership_id}",
        headers=_headers(token, tenant_id=tenant_id),
        json={"is_active": False},
    )
    assert response.status_code == 422
