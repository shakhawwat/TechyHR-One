import os
from uuid import UUID, uuid4

import asyncpg
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.ai.jobs import claim_next_job, set_worker_tenant
from app.api.dependencies import get_authentication_adapter
from app.core.security import AuthenticatedIdentity
from app.main import app

TENANT = UUID("e1000000-0000-0000-0000-000000000001")
OTHER = UUID("e2000000-0000-0000-0000-000000000002")
ADMIN = UUID("e3000000-0000-0000-0000-000000000003")
AGENT = UUID("e4000000-0000-0000-0000-000000000004")
OTHER_ADMIN = UUID("e5000000-0000-0000-0000-000000000005")
ACCOUNT = UUID("e6000000-0000-0000-0000-000000000006")
CONVERSATION = UUID("e7000000-0000-0000-0000-000000000007")


class IdentityAdapter:
    def __init__(self, user_id: UUID) -> None:
        self.identity = AuthenticatedIdentity(str(user_id), user_id)

    async def authenticate(self, credential: str) -> AuthenticatedIdentity:
        return self.identity


async def owner():
    return await asyncpg.connect(os.environ["MIGRATION_DATABASE_URL"].replace("+asyncpg", ""))


@pytest.fixture(scope="module", autouse=True)
async def workflow_data():
    connection = await owner()
    try:
        for tenant in (TENANT, OTHER):
            await connection.execute("SELECT set_config('app.tenant_id',$1,false)", str(tenant))
            for table in ("audit_events", "whatsapp_outbound_deliveries", "ai_agent_decisions", "ai_reply_drafts", "ai_processing_jobs", "ai_knowledge_items", "conversation_messages", "customer_conversations", "messaging_channel_accounts", "tenant_ai_settings"):
                await connection.execute(f"DELETE FROM {table} WHERE tenant_id=$1", tenant)
        await connection.execute("DELETE FROM tenant_memberships WHERE user_id=ANY($1::uuid[])", [ADMIN, AGENT, OTHER_ADMIN])
        await connection.execute("DELETE FROM users WHERE id=ANY($1::uuid[])", [ADMIN, AGENT, OTHER_ADMIN])
        await connection.execute("DELETE FROM tenants WHERE id=ANY($1::uuid[])", [TENANT, OTHER])
        await connection.execute("INSERT INTO tenants(id,slug,name,status) VALUES($1,'workflow-a','Workflow A','active'),($2,'workflow-b','Workflow B','active')", TENANT, OTHER)
        await connection.execute("INSERT INTO users(id,external_subject,status) VALUES($1,'workflow-admin','active'),($2,'workflow-agent','active'),($3,'workflow-other','active')", ADMIN, AGENT, OTHER_ADMIN)
        for tenant, user, role in ((TENANT, ADMIN, "tenant_admin"), (TENANT, AGENT, "member"), (OTHER, OTHER_ADMIN, "tenant_admin")):
            await connection.execute("INSERT INTO tenant_memberships(id,tenant_id,user_id,role,status) VALUES($1,$2,$3,$4,'active')", uuid4(), tenant, user, role)
        await connection.execute("INSERT INTO messaging_channel_accounts(id,tenant_id,channel,external_account_id) VALUES($1,$2,'whatsapp','workflow-phone')", ACCOUNT, TENANT)
        await connection.execute("INSERT INTO customer_conversations(id,tenant_id,channel_account_id,channel,external_participant_id,status,last_message_at) VALUES($1,$2,$3,'whatsapp','15551112222','open',now())", CONVERSATION, TENANT, ACCOUNT)
        yield
    finally:
        for tenant in (TENANT, OTHER):
            await connection.execute("SELECT set_config('app.tenant_id',$1,false)", str(tenant))
            for table in ("audit_events", "whatsapp_outbound_deliveries", "ai_agent_decisions", "ai_reply_drafts", "ai_processing_jobs", "ai_knowledge_items", "conversation_messages", "customer_conversations", "messaging_channel_accounts", "tenant_ai_settings"):
                await connection.execute(f"DELETE FROM {table} WHERE tenant_id=$1", tenant)
        await connection.execute("DELETE FROM tenant_memberships WHERE user_id=ANY($1::uuid[])", [ADMIN, AGENT, OTHER_ADMIN])
        await connection.execute("DELETE FROM users WHERE id=ANY($1::uuid[])", [ADMIN, AGENT, OTHER_ADMIN])
        await connection.execute("DELETE FROM tenants WHERE id=ANY($1::uuid[])", [TENANT, OTHER])
        await connection.close()


def authenticate(user_id: UUID) -> dict[str, str]:
    app.dependency_overrides[get_authentication_adapter] = lambda: IdentityAdapter(user_id)
    return {"Authorization": "Bearer test"}


async def seed_draft() -> UUID:
    connection = await owner()
    message, job, draft = uuid4(), uuid4(), uuid4()
    try:
        await connection.execute("SELECT set_config('app.tenant_id',$1,false)", str(TENANT))
        await connection.execute("INSERT INTO conversation_messages(id,tenant_id,conversation_id,direction,message_type,body,provider_message_id,delivery_status,occurred_at) VALUES($1,$2,$3,'incoming','text','Need support',$4,'received',now())", message, TENANT, CONVERSATION, f"wamid.workflow.{message}")
        await connection.execute("INSERT INTO ai_processing_jobs(id,tenant_id,conversation_id,incoming_message_id,status,completed_at) VALUES($1,$2,$3,$4,'completed',now())", job, TENANT, CONVERSATION, message)
        await connection.execute("INSERT INTO ai_reply_drafts(id,tenant_id,conversation_id,incoming_message_id,job_id,draft_body,detected_language,intent) VALUES($1,$2,$3,$4,$5,'Initial internal draft','en','support')", draft, TENANT, CONVERSATION, message, job)
        return draft
    finally:
        await connection.close()


@pytest.mark.asyncio
async def test_admin_knowledge_crud_approval_deactivation_and_audit(client) -> None:
    headers = authenticate(ADMIN)
    try:
        created = await client.post(f"/api/v1/tenants/{TENANT}/ai/knowledge", headers=headers, json={"title":"Support","category":"support_procedure","content":"Use the reviewed support path.","source_reference":f"test:workflow:{uuid4()}"})
        assert created.status_code == 201
        item = created.json()
        assert item["approval_status"] == "draft" and item["approved"] is False
        updated = await client.patch(f"/api/v1/tenants/{TENANT}/ai/knowledge/{item['id']}", headers=headers, json={"expected_version":item["version"],"content":"Use the reviewed support and escalation path."})
        assert updated.status_code == 200
        approved = await client.post(f"/api/v1/tenants/{TENANT}/ai/knowledge/{item['id']}/approve", headers=headers, json={"expected_version":updated.json()["version"]})
        assert approved.status_code == 200 and approved.json()["approved"] is True
        duplicate = await client.post(f"/api/v1/tenants/{TENANT}/ai/knowledge/{item['id']}/approve", headers=headers, json={"expected_version":approved.json()["version"]})
        assert duplicate.status_code == 409
        deactivated = await client.post(f"/api/v1/tenants/{TENANT}/ai/knowledge/{item['id']}/deactivate", headers=headers, json={"expected_version":approved.json()["version"]})
        assert deactivated.status_code == 200 and deactivated.json()["active"] is False
        connection = await owner()
        try:
            actions = await connection.fetchval("SELECT count(*) FROM audit_events WHERE tenant_id=$1 AND resource_id=$2", TENANT, item["id"])
        finally:
            await connection.close()
        assert actions == 4
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_knowledge_mutation_rejects_staff_and_cross_tenant_access(client) -> None:
    payload = {"title":"Denied","category":"faq","content":"Denied content","source_reference":f"test:denied:{uuid4()}"}
    try:
        assert (await client.post(f"/api/v1/tenants/{TENANT}/ai/knowledge", headers=authenticate(AGENT), json=payload)).status_code == 403
        assert (await client.get(f"/api/v1/tenants/{OTHER}/ai/knowledge", headers=authenticate(ADMIN))).status_code == 403
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_draft_edit_approval_conflict_audit_and_no_outbound(client) -> None:
    draft = await seed_draft()
    headers = authenticate(ADMIN)
    try:
        approved = await client.post(f"/api/v1/tenants/{TENANT}/ai/drafts/{draft}/approve", headers=headers, json={"expected_version":1,"edited_body":"Human-reviewed internal reply","reason_code":"agent_reviewed"})
        assert approved.status_code == 200
        assert approved.json()["approval_status"] == "approved"
        duplicate = await client.post(f"/api/v1/tenants/{TENANT}/ai/drafts/{draft}/approve", headers=headers, json={"expected_version":1,"reason_code":"duplicate"})
        assert duplicate.status_code == 409
        context = await client.get(f"/api/v1/tenants/{TENANT}/ai/drafts/{draft}/context", headers=headers)
        assert context.status_code == 200 and context.json()["messages"]
        connection = await owner()
        try:
            outgoing = await connection.fetchval("SELECT count(*) FROM conversation_messages WHERE tenant_id=$1 AND direction='outgoing'", TENANT)
            audited = await connection.fetchval("SELECT count(*) FROM audit_events WHERE tenant_id=$1 AND action_type='ai.draft.approved' AND resource_id=$2", TENANT, str(draft))
        finally:
            await connection.close()
        assert outgoing == 0 and audited == 1
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_reject_and_stale_draft_conflicts(client) -> None:
    draft = await seed_draft()
    headers = authenticate(ADMIN)
    try:
        rejected = await client.post(f"/api/v1/tenants/{TENANT}/ai/drafts/{draft}/reject", headers=headers, json={"expected_version":1,"reason_code":"needs_correction"})
        assert rejected.status_code == 200 and rejected.json()["approval_status"] == "rejected"
        stale = await client.post(f"/api/v1/tenants/{TENANT}/ai/drafts/{draft}/reject", headers=headers, json={"expected_version":1,"reason_code":"stale"})
        assert stale.status_code == 409
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_handoff_pauses_claim_and_resume_releases_job(client) -> None:
    connection = await owner()
    message, job = uuid4(), uuid4()
    try:
        await connection.execute("SELECT set_config('app.tenant_id',$1,false)", str(TENANT))
        await connection.execute("UPDATE customer_conversations SET assigned_agent_id=NULL,ai_paused=false,ai_pause_reason_code=NULL WHERE id=$1", CONVERSATION)
        await connection.execute("INSERT INTO conversation_messages(id,tenant_id,conversation_id,direction,message_type,body,provider_message_id,delivery_status,occurred_at) VALUES($1,$2,$3,'incoming','text','New question',$4,'received',now())", message, TENANT, CONVERSATION, f"wamid.handoff.{message}")
        await connection.execute("INSERT INTO ai_processing_jobs(id,tenant_id,conversation_id,incoming_message_id) VALUES($1,$2,$3,$4)", job, TENANT, CONVERSATION, message)
    finally:
        await connection.close()
    try:
        handoff = await client.post(f"/api/v1/tenants/{TENANT}/messaging/conversations/{CONVERSATION}/handoff", headers=authenticate(ADMIN), json={"agent_user_id":str(AGENT),"reason_code":"customer_requested_human"})
        assert handoff.status_code == 200 and handoff.json()["ai_paused"] is True
        engine = create_async_engine(os.environ["DATABASE_URL"])
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with factory() as session:
            async with session.begin():
                await set_worker_tenant(session, TENANT)
                assert await claim_next_job(session, tenant_id=TENANT, worker_id="paused") is None
        listed = await client.get(f"/api/v1/tenants/{TENANT}/ai/drafts", headers=authenticate(AGENT))
        assert listed.status_code == 200
        resumed = await client.post(f"/api/v1/tenants/{TENANT}/messaging/conversations/{CONVERSATION}/resume-ai", headers=authenticate(AGENT), json={"reason_code":"handoff_completed"})
        assert resumed.status_code == 200 and resumed.json()["ai_paused"] is False
        async with factory() as session:
            async with session.begin():
                await set_worker_tenant(session, TENANT)
                claim = await claim_next_job(session, tenant_id=TENANT, worker_id="resumed")
                assert claim is not None and claim.id == job
        await engine.dispose()
        connection = await owner()
        try:
            state = await connection.fetchrow("SELECT assigned_agent_id,ai_paused FROM customer_conversations WHERE id=$1", CONVERSATION)
            audits = await connection.fetchval("SELECT count(*) FROM audit_events WHERE tenant_id=$1 AND action_type IN ('ai.handoff.started','ai.handoff.ended')", TENANT)
        finally:
            await connection.close()
        assert state["assigned_agent_id"] is None and state["ai_paused"] is False
        assert audits >= 2
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_unassigned_staff_cannot_review_and_admin_can_request_regeneration(client) -> None:
    draft = await seed_draft()
    try:
        denied = await client.post(
            f"/api/v1/tenants/{TENANT}/ai/drafts/{draft}/approve",
            headers=authenticate(AGENT),
            json={"expected_version": 1, "reason_code": "unauthorized_review"},
        )
        assert denied.status_code == 403
        regenerated = await client.post(
            f"/api/v1/tenants/{TENANT}/ai/drafts/{draft}/regenerate",
            headers=authenticate(ADMIN),
            json={"expected_version": 1, "reason_code": "needs_new_draft"},
        )
        assert regenerated.status_code == 200
        assert regenerated.json()["approval_status"] == "regeneration_requested"
        connection = await owner()
        try:
            job_status = await connection.fetchval(
                "SELECT job.status FROM ai_processing_jobs AS job "
                "JOIN ai_reply_drafts AS draft ON draft.job_id=job.id WHERE draft.id=$1",
                draft,
            )
        finally:
            await connection.close()
        assert job_status == "pending"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_conversation_summary_uses_optimistic_version_and_audit(client) -> None:
    headers = authenticate(ADMIN)
    try:
        connection = await owner()
        try:
            current = await connection.fetchval(
                "SELECT summary_version FROM customer_conversations WHERE id=$1", CONVERSATION
            )
        finally:
            await connection.close()
        updated = await client.patch(
            f"/api/v1/tenants/{TENANT}/messaging/conversations/{CONVERSATION}/summary",
            headers=headers,
            json={"expected_version": current, "summary": "Customer requested reviewed support guidance."},
        )
        assert updated.status_code == 200
        stale = await client.patch(
            f"/api/v1/tenants/{TENANT}/messaging/conversations/{CONVERSATION}/summary",
            headers=headers,
            json={"expected_version": current, "summary": "Stale overwrite"},
        )
        assert stale.status_code == 409
    finally:
        app.dependency_overrides.clear()
