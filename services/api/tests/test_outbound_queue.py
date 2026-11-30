import os
from uuid import UUID, uuid4

import asyncpg
import pytest
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.ai.jobs import AIJobWorker
from app.ai.schemas import DecisionStatus, DraftReply, QualityDecision
from app.api.dependencies import get_authentication_adapter
from app.core.config import Settings
from app.core.security import AuthenticatedIdentity
from app.main import app
from app.messaging.outbound import WhatsAppDeliveryWorker
from app.messaging.service import process_whatsapp_webhook
from app.messaging.whatsapp import WhatsAppAPIError, WhatsAppSendResult

TENANT = UUID("f1000000-0000-0000-0000-000000000001")
ADMIN = UUID("f2000000-0000-0000-0000-000000000002")
AGENT = UUID("f3000000-0000-0000-0000-000000000003")
ACCOUNT = UUID("f4000000-0000-0000-0000-000000000004")
CONVERSATION = UUID("f5000000-0000-0000-0000-000000000005")


class IdentityAdapter:
    def __init__(self, user_id: UUID) -> None:
        self.identity = AuthenticatedIdentity(str(user_id), user_id)

    async def authenticate(self, credential: str) -> AuthenticatedIdentity:
        return self.identity


class FakeClient:
    def __init__(self, *, ambiguous: bool = False) -> None:
        self.calls = 0
        self.ambiguous = ambiguous

    async def send(self, **values):
        self.calls += 1
        if self.ambiguous:
            raise WhatsAppAPIError(
                "synthetic timeout", category="timeout", response_received=False,
                message_acceptance="unknown",
            )
        return WhatsAppSendResult("wamid.queue.mock")


class ApprovedBackend:
    async def draft(self, request, intake):
        return DraftReply(
            text="Grounded automatic draft",
            grounded_knowledge_ids=(request.knowledge[0].id,),
        )

    async def review(self, request, intake, draft):
        return QualityDecision(
            status=DecisionStatus.APPROVED, reason="Grounded and safe", confidence=0.95
        )


def enabled_settings() -> Settings:
    return Settings(
        environment="test", whatsapp_messaging_enabled=True,
        meta_app_id="app", meta_app_secret=SecretStr("secret"),
        whatsapp_access_token=SecretStr("token"), whatsapp_phone_number_id="queue-phone",
        whatsapp_business_account_id="business", whatsapp_webhook_verify_token=SecretStr("verify"),
    )


async def owner():
    return await asyncpg.connect(os.environ["MIGRATION_DATABASE_URL"].replace("+asyncpg", ""))


@pytest.fixture(scope="module", autouse=True)
async def outbound_data():
    connection = await owner()
    try:
        await connection.execute("SELECT set_config('app.tenant_id',$1,false)", str(TENANT))
        for table in ("audit_events", "whatsapp_outbound_deliveries", "ai_agent_decisions", "ai_reply_drafts", "ai_processing_jobs", "ai_knowledge_items", "messaging_webhook_events", "conversation_messages", "customer_conversations", "messaging_channel_accounts", "tenant_ai_settings"):
            await connection.execute(f"DELETE FROM {table} WHERE tenant_id=$1", TENANT)
        await connection.execute("DELETE FROM tenant_memberships WHERE user_id=ANY($1::uuid[])", [ADMIN, AGENT])
        await connection.execute("DELETE FROM users WHERE id=ANY($1::uuid[])", [ADMIN, AGENT])
        await connection.execute("DELETE FROM tenants WHERE id=$1", TENANT)
        await connection.execute("INSERT INTO tenants(id,slug,name,status) VALUES($1,'outbound-test','Outbound Test','active')", TENANT)
        await connection.execute("INSERT INTO users(id,external_subject,status) VALUES($1,'outbound-admin','active'),($2,'outbound-agent','active')", ADMIN, AGENT)
        await connection.execute("INSERT INTO tenant_memberships(id,tenant_id,user_id,role,status) VALUES($1,$2,$3,'tenant_admin','active'),($4,$2,$5,'member','active')", uuid4(), TENANT, ADMIN, uuid4(), AGENT)
        await connection.execute("INSERT INTO messaging_channel_accounts(id,tenant_id,channel,external_account_id) VALUES($1,$2,'whatsapp','queue-phone')", ACCOUNT, TENANT)
        await connection.execute("INSERT INTO customer_conversations(id,tenant_id,channel_account_id,channel,external_participant_id,status,last_customer_message_at,last_message_at) VALUES($1,$2,$3,'whatsapp','15554443333','open',now(),now())", CONVERSATION, TENANT, ACCOUNT)
        await connection.execute("INSERT INTO tenant_ai_settings(tenant_id,mode) VALUES($1,'suggest')", TENANT)
        yield
    finally:
        await connection.execute("SELECT set_config('app.tenant_id',$1,false)", str(TENANT))
        for table in ("audit_events", "whatsapp_outbound_deliveries", "ai_agent_decisions", "ai_reply_drafts", "ai_processing_jobs", "ai_knowledge_items", "messaging_webhook_events", "conversation_messages", "customer_conversations", "messaging_channel_accounts", "tenant_ai_settings"):
            await connection.execute(f"DELETE FROM {table} WHERE tenant_id=$1", TENANT)
        await connection.execute("DELETE FROM tenant_memberships WHERE user_id=ANY($1::uuid[])", [ADMIN, AGENT])
        await connection.execute("DELETE FROM users WHERE id=ANY($1::uuid[])", [ADMIN, AGENT])
        await connection.execute("DELETE FROM tenants WHERE id=$1", TENANT)
        await connection.close()


@pytest.fixture(autouse=True)
async def clean_deliveries(outbound_data):
    connection = await owner()
    try:
        await connection.execute("SELECT set_config('app.tenant_id',$1,false)", str(TENANT))
        await connection.execute("DELETE FROM audit_events WHERE tenant_id=$1", TENANT)
        await connection.execute("DELETE FROM whatsapp_outbound_deliveries WHERE tenant_id=$1", TENANT)
        await connection.execute("DELETE FROM ai_agent_decisions WHERE tenant_id=$1", TENANT)
        await connection.execute("DELETE FROM ai_reply_drafts WHERE tenant_id=$1", TENANT)
        await connection.execute("DELETE FROM ai_processing_jobs WHERE tenant_id=$1", TENANT)
        await connection.execute("DELETE FROM ai_knowledge_items WHERE tenant_id=$1", TENANT)
        await connection.execute("DELETE FROM messaging_webhook_events WHERE tenant_id=$1", TENANT)
        await connection.execute("DELETE FROM conversation_messages WHERE tenant_id=$1", TENANT)
        await connection.execute("UPDATE customer_conversations SET assigned_agent_id=NULL,ai_paused=false,last_customer_message_at=now() WHERE id=$1", CONVERSATION)
        await connection.execute("UPDATE tenant_ai_settings SET mode='suggest',auto_outbound_authorized=false,version=1 WHERE tenant_id=$1", TENANT)
        yield
    finally:
        await connection.close()


def auth(user: UUID) -> dict[str, str]:
    app.dependency_overrides[get_authentication_adapter] = lambda: IdentityAdapter(user)
    return {"Authorization": "Bearer synthetic"}


async def seed_draft(*, approved: bool = False) -> UUID:
    connection = await owner()
    message, job, draft = uuid4(), uuid4(), uuid4()
    try:
        await connection.execute("SELECT set_config('app.tenant_id',$1,false)", str(TENANT))
        await connection.execute("INSERT INTO conversation_messages(id,tenant_id,conversation_id,direction,message_type,body,provider_message_id,delivery_status,occurred_at) VALUES($1,$2,$3,'incoming','text','Question',$4,'received',now())", message, TENANT, CONVERSATION, f"wamid.queue.{message}")
        await connection.execute("INSERT INTO ai_processing_jobs(id,tenant_id,conversation_id,incoming_message_id,status,completed_at) VALUES($1,$2,$3,$4,'completed',now())", job, TENANT, CONVERSATION, message)
        await connection.execute("INSERT INTO ai_reply_drafts(id,tenant_id,conversation_id,incoming_message_id,job_id,draft_body,detected_language,intent,approval_status,grounded_knowledge_ids) VALUES($1,$2,$3,$4,$5,'Grounded internal reply','en','support',$6,$7)", draft, TENANT, CONVERSATION, message, job, "approved" if approved else "pending", [uuid4()])
        await connection.execute("INSERT INTO ai_agent_decisions(id,tenant_id,job_id,decision,reason_code,escalation_required,model_calls) VALUES($1,$2,$3,'draft','decision_draft',false,2)", uuid4(), TENANT, job)
        return draft
    finally:
        await connection.close()


@pytest.mark.asyncio
async def test_initial_suggest_and_auto_rejected_while_outbound_disabled(client) -> None:
    try:
        current = await client.get(f"/api/v1/tenants/{TENANT}/ai/settings", headers=auth(ADMIN))
        assert current.status_code == 200 and current.json()["mode"] == "suggest"
        auto = await client.put(
            f"/api/v1/tenants/{TENANT}/ai/settings", headers=auth(ADMIN),
            json={"expected_version": current.json()["version"], "mode":"auto", "authorize_auto_outbound":True},
        )
        assert auto.status_code == 409
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_approve_enqueue_is_idempotent_and_disabled_worker_does_nothing(client) -> None:
    draft = await seed_draft()
    payload = {"expected_version":1,"reason_code":"approved_for_queue","idempotency_key":f"draft:{draft}"}
    try:
        first = await client.post(f"/api/v1/tenants/{TENANT}/ai/drafts/{draft}/approve-and-enqueue", headers=auth(ADMIN), json=payload)
        second = await client.post(f"/api/v1/tenants/{TENANT}/ai/drafts/{draft}/approve-and-enqueue", headers=auth(ADMIN), json=payload)
        assert first.status_code == second.status_code == 202
        assert first.json()["id"] == second.json()["id"]
        connection = await owner()
        try:
            assert await connection.fetchval("SELECT count(*) FROM whatsapp_outbound_deliveries WHERE tenant_id=$1", TENANT) == 1
            assert await connection.fetchval("SELECT count(*) FROM conversation_messages WHERE tenant_id=$1 AND direction='outgoing'", TENANT) == 1
        finally:
            await connection.close()
        engine = create_async_engine(os.environ["DATABASE_URL"])
        worker = WhatsAppDeliveryWorker(async_sessionmaker(engine, expire_on_commit=False), tenant_id=TENANT, worker_id="disabled", settings=Settings(environment="test"), client=FakeClient())
        assert await worker.process_once() is False
        await engine.dispose()
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_mock_delivery_success_tracks_provider_without_duplicate(client) -> None:
    draft = await seed_draft()
    try:
        queued = await client.post(f"/api/v1/tenants/{TENANT}/ai/drafts/{draft}/approve-and-enqueue", headers=auth(ADMIN), json={"expected_version":1,"reason_code":"approved_for_queue","idempotency_key":f"success:{draft}"})
        assert queued.status_code == 202
        fake = FakeClient()
        engine = create_async_engine(os.environ["DATABASE_URL"])
        worker = WhatsAppDeliveryWorker(async_sessionmaker(engine, expire_on_commit=False), tenant_id=TENANT, worker_id="success", settings=enabled_settings(), client=fake)
        assert await worker.process_once() is True
        assert await worker.process_once() is False
        assert fake.calls == 1
        connection = await owner()
        try:
            state = await connection.fetchrow("SELECT status,provider_message_id FROM whatsapp_outbound_deliveries WHERE id=$1", UUID(queued.json()["id"]))
        finally:
            await connection.close()
        assert tuple(state) == ("sent", "wamid.queue.mock")
        await engine.dispose()
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_ambiguous_timeout_is_never_retried(client) -> None:
    draft = await seed_draft()
    try:
        queued = await client.post(f"/api/v1/tenants/{TENANT}/ai/drafts/{draft}/approve-and-enqueue", headers=auth(ADMIN), json={"expected_version":1,"reason_code":"approved_for_queue","idempotency_key":f"ambiguous:{draft}"})
        assert queued.status_code == 202
        fake = FakeClient(ambiguous=True)
        engine = create_async_engine(os.environ["DATABASE_URL"])
        worker = WhatsAppDeliveryWorker(async_sessionmaker(engine, expire_on_commit=False), tenant_id=TENANT, worker_id="ambiguous", settings=enabled_settings(), client=fake)
        assert await worker.process_once() is True
        assert await worker.process_once() is False
        assert fake.calls == 1
        connection = await owner()
        try:
            assert await connection.fetchval("SELECT status FROM whatsapp_outbound_deliveries WHERE id=$1", UUID(queued.json()["id"])) == "ambiguous"
        finally:
            await connection.close()
        await engine.dispose()
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_closed_window_and_unassigned_staff_cannot_enqueue(client) -> None:
    draft = await seed_draft()
    try:
        denied = await client.post(f"/api/v1/tenants/{TENANT}/ai/drafts/{draft}/approve-and-enqueue", headers=auth(AGENT), json={"expected_version":1,"reason_code":"not_assigned","idempotency_key":f"denied:{draft}"})
        assert denied.status_code == 403
        connection = await owner()
        try:
            await connection.execute("UPDATE customer_conversations SET last_customer_message_at=now()-interval '25 hours' WHERE id=$1", CONVERSATION)
        finally:
            await connection.close()
        closed = await client.post(f"/api/v1/tenants/{TENANT}/ai/drafts/{draft}/approve-and-enqueue", headers=auth(ADMIN), json={"expected_version":1,"reason_code":"window_closed","idempotency_key":f"closed:{draft}"})
        assert closed.status_code == 409
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_off_mode_persists_inbound_without_creating_ai_job() -> None:
    connection = await owner()
    try:
        await connection.execute("UPDATE tenant_ai_settings SET mode='off' WHERE tenant_id=$1", TENANT)
    finally:
        await connection.close()
    engine = create_async_engine(os.environ["DATABASE_URL"])
    factory = async_sessionmaker(engine, expire_on_commit=False)
    payload = {"entry":[{"changes":[{"value":{
        "metadata":{"phone_number_id":"queue-phone"},
        "messages":[{"id":f"wamid.off.{uuid4()}","from":"15550009999",
                     "timestamp":"1795046400","type":"text","text":{"body":"Hello"}}],
    }}]}]}
    async with factory() as session:
        async with session.begin():
            result = await process_whatsapp_webhook(session, payload)
    assert result["processed"] == 1
    connection = await owner()
    try:
        assert await connection.fetchval(
            "SELECT count(*) FROM conversation_messages WHERE tenant_id=$1 AND provider_message_id LIKE 'wamid.off.%'",
            TENANT,
        ) == 1
        assert await connection.fetchval(
            "SELECT count(*) FROM ai_processing_jobs WHERE tenant_id=$1", TENANT
        ) == 0
    finally:
        await connection.close()
    await engine.dispose()


@pytest.mark.asyncio
async def test_explicit_auto_mode_queues_grounded_approved_draft_without_sending() -> None:
    connection = await owner()
    message, job, knowledge = uuid4(), uuid4(), uuid4()
    try:
        await connection.execute("SELECT set_config('app.tenant_id',$1,false)", str(TENANT))
        await connection.execute("UPDATE tenant_ai_settings SET mode='auto',auto_outbound_authorized=true WHERE tenant_id=$1", TENANT)
        await connection.execute("INSERT INTO ai_knowledge_items(id,tenant_id,title,category,content,source_reference,approval_status,approved) VALUES($1,$2,'Approved FAQ','faq','Approved support fact',$3,'approved',true)", knowledge, TENANT, f"test:auto:{knowledge}")
        await connection.execute("INSERT INTO conversation_messages(id,tenant_id,conversation_id,direction,message_type,body,provider_message_id,delivery_status,occurred_at) VALUES($1,$2,$3,'incoming','text','I need support',$4,'received',now())", message, TENANT, CONVERSATION, f"wamid.auto.{message}")
        await connection.execute("INSERT INTO ai_processing_jobs(id,tenant_id,conversation_id,incoming_message_id) VALUES($1,$2,$3,$4)", job, TENANT, CONVERSATION, message)
    finally:
        await connection.close()
    engine = create_async_engine(os.environ["DATABASE_URL"])
    worker = AIJobWorker(
        async_sessionmaker(engine, expire_on_commit=False), tenant_id=TENANT,
        worker_id="auto-ai", backend=ApprovedBackend(), settings=enabled_settings(),
    )
    assert await worker.process_once() is True
    connection = await owner()
    try:
        delivery = await connection.fetchrow(
            "SELECT status,automatic FROM whatsapp_outbound_deliveries WHERE tenant_id=$1",
            TENANT,
        )
        outgoing = await connection.fetchval(
            "SELECT count(*) FROM conversation_messages WHERE tenant_id=$1 AND direction='outgoing' AND delivery_status='queued'",
            TENANT,
        )
    finally:
        await connection.close()
    assert tuple(delivery) == ("queued", True)
    assert outgoing == 1
    await engine.dispose()
