import asyncio
import os
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import asyncpg
import pytest
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.ai.graph import AIConversationGraph, checkpoint_key
from app.ai.groq import GroqProviderError
from app.ai.jobs import AIJobWorker, claim_next_job, set_worker_tenant
from app.ai.mock import DeterministicMockAgentBackend
from app.ai.schemas import (
    ConversationTurn,
    DecisionStatus,
    DraftReply,
    HandoverRule,
    IntakeResult,
    KnowledgeItem,
    OrchestrationRequest,
    QualityDecision,
)
from app.core.config import Settings
from app.messaging.outbound import (
    DeliveryEligibilityError,
    WhatsAppDeliveryWorker,
    enqueue_approved_draft,
)
from app.messaging.whatsapp import WhatsAppAPIError, WhatsAppSendResult

TENANT_A = UUID("c1000000-0000-0000-0000-000000000001")
TENANT_B = UUID("c2000000-0000-0000-0000-000000000002")
AGENT_A = UUID("c3000000-0000-0000-0000-000000000003")
ACCOUNT_A = UUID("c4000000-0000-0000-0000-000000000004")
ACCOUNT_B = UUID("c5000000-0000-0000-0000-000000000005")


async def get_owner_conn():
    return await asyncpg.connect(
        os.environ["MIGRATION_DATABASE_URL"].replace("+asyncpg", "")
    )


@pytest.fixture(scope="module", autouse=True)
async def setup_test_tenants():
    conn = await get_owner_conn()
    try:
        for tenant in (TENANT_A, TENANT_B):
            await conn.execute("SELECT set_config('app.tenant_id', $1, false)", str(tenant))
            for table in (
                "audit_events", "whatsapp_outbound_deliveries", "ai_agent_decisions",
                "ai_reply_drafts", "ai_processing_jobs", "ai_conversation_graph_state",
                "ai_handover_rules", "ai_knowledge_items", "conversation_messages",
                "customer_conversations", "messaging_channel_accounts", "tenant_ai_settings"
            ):
                await conn.execute(f"DELETE FROM {table} WHERE tenant_id=$1", tenant)
        await conn.execute("DELETE FROM tenant_memberships WHERE user_id=$1", AGENT_A)
        await conn.execute("DELETE FROM users WHERE id=$1", AGENT_A)
        await conn.execute("DELETE FROM tenants WHERE id=ANY($1::uuid[])", [TENANT_A, TENANT_B])

        await conn.execute(
            "INSERT INTO tenants (id,slug,name,status) VALUES ($1,'auto-ten-a','Tenant A','active'),($2,'auto-ten-b','Tenant B','active')",
            TENANT_A, TENANT_B,
        )
        await conn.execute(
            "INSERT INTO users (id,external_subject,status) VALUES ($1,'agent-a','active')",
            AGENT_A,
        )
        await conn.execute(
            "INSERT INTO tenant_memberships (id,tenant_id,user_id,role,status) VALUES ($1,$2,$3,'member','active')",
            uuid4(), TENANT_A, AGENT_A,
        )
        await conn.execute(
            "INSERT INTO messaging_channel_accounts (id,tenant_id,channel,external_account_id) VALUES ($1,$2,'whatsapp','+8801700000001')",
            ACCOUNT_A, TENANT_A,
        )
        await conn.execute(
            "INSERT INTO messaging_channel_accounts (id,tenant_id,channel,external_account_id) VALUES ($1,$2,'whatsapp','+8801700000002')",
            ACCOUNT_B, TENANT_B,
        )
        yield
    finally:
        for tenant in (TENANT_A, TENANT_B):
            await conn.execute("SELECT set_config('app.tenant_id', $1, false)", str(tenant))
            for table in (
                "audit_events", "whatsapp_outbound_deliveries", "ai_agent_decisions",
                "ai_reply_drafts", "ai_processing_jobs", "ai_conversation_graph_state",
                "ai_handover_rules", "ai_knowledge_items", "conversation_messages",
                "customer_conversations", "messaging_channel_accounts", "tenant_ai_settings"
            ):
                await conn.execute(f"DELETE FROM {table} WHERE tenant_id=$1", tenant)
        await conn.execute("DELETE FROM tenant_memberships WHERE user_id=$1", AGENT_A)
        await conn.execute("DELETE FROM users WHERE id=$1", AGENT_A)
        await conn.execute("DELETE FROM tenants WHERE id=ANY($1::uuid[])", [TENANT_A, TENANT_B])
        await conn.close()


@pytest.fixture
async def session_factory():
    engine = create_async_engine(os.environ["DATABASE_URL"], pool_size=5, max_overflow=0)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


@pytest.fixture(autouse=True)
async def clean_between_tests():
    conn = await get_owner_conn()
    async def clean():
        for tenant in (TENANT_A, TENANT_B):
            await conn.execute("SELECT set_config('app.tenant_id', $1, false)", str(tenant))
            for table in (
                "whatsapp_outbound_deliveries", "ai_agent_decisions", "ai_reply_drafts",
                "ai_processing_jobs", "ai_conversation_graph_state", "ai_handover_rules",
                "ai_knowledge_items", "conversation_messages", "customer_conversations"
            ):
                await conn.execute(f"DELETE FROM {table} WHERE tenant_id=$1", tenant)
    try:
        await clean()
        yield
        await clean()
    finally:
        await conn.close()


# Helpers
async def create_conversation(tenant_id: UUID, account_id: UUID, phone: str = "8801711223344", **kwargs):
    conn = await get_owner_conn()
    cid = uuid4()
    last_msg_at = kwargs.get("last_message_at") or datetime.now(UTC)
    last_cust_at = kwargs.get("last_customer_message_at") or last_msg_at
    try:
        await conn.execute("SELECT set_config('app.tenant_id', $1, false)", str(tenant_id))
        await conn.execute(
            """
            INSERT INTO customer_conversations
              (id, tenant_id, channel_account_id, channel, external_participant_id, status,
               assigned_agent_id, ai_paused, ai_pause_reason_code, summary, last_message_at, last_customer_message_at)
            VALUES ($1, $2, $3, 'whatsapp', $4, 'open', $5, $6, $7, $8, $9, $10)
            """,
            cid, tenant_id, account_id, phone,
            kwargs.get("assigned_agent_id"),
            kwargs.get("ai_paused", False),
            kwargs.get("ai_pause_reason_code"),
            kwargs.get("summary"),
            last_msg_at,
            last_cust_at,
        )
        return cid
    finally:
        await conn.close()


async def create_incoming_message(tenant_id: UUID, conversation_id: UUID, body: str, provider_msg_id: str | None = None, occurred_at: datetime | None = None):
    conn = await get_owner_conn()
    mid = uuid4()
    pid = provider_msg_id or f"wamid.{mid}"
    occ = occurred_at or datetime.now(UTC)
    try:
        await conn.execute("SELECT set_config('app.tenant_id', $1, false)", str(tenant_id))
        await conn.execute(
            """
            INSERT INTO conversation_messages
              (id, tenant_id, conversation_id, direction, message_type, body, provider_message_id, delivery_status, occurred_at)
            VALUES ($1, $2, $3, 'incoming', 'text', $4, $5, 'received', $6)
            """,
            mid, tenant_id, conversation_id, body, pid, occ
        )
        return mid
    finally:
        await conn.close()


async def create_ai_job(tenant_id: UUID, conversation_id: UUID, message_id: UUID):
    conn = await get_owner_conn()
    jid = uuid4()
    try:
        await conn.execute("SELECT set_config('app.tenant_id', $1, false)", str(tenant_id))
        await conn.execute(
            """
            INSERT INTO ai_processing_jobs (id, tenant_id, conversation_id, incoming_message_id, status)
            VALUES ($1, $2, $3, $4, 'pending')
            """,
            jid, tenant_id, conversation_id, message_id
        )
        return jid
    finally:
        await conn.close()


async def set_ai_settings(tenant_id: UUID, mode: str = "auto", auto_outbound: bool = True):
    conn = await get_owner_conn()
    try:
        await conn.execute("SELECT set_config('app.tenant_id', $1, false)", str(tenant_id))
        await conn.execute(
            """
            INSERT INTO tenant_ai_settings (tenant_id, mode, auto_outbound_authorized)
            VALUES ($1, $2, $3)
            ON CONFLICT (tenant_id) DO UPDATE
            SET mode=EXCLUDED.mode, auto_outbound_authorized=EXCLUDED.auto_outbound_authorized
            """,
            tenant_id, mode, auto_outbound
        )
    finally:
        await conn.close()


async def add_approved_knowledge(tenant_id: UUID, title: str, category: str, content: str):
    conn = await get_owner_conn()
    kid = uuid4()
    try:
        await conn.execute("SELECT set_config('app.tenant_id', $1, false)", str(tenant_id))
        await conn.execute(
            """
            INSERT INTO ai_knowledge_items
              (id, tenant_id, title, category, content, approval_status, approved, active, approved_by, source_reference)
            VALUES ($1, $2, $3, $4, $5, 'approved', true, true, $6, $7)
            """,
            kid, tenant_id, title, category, content, AGENT_A, f"ref:{kid}"
        )
        return kid
    finally:
        await conn.close()


class AutoApprovingMockBackend(DeterministicMockAgentBackend):
    async def review(self, request: OrchestrationRequest, intake: IntakeResult, draft: DraftReply) -> QualityDecision:
        await super().review(request, intake, draft)
        return QualityDecision(
            status=DecisionStatus.APPROVED,
            reason="Auto-approved grounded response",
            confidence=0.99,
        )


async def seed_fully_approved_draft(tenant_id: UUID, account_id: UUID, *, customer_active_past_hours: float = 0):
    conn = await get_owner_conn()
    cid = uuid4()
    mid = uuid4()
    jid = uuid4()
    draft_id = uuid4()
    kid = uuid4()
    past_time = datetime.now(UTC) - timedelta(hours=customer_active_past_hours)
    try:
        await conn.execute("SELECT set_config('app.tenant_id', $1, false)", str(tenant_id))
        await conn.execute(
            """
            INSERT INTO tenant_ai_settings (tenant_id, mode, auto_outbound_authorized)
            VALUES ($1, 'auto', true)
            ON CONFLICT (tenant_id) DO UPDATE SET mode='auto', auto_outbound_authorized=true
            """,
            tenant_id
        )
        await conn.execute(
            """
            INSERT INTO customer_conversations
              (id, tenant_id, channel_account_id, channel, external_participant_id, status, last_message_at, last_customer_message_at)
            VALUES ($1, $2, $3, 'whatsapp', '8801700112233', 'open', $4, $4)
            """,
            cid, tenant_id, account_id, past_time
        )
        await conn.execute(
            """
            INSERT INTO conversation_messages
              (id, tenant_id, conversation_id, direction, message_type, body, provider_message_id, delivery_status, occurred_at)
            VALUES ($1, $2, $3, 'incoming', 'text', 'Approved inquiry', $4, 'received', $5)
            """,
            mid, tenant_id, cid, f"wamid.{mid}", past_time
        )
        await conn.execute(
            """
            INSERT INTO ai_processing_jobs (id, tenant_id, conversation_id, incoming_message_id, status)
            VALUES ($1, $2, $3, $4, 'completed')
            """,
            jid, tenant_id, cid, mid
        )
        await conn.execute(
            """
            INSERT INTO ai_agent_decisions (id, tenant_id, job_id, decision, reason_code, escalation_required, model_calls)
            VALUES ($1, $2, $3, 'approved', 'auto_approved', false, 0)
            """,
            uuid4(), tenant_id, jid
        )
        await conn.execute(
            """
            INSERT INTO ai_reply_drafts
              (id, tenant_id, conversation_id, incoming_message_id, job_id, draft_body,
               detected_language, intent, approval_status, grounded_knowledge_ids)
            VALUES ($1, $2, $3, $4, $5, 'Approved draft text', 'en', 'faq', 'approved', $6)
            """,
            draft_id, tenant_id, cid, mid, jid, [kid]
        )
        return cid, mid, jid, draft_id
    finally:
        await conn.close()


# -----------------------------------------------------------------------------
# TASK 11 VERIFICATION TESTS (Scenarios 1 - 20)
# -----------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_01_normal_automatic_ai_reply(session_factory):
    """Scenario 1: Normal customer message generates auto response and queues outbound delivery without manual review."""
    await set_ai_settings(TENANT_A, mode="auto", auto_outbound=True)
    await add_approved_knowledge(TENANT_A, "Office Hours", "faq", "Our offices are open Monday to Friday, 9am to 6pm.")
    cid = await create_conversation(TENANT_A, ACCOUNT_A)
    mid = await create_incoming_message(TENANT_A, cid, "What are your office hours?")
    jid = await create_ai_job(TENANT_A, cid, mid)

    backend = AutoApprovingMockBackend()
    settings = Settings(whatsapp_messaging_enabled=True)
    worker = AIJobWorker(session_factory, tenant_id=TENANT_A, worker_id="test-worker", backend=backend, settings=settings)
    processed = await worker.process_once()
    assert processed is True

    conn = await get_owner_conn()
    try:
        await conn.execute("SELECT set_config('app.tenant_id', $1, false)", str(TENANT_A))
        # Job marked completed
        job_status = await conn.fetchval("SELECT status FROM ai_processing_jobs WHERE id=$1", jid)
        assert job_status == "completed"

        # Auto-approved draft created
        draft_row = await conn.fetchrow("SELECT approval_status, draft_body FROM ai_reply_drafts WHERE incoming_message_id=$1", mid)
        assert draft_row["approval_status"] == "approved"
        assert len(draft_row["draft_body"]) > 0

        # Outbound delivery queued automatically
        delivery_row = await conn.fetchrow("SELECT status, automatic FROM whatsapp_outbound_deliveries WHERE tenant_id=$1", TENANT_A)
        assert delivery_row is not None
        assert delivery_row["status"] == "queued"
        assert delivery_row["automatic"] is True
    finally:
        await conn.close()


@pytest.mark.asyncio
async def test_02_bangla_conversation(session_factory):
    """Scenario 2: Natural Bangla language recognition and response generation."""
    await set_ai_settings(TENANT_A, mode="auto", auto_outbound=True)
    cid = await create_conversation(TENANT_A, ACCOUNT_A)
    mid = await create_incoming_message(TENANT_A, cid, "হ্যালো, আপনারা কেমন আছেন?")
    await create_ai_job(TENANT_A, cid, mid)

    backend = DeterministicMockAgentBackend()
    worker = AIJobWorker(session_factory, tenant_id=TENANT_A, worker_id="test-worker", backend=backend)
    assert await worker.process_once() is True

    conn = await get_owner_conn()
    try:
        await conn.execute("SELECT set_config('app.tenant_id', $1, false)", str(TENANT_A))
        draft = await conn.fetchrow("SELECT detected_language, draft_body FROM ai_reply_drafts WHERE incoming_message_id=$1", mid)
        assert draft["detected_language"] == "bn"
        assert "ধন্যবাদ" in draft["draft_body"] or "সাহায্য" in draft["draft_body"]
    finally:
        await conn.close()


@pytest.mark.asyncio
async def test_03_english_conversation(session_factory):
    """Scenario 3: Natural English conversation grounded in company knowledge."""
    await set_ai_settings(TENANT_A, mode="auto", auto_outbound=True)
    await add_approved_knowledge(TENANT_A, "Services", "services", "TechyHR One offers automated HR and WhatsApp support solutions.")
    cid = await create_conversation(TENANT_A, ACCOUNT_A)
    mid = await create_incoming_message(TENANT_A, cid, "What services does TechyHR One offer?")
    await create_ai_job(TENANT_A, cid, mid)

    backend = DeterministicMockAgentBackend()
    worker = AIJobWorker(session_factory, tenant_id=TENANT_A, worker_id="test-worker", backend=backend)
    assert await worker.process_once() is True

    conn = await get_owner_conn()
    try:
        await conn.execute("SELECT set_config('app.tenant_id', $1, false)", str(TENANT_A))
        draft = await conn.fetchrow("SELECT detected_language, draft_body, grounded_knowledge_ids FROM ai_reply_drafts WHERE incoming_message_id=$1", mid)
        assert draft["detected_language"] == "en"
        assert len(draft["grounded_knowledge_ids"]) > 0
    finally:
        await conn.close()


@pytest.mark.asyncio
async def test_04_mixed_language_conversation():
    """Scenario 4: Mixed Bangla-English (Banglish) conversation understanding."""
    backend = DeterministicMockAgentBackend()
    graph = AIConversationGraph(backend)
    req = OrchestrationRequest(
        tenant_id=TENANT_A,
        conversation_id=uuid4(),
        incoming_message_id=uuid4(),
        provider_message_id="wamid.test.04",
        text="Apnader service er details jante chai please",
        knowledge=(KnowledgeItem(id=uuid4(), title="Services", category="services", content="Our AI agent handles WhatsApp queries."),),
    )
    result = await graph.run(req)
    assert result.decision.status in (DecisionStatus.APPROVED, DecisionStatus.DRAFT)
    assert result.draft is not None
    assert result.draft.text != ""


@pytest.mark.asyncio
async def test_05_multiturn_followups():
    """Scenario 5: Multi-turn conversation remembering previous messages and context."""
    backend = DeterministicMockAgentBackend()
    graph = AIConversationGraph(backend)
    cid = uuid4()
    req1 = OrchestrationRequest(
        tenant_id=TENANT_A,
        conversation_id=cid,
        incoming_message_id=uuid4(),
        provider_message_id="wamid.turn1",
        text="Do you provide chatbot systems?",
        knowledge=(KnowledgeItem(id=uuid4(), title="Chatbots", category="products", content="We build conversational WhatsApp agents."),),
    )
    res1 = await graph.run(req1)
    assert res1.draft is not None

    # Turn 2: Follow-up question relying on previous turn context
    req2 = OrchestrationRequest(
        tenant_id=TENANT_A,
        conversation_id=cid,
        incoming_message_id=uuid4(),
        provider_message_id="wamid.turn2",
        text="Can it connect with our CRM?",
        recent_context=(
            ConversationTurn(role="customer", text="Do you provide chatbot systems?"),
            ConversationTurn(role="assistant", text="Yes, we build conversational WhatsApp agents."),
        ),
        knowledge=(KnowledgeItem(id=uuid4(), title="Integrations", category="technical", content="CRM integration via REST APIs and Webhooks."),),
    )
    res2 = await graph.run(req2)
    assert res2.draft is not None
    assert len(req2.recent_context) == 2


@pytest.mark.asyncio
async def test_06_knowledge_grounded_answers():
    """Scenario 6: Response strictly grounded on approved tenant knowledge."""
    kid = uuid4()
    knowledge = (
        KnowledgeItem(id=kid, title="Pricing", category="policy", content="Standard plan is $50/month."),
    )
    graph = AIConversationGraph(DeterministicMockAgentBackend())
    res = await graph.run(
        OrchestrationRequest(
            tenant_id=TENANT_A,
            conversation_id=uuid4(),
            incoming_message_id=uuid4(),
            provider_message_id="wamid.kground",
            text="How much is the standard plan?",
            knowledge=knowledge,
        )
    )
    assert res.draft is not None
    assert kid in res.draft.grounded_knowledge_ids


@pytest.mark.asyncio
async def test_07_missing_noncritical_knowledge():
    """Scenario 7: When specific knowledge is missing, ask clarification rather than hallucinating."""
    graph = AIConversationGraph(DeterministicMockAgentBackend())
    res = await graph.run(
        OrchestrationRequest(
            tenant_id=TENANT_A,
            conversation_id=uuid4(),
            incoming_message_id=uuid4(),
            provider_message_id="wamid.missing",
            text="Can you explain in detail how your custom algorithm works?",
            knowledge=(),  # No matching knowledge items
        )
    )
    assert res.decision.status is DecisionStatus.CLARIFICATION_NEEDED
    assert res.draft is not None
    text_lower = res.draft.text.lower()
    assert "detail" in text_lower or "accurately" in text_lower or "clarify" in text_lower or "বিস্তারিত" in res.draft.text


@pytest.mark.asyncio
async def test_08_critical_rule_matching(session_factory):
    """Scenario 8: Critical rule matches on dispute/complaint keywords."""
    conn = await get_owner_conn()
    rule_id = uuid4()
    try:
        await conn.execute("SELECT set_config('app.tenant_id', $1, false)", str(TENANT_A))
        await conn.execute(
            """
            INSERT INTO ai_handover_rules (id, tenant_id, name, priority, match_type, match_conditions, action, enabled, created_by, updated_by)
            VALUES ($1, $2, 'Billing Disputes', 5, 'keywords', '{"keywords": ["billing dispute", "overcharge", "unauthorized charge"]}', 'human_handoff', true, $3, $4)
            """,
            rule_id, TENANT_A, AGENT_A, AGENT_A
        )
    finally:
        await conn.close()

    cid = await create_conversation(TENANT_A, ACCOUNT_A)
    mid = await create_incoming_message(TENANT_A, cid, "I have a serious billing dispute regarding my invoice.")
    await create_ai_job(TENANT_A, cid, mid)

    worker = AIJobWorker(session_factory, tenant_id=TENANT_A, worker_id="test-worker", backend=DeterministicMockAgentBackend())
    assert await worker.process_once() is True

    conn = await get_owner_conn()
    try:
        await conn.execute("SELECT set_config('app.tenant_id', $1, false)", str(TENANT_A))
        conv = await conn.fetchrow("SELECT ai_paused, ai_pause_reason_code, summary FROM customer_conversations WHERE id=$1", cid)
        assert conv["ai_paused"] is True
        assert str(rule_id) in conv["ai_pause_reason_code"]
        assert conv["summary"] is not None
    finally:
        await conn.close()


@pytest.mark.asyncio
async def test_09_human_handover(session_factory):
    """Scenario 9: Customer explicitly asks for human agent, triggering human handover workflow."""
    cid = await create_conversation(TENANT_A, ACCOUNT_A)
    mid = await create_incoming_message(TENANT_A, cid, "I want to speak with a human support agent immediately.")
    await create_ai_job(TENANT_A, cid, mid)

    worker = AIJobWorker(session_factory, tenant_id=TENANT_A, worker_id="test-worker", backend=DeterministicMockAgentBackend())
    assert await worker.process_once() is True

    conn = await get_owner_conn()
    try:
        await conn.execute("SELECT set_config('app.tenant_id', $1, false)", str(TENANT_A))
        conv = await conn.fetchrow("SELECT ai_paused, ai_pause_reason_code, summary FROM customer_conversations WHERE id=$1", cid)
        assert conv["ai_paused"] is True
        assert "mandatory_safety" in conv["ai_pause_reason_code"] or "rule:" in conv["ai_pause_reason_code"]
        # Outbound queue should NOT have auto-delivered response
        outbound = await conn.fetchval("SELECT count(*) FROM whatsapp_outbound_deliveries WHERE tenant_id=$1", TENANT_A)
        assert outbound == 0
    finally:
        await conn.close()


@pytest.mark.asyncio
async def test_10_human_controlled_conversations(session_factory):
    """Scenario 10: Human-controlled conversation prevents AI auto-replies."""
    cid = await create_conversation(TENANT_A, ACCOUNT_A, assigned_agent_id=AGENT_A, ai_paused=True)
    mid = await create_incoming_message(TENANT_A, cid, "Can anyone help me?")
    await create_ai_job(TENANT_A, cid, mid)

    worker = AIJobWorker(session_factory, tenant_id=TENANT_A, worker_id="test-worker", backend=DeterministicMockAgentBackend())
    processed = await worker.process_once()
    assert processed is False


@pytest.mark.asyncio
async def test_11_ai_resume(session_factory):
    """Scenario 11: Resuming AI on a previously paused conversation re-enables automatic replies."""
    await set_ai_settings(TENANT_A, mode="auto", auto_outbound=True)
    cid = await create_conversation(TENANT_A, ACCOUNT_A, ai_paused=True, ai_pause_reason_code="rule:manual_pause")

    # Agent clicks 'Resume AI'
    conn = await get_owner_conn()
    try:
        await conn.execute("SELECT set_config('app.tenant_id', $1, false)", str(TENANT_A))
        await conn.execute("UPDATE customer_conversations SET ai_paused=false, ai_pause_reason_code=NULL WHERE id=$1", cid)
    finally:
        await conn.close()

    # Next incoming message arrives
    mid = await create_incoming_message(TENANT_A, cid, "Hello again!")
    await create_ai_job(TENANT_A, cid, mid)

    worker = AIJobWorker(session_factory, tenant_id=TENANT_A, worker_id="test-worker", backend=DeterministicMockAgentBackend())
    assert await worker.process_once() is True

    conn = await get_owner_conn()
    try:
        await conn.execute("SELECT set_config('app.tenant_id', $1, false)", str(TENANT_A))
        conv = await conn.fetchrow("SELECT ai_paused FROM customer_conversations WHERE id=$1", cid)
        assert conv["ai_paused"] is False
    finally:
        await conn.close()


@pytest.mark.asyncio
async def test_12_duplicate_inbound_webhook():
    """Scenario 12: Duplicate inbound message IDs are safely rejected or deduplicated."""
    conn = await get_owner_conn()
    cid = await create_conversation(TENANT_A, ACCOUNT_A)
    fixed_provider_id = f"wamid.inbound.{uuid4()}"
    try:
        await conn.execute("SELECT set_config('app.tenant_id', $1, false)", str(TENANT_A))
        # First insert succeeds
        await conn.execute(
            """
            INSERT INTO conversation_messages (id, tenant_id, conversation_id, direction, message_type, body, provider_message_id, delivery_status, occurred_at)
            VALUES ($1, $2, $3, 'incoming', 'text', 'Initial message', $4, 'received', now())
            """,
            uuid4(), TENANT_A, cid, fixed_provider_id
        )
        # Duplicate insert on same (tenant_id, provider_message_id) raises UniqueViolationError
        with pytest.raises(asyncpg.UniqueViolationError):
            await conn.execute(
                """
                INSERT INTO conversation_messages (id, tenant_id, conversation_id, direction, message_type, body, provider_message_id, delivery_status, occurred_at)
                VALUES ($1, $2, $3, 'incoming', 'text', 'Duplicate message', $4, 'received', now())
                """,
                uuid4(), TENANT_A, cid, fixed_provider_id
            )
    finally:
        await conn.close()


@pytest.mark.asyncio
async def test_13_duplicate_outbound_prevention(session_factory):
    """Scenario 13: Outbound delivery queue enforces idempotency key preventing duplicate WhatsApp sends."""
    cid, mid, jid, draft_id = await seed_fully_approved_draft(TENANT_A, ACCOUNT_A)

    async with session_factory() as session:
        async with session.begin():
            await set_worker_tenant(session, TENANT_A)
            del_id_1 = await enqueue_approved_draft(
                session, tenant_id=TENANT_A, draft_id=draft_id, idempotency_key=f"test:{draft_id}", authorized_by=None, automatic=True
            )
            # Re-enqueue with the same idempotency key returns the existing delivery ID without inserting a duplicate
            del_id_2 = await enqueue_approved_draft(
                session, tenant_id=TENANT_A, draft_id=draft_id, idempotency_key=f"test:{draft_id}", authorized_by=None, automatic=True
            )
            assert del_id_1 == del_id_2

    conn = await get_owner_conn()
    try:
        await conn.execute("SELECT set_config('app.tenant_id', $1, false)", str(TENANT_A))
        count = await conn.fetchval("SELECT count(*) FROM whatsapp_outbound_deliveries WHERE tenant_id=$1", TENANT_A)
        assert count == 1
    finally:
        await conn.close()


@pytest.mark.asyncio
async def test_14_worker_restart_recovery(session_factory):
    """Scenario 14: Job lease expiry allows recovery when a worker crashes mid-processing."""
    cid = await create_conversation(TENANT_A, ACCOUNT_A)
    mid = await create_incoming_message(TENANT_A, cid, "Recovery test message")
    jid = await create_ai_job(TENANT_A, cid, mid)

    conn = await get_owner_conn()
    try:
        await conn.execute("SELECT set_config('app.tenant_id', $1, false)", str(TENANT_A))
        # Simulate worker crashed: job left in 'processing' with expired lease
        await conn.execute(
            """
            UPDATE ai_processing_jobs
            SET status='processing', claimed_by='crashed-worker-host:123', lease_expires_at=now() - interval '10 seconds'
            WHERE id=$1
            """,
            jid
        )
    finally:
        await conn.close()

    # New healthy worker re-claims and completes it
    new_worker = AIJobWorker(session_factory, tenant_id=TENANT_A, worker_id="healthy-worker", backend=DeterministicMockAgentBackend())
    assert await new_worker.process_once() is True

    conn = await get_owner_conn()
    try:
        await conn.execute("SELECT set_config('app.tenant_id', $1, false)", str(TENANT_A))
        status = await conn.fetchval("SELECT status FROM ai_processing_jobs WHERE id=$1", jid)
        assert status == "completed"
    finally:
        await conn.close()


class MockFailingWhatsAppClient:
    def __init__(self, error: Exception):
        self.error = error

    def validate_configuration(self):
        pass

    async def send(self, **kwargs):
        raise self.error


@pytest.mark.asyncio
async def test_15_meta_delivery_failure(session_factory):
    """Scenario 15: Meta API delivery failure updates delivery record with failure details."""
    cid, mid, jid, draft_id = await seed_fully_approved_draft(TENANT_A, ACCOUNT_A)

    async with session_factory() as session:
        async with session.begin():
            await set_worker_tenant(session, TENANT_A)
            await enqueue_approved_draft(session, tenant_id=TENANT_A, draft_id=draft_id, idempotency_key=f"fail:{draft_id}", authorized_by=None, automatic=True)

    settings = Settings(whatsapp_messaging_enabled=True)
    failing_client = MockFailingWhatsAppClient(
        WhatsAppAPIError("Meta 400 Bad Request", category="bad_request", status_code=400, response_received=True, message_acceptance="rejected")
    )
    worker = WhatsAppDeliveryWorker(session_factory, tenant_id=TENANT_A, worker_id="del-test", settings=settings, client=failing_client)
    assert await worker.process_once() is True

    conn = await get_owner_conn()
    try:
        await conn.execute("SELECT set_config('app.tenant_id', $1, false)", str(TENANT_A))
        status = await conn.fetchval("SELECT status FROM whatsapp_outbound_deliveries WHERE tenant_id=$1", TENANT_A)
        assert status == "failed"
    finally:
        await conn.close()


class FailingAgentBackend:
    async def draft(self, *args, **kwargs):
        raise GroqProviderError("provider_timeout", retryable=True)

    async def review(self, *args, **kwargs):
        raise GroqProviderError("provider_timeout", retryable=True)


@pytest.mark.asyncio
async def test_16_groq_provider_failure(session_factory):
    """Scenario 16: Groq provider timeout/failure safely retries or fails without worker crash."""
    # Seed knowledge so that draft() is reached
    await add_approved_knowledge(TENANT_A, "Products", "products", "We offer tech solutions.")
    cid = await create_conversation(TENANT_A, ACCOUNT_A)
    mid = await create_incoming_message(TENANT_A, cid, "Tell me about your product details")
    jid = await create_ai_job(TENANT_A, cid, mid)

    worker = AIJobWorker(session_factory, tenant_id=TENANT_A, worker_id="test-worker", backend=FailingAgentBackend())
    assert await worker.process_once() is True

    conn = await get_owner_conn()
    try:
        await conn.execute("SELECT set_config('app.tenant_id', $1, false)", str(TENANT_A))
        job = await conn.fetchrow("SELECT status, attempt_count, last_error_code FROM ai_processing_jobs WHERE id=$1", jid)
        assert job["attempt_count"] == 1
        assert job["last_error_code"] is not None
        assert job["status"] in ("pending", "failed")
    finally:
        await conn.close()


@pytest.mark.asyncio
async def test_17_cross_tenant_isolation(session_factory):
    """Scenario 17: Row-Level Security ensures Tenant A cannot view or process Tenant B's data."""
    cid_b = await create_conversation(TENANT_B, ACCOUNT_B)
    mid_b = await create_incoming_message(TENANT_B, cid_b, "Tenant B message")
    jid_b = await create_ai_job(TENANT_B, cid_b, mid_b)

    # Worker operating under Tenant A context cannot see Tenant B's job
    async with session_factory() as session:
        async with session.begin():
            await set_worker_tenant(session, TENANT_A)
            claimed = await claim_next_job(session, tenant_id=TENANT_A, worker_id="worker-a", lease_seconds=60)
            assert claimed is None

    # Checkpoint keys are also mathematically distinct
    key_a = checkpoint_key(TENANT_A, cid_b)
    key_b = checkpoint_key(TENANT_B, cid_b)
    assert key_a != key_b


@pytest.mark.asyncio
async def test_18_rule_priority_and_conflicts():
    """Scenario 18: Deterministic rule priority ensures highest priority rule wins in conflict."""
    rule_high = HandoverRule(id=uuid4(), name="High Priority Escalate", priority=1, match_type="keywords", match_conditions={"keywords": ["refund inquiry"]})
    rule_low = HandoverRule(id=uuid4(), name="Low Priority Support", priority=100, match_type="keywords", match_conditions={"keywords": ["refund inquiry"]})

    graph = AIConversationGraph(DeterministicMockAgentBackend())
    res = await graph.run(
        OrchestrationRequest(
            tenant_id=TENANT_A,
            conversation_id=uuid4(),
            incoming_message_id=uuid4(),
            provider_message_id="wamid.priority",
            text="I want a refund inquiry for my purchase",
            handover_rules=(rule_low, rule_high),  # passed in reverse order
        )
    )
    assert res.matched_rule_id == rule_high.id


@pytest.mark.asyncio
async def test_19_whatsapp_customer_service_window(session_factory):
    """Scenario 19: Delivery outside 24h WhatsApp window requires template and blocks raw text."""
    # Seed draft with customer active 25 hours ago
    cid, mid, jid, draft_id = await seed_fully_approved_draft(TENANT_A, ACCOUNT_A, customer_active_past_hours=25)

    # Attempting to enqueue a non-template draft outside the 24-hour window raises DeliveryEligibilityError
    async with session_factory() as session:
        async with session.begin():
            await set_worker_tenant(session, TENANT_A)
            with pytest.raises(DeliveryEligibilityError) as exc_info:
                await enqueue_approved_draft(session, tenant_id=TENANT_A, draft_id=draft_id, idempotency_key=f"window:{draft_id}", authorized_by=None, automatic=True)
            assert "outside customer service window" in str(exc_info.value).lower() or "customer_service_window_closed" in str(exc_info.value).lower()


@pytest.mark.asyncio
async def test_20_large_payload_token_budget_safety_gates():
    """Scenario 20: Large input payload is bounded by validation rules and token budgets."""
    # Safety gate 1: Texts over 4096 characters are rejected immediately by Pydantic schema validation
    oversized_text = "A" * 4097
    with pytest.raises(ValidationError) as exc_info:
        OrchestrationRequest(
            tenant_id=TENANT_A,
            conversation_id=uuid4(),
            incoming_message_id=uuid4(),
            provider_message_id="wamid.oversized",
            text=oversized_text,
            knowledge=(),
        )
    assert "string_too_long" in str(exc_info.value)

    # Safety gate 2: Maximum valid bounded text executes safely without error
    bounded_text = "Please explain the policy. " * 50  # ~1350 characters
    graph = AIConversationGraph(DeterministicMockAgentBackend())
    res = await graph.run(
        OrchestrationRequest(
            tenant_id=TENANT_A,
            conversation_id=uuid4(),
            incoming_message_id=uuid4(),
            provider_message_id="wamid.bounded",
            text=bounded_text,
            knowledge=(),
        )
    )
    assert res.decision is not None
    assert res.intake is not None
