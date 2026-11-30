import asyncio
import os
from uuid import UUID, uuid4

import asyncpg
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.ai.jobs import AIJobWorker, claim_next_job, set_worker_tenant
from app.ai.groq import GroqProviderError
from app.ai.schemas import DecisionStatus, DraftReply, ProviderUsage, QualityDecision


TENANT = UUID("d1000000-0000-0000-0000-000000000001")
OTHER_TENANT = UUID("d2000000-0000-0000-0000-000000000002")
AGENT = UUID("d3000000-0000-0000-0000-000000000003")
ACCOUNT = UUID("d4000000-0000-0000-0000-000000000004")


@pytest.fixture(scope="module", autouse=True)
async def ai_job_tenant() -> None:
    connection = await asyncpg.connect(
        os.environ["MIGRATION_DATABASE_URL"].replace("+asyncpg", "")
    )
    try:
        for tenant in (TENANT, OTHER_TENANT):
            await connection.execute("SELECT set_config('app.tenant_id', $1, false)", str(tenant))
            await connection.execute("DELETE FROM whatsapp_outbound_deliveries WHERE tenant_id=$1", tenant)
            await connection.execute("DELETE FROM ai_agent_decisions WHERE tenant_id=$1", tenant)
            await connection.execute("DELETE FROM ai_reply_drafts WHERE tenant_id=$1", tenant)
            await connection.execute("DELETE FROM ai_processing_jobs WHERE tenant_id=$1", tenant)
            await connection.execute("DELETE FROM ai_knowledge_items WHERE tenant_id=$1", tenant)
            await connection.execute("DELETE FROM conversation_messages WHERE tenant_id=$1", tenant)
            await connection.execute("DELETE FROM customer_conversations WHERE tenant_id=$1", tenant)
            await connection.execute("DELETE FROM messaging_channel_accounts WHERE tenant_id=$1", tenant)
            await connection.execute("DELETE FROM tenant_ai_settings WHERE tenant_id=$1", tenant)
        await connection.execute("DELETE FROM tenant_memberships WHERE user_id=$1", AGENT)
        await connection.execute("DELETE FROM users WHERE id=$1", AGENT)
        await connection.execute("DELETE FROM tenants WHERE id=ANY($1::uuid[])", [TENANT, OTHER_TENANT])
        await connection.execute(
            "INSERT INTO tenants (id,slug,name,status) VALUES ($1,'ai-job-a','AI Job A','active'),($2,'ai-job-b','AI Job B','active')",
            TENANT, OTHER_TENANT,
        )
        await connection.execute(
            "INSERT INTO users (id,external_subject,status) VALUES ($1,'ai-job-agent','active')",
            AGENT,
        )
        await connection.execute(
            "INSERT INTO tenant_memberships (id,tenant_id,user_id,role,status) VALUES ($1,$2,$3,'member','active')",
            uuid4(), TENANT, AGENT,
        )
        await connection.execute(
            "INSERT INTO messaging_channel_accounts (id,tenant_id,channel,external_account_id) VALUES ($1,$2,'whatsapp','ai-job-phone')",
            ACCOUNT, TENANT,
        )
        yield
    finally:
        for tenant in (TENANT, OTHER_TENANT):
            await connection.execute("SELECT set_config('app.tenant_id', $1, false)", str(tenant))
            await connection.execute("DELETE FROM whatsapp_outbound_deliveries WHERE tenant_id=$1", tenant)
            await connection.execute("DELETE FROM ai_agent_decisions WHERE tenant_id=$1", tenant)
            await connection.execute("DELETE FROM ai_reply_drafts WHERE tenant_id=$1", tenant)
            await connection.execute("DELETE FROM ai_processing_jobs WHERE tenant_id=$1", tenant)
            await connection.execute("DELETE FROM ai_knowledge_items WHERE tenant_id=$1", tenant)
            await connection.execute("DELETE FROM conversation_messages WHERE tenant_id=$1", tenant)
            await connection.execute("DELETE FROM customer_conversations WHERE tenant_id=$1", tenant)
            await connection.execute("DELETE FROM messaging_channel_accounts WHERE tenant_id=$1", tenant)
            await connection.execute("DELETE FROM tenant_ai_settings WHERE tenant_id=$1", tenant)
        await connection.execute("DELETE FROM tenant_memberships WHERE user_id=$1", AGENT)
        await connection.execute("DELETE FROM users WHERE id=$1", AGENT)
        await connection.execute("DELETE FROM tenants WHERE id=ANY($1::uuid[])", [TENANT, OTHER_TENANT])
        await connection.close()


@pytest.fixture
async def factory():
    engine = create_async_engine(os.environ["DATABASE_URL"], pool_size=5, max_overflow=0)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


@pytest.fixture(autouse=True)
async def clean_jobs_between_tests(ai_job_tenant) -> None:
    connection = await asyncpg.connect(
        os.environ["MIGRATION_DATABASE_URL"].replace("+asyncpg", "")
    )
    async def clean() -> None:
        await connection.execute("SELECT set_config('app.tenant_id', $1, false)", str(TENANT))
        await connection.execute("DELETE FROM ai_agent_decisions WHERE tenant_id=$1", TENANT)
        await connection.execute("DELETE FROM ai_reply_drafts WHERE tenant_id=$1", TENANT)
        await connection.execute("DELETE FROM ai_processing_jobs WHERE tenant_id=$1", TENANT)
        await connection.execute("DELETE FROM ai_knowledge_items WHERE tenant_id=$1", TENANT)
        await connection.execute("DELETE FROM conversation_messages WHERE tenant_id=$1", TENANT)
        await connection.execute("DELETE FROM customer_conversations WHERE tenant_id=$1", TENANT)
    try:
        await clean()
        yield
        await clean()
    finally:
        await connection.close()


async def seed_job(*, text_body: str = "Hello", human_owned: bool = False, maximum_attempts: int = 3):
    connection = await asyncpg.connect(
        os.environ["MIGRATION_DATABASE_URL"].replace("+asyncpg", "")
    )
    conversation, message, job = uuid4(), uuid4(), uuid4()
    try:
        await connection.execute("SELECT set_config('app.tenant_id', $1, false)", str(TENANT))
        await connection.execute(
            """
            INSERT INTO customer_conversations
              (id,tenant_id,channel_account_id,channel,external_participant_id,status,
               assigned_agent_id,last_message_at)
            VALUES ($1,$2,$3,'whatsapp',$4,'open',$5,now())
            """,
            conversation, TENANT, ACCOUNT, str(int(conversation.hex[:12], 16))[:12],
            AGENT if human_owned else None,
        )
        await connection.execute(
            """
            INSERT INTO conversation_messages
              (id,tenant_id,conversation_id,direction,message_type,body,provider_message_id,
               delivery_status,occurred_at)
            VALUES ($1,$2,$3,'incoming','text',$4,$5,'received',now())
            """,
            message, TENANT, conversation, text_body, f"wamid.ai.{message}",
        )
        await connection.execute(
            "INSERT INTO ai_processing_jobs (id,tenant_id,conversation_id,incoming_message_id,maximum_attempts) VALUES ($1,$2,$3,$4,$5)",
            job, TENANT, conversation, message, maximum_attempts,
        )
        return conversation, message, job
    finally:
        await connection.close()


async def owner_value(query: str, *args):
    connection = await asyncpg.connect(
        os.environ["MIGRATION_DATABASE_URL"].replace("+asyncpg", "")
    )
    try:
        return await connection.fetchval(query, *args)
    finally:
        await connection.close()


async def seed_knowledge() -> None:
    connection = await asyncpg.connect(
        os.environ["MIGRATION_DATABASE_URL"].replace("+asyncpg", "")
    )
    try:
        await connection.execute(
            "INSERT INTO ai_knowledge_items (id,tenant_id,title,category,content,source_reference,approval_status,approved) "
            "VALUES ($1,$2,'Approved support','support','Use the approved support process.',$3,'approved',true)",
            uuid4(), TENANT, f"test:approved-support:{uuid4()}",
        )
    finally:
        await connection.close()


@pytest.mark.asyncio
async def test_worker_persists_exactly_one_draft_and_decision(factory) -> None:
    _, message, job = await seed_job(text_body="Hello")
    worker = AIJobWorker(factory, tenant_id=TENANT, worker_id="worker-success")
    assert await worker.process_once() is True
    assert await worker.process_once() is False
    assert await owner_value("SELECT status FROM ai_processing_jobs WHERE id=$1", job) == "completed"
    assert await owner_value("SELECT count(*) FROM ai_reply_drafts WHERE incoming_message_id=$1", message) == 1
    assert await owner_value("SELECT count(*) FROM ai_agent_decisions WHERE job_id=$1", job) == 1


@pytest.mark.asyncio
async def test_human_owned_conversation_pauses_ai_job(factory) -> None:
    _, message, job = await seed_job(text_body="Hello", human_owned=True)
    worker = AIJobWorker(factory, tenant_id=TENANT, worker_id="worker-human")
    assert await worker.process_once() is False
    assert await owner_value("SELECT count(*) FROM ai_reply_drafts WHERE incoming_message_id=$1", message) == 0
    assert await owner_value("SELECT status FROM ai_processing_jobs WHERE id=$1", job) == "pending"


@pytest.mark.asyncio
async def test_concurrent_claims_are_distinct(factory) -> None:
    await seed_job()
    await seed_job()

    async def claim(worker: str):
        async with factory() as session:
            async with session.begin():
                await set_worker_tenant(session, TENANT)
                value = await claim_next_job(session, tenant_id=TENANT, worker_id=worker)
                await asyncio.sleep(0.05)
                return value

    first, second = await asyncio.gather(claim("concurrent-a"), claim("concurrent-b"))
    immediate = [item for item in (first, second) if item is not None]
    assert len({item.id for item in immediate}) == len(immediate)
    if second is None:
        second = await claim("concurrent-b-retry")
    if first is None:
        first = await claim("concurrent-a-retry")
    assert first is not None and second is not None and first.id != second.id


@pytest.mark.asyncio
async def test_expired_lease_is_recovered(factory) -> None:
    _, _, job = await seed_job()
    connection = await asyncpg.connect(os.environ["MIGRATION_DATABASE_URL"].replace("+asyncpg", ""))
    try:
        await connection.execute(
            "UPDATE ai_processing_jobs SET status='processing',attempt_count=1,claimed_by='dead',lease_expires_at=now()-interval '1 minute' WHERE id=$1",
            job,
        )
    finally:
        await connection.close()
    async with factory() as session:
        async with session.begin():
            await set_worker_tenant(session, TENANT)
            claim = await claim_next_job(session, tenant_id=TENANT, worker_id="restarted")
    assert claim is not None and claim.id == job and claim.attempt_count == 2


class FailingBackend:
    async def draft(self, request, intake):
        raise TimeoutError("synthetic")

    async def review(self, request, intake, draft):
        raise AssertionError("review must not run")


class NonRetryableBackend:
    async def draft(self, request, intake):
        raise GroqProviderError("groq_model_not_allowed", retryable=False)

    async def review(self, request, intake, draft):
        raise AssertionError("review must not run")


class MeteredBackend:
    usage = ProviderUsage(
        provider="groq", model="configured/test-model", prompt_tokens=20,
        completion_tokens=8, total_tokens=28, latency_ms=12,
        estimated_cost_usd=0.000036,
    )

    async def draft(self, request, intake):
        return DraftReply(
            text="Approved grounded answer",
            grounded_knowledge_ids=(request.knowledge[0].id,), usage=self.usage,
        )

    async def review(self, request, intake, draft):
        return QualityDecision(
            status=DecisionStatus.DRAFT, reason="Grounded", confidence=0.9,
            usage=self.usage,
        )


@pytest.mark.asyncio
async def test_bounded_retry_becomes_permanent_failure(factory) -> None:
    await seed_knowledge()
    _, _, job = await seed_job(text_body="Unknown request", maximum_attempts=2)
    worker = AIJobWorker(
        factory, tenant_id=TENANT, worker_id="worker-failure", backend=FailingBackend()
    )
    assert await worker.process_once() is True
    connection = await asyncpg.connect(os.environ["MIGRATION_DATABASE_URL"].replace("+asyncpg", ""))
    try:
        await connection.execute("UPDATE ai_processing_jobs SET available_at=now() WHERE id=$1", job)
    finally:
        await connection.close()
    assert await worker.process_once() is True
    assert await owner_value("SELECT status FROM ai_processing_jobs WHERE id=$1", job) == "failed"
    assert await owner_value("SELECT attempt_count FROM ai_processing_jobs WHERE id=$1", job) == 2


@pytest.mark.asyncio
async def test_non_retryable_provider_failure_fails_immediately(factory) -> None:
    await seed_knowledge()
    _, _, job = await seed_job(text_body="Unknown request", maximum_attempts=3)
    worker = AIJobWorker(
        factory, tenant_id=TENANT, worker_id="worker-provider-failure",
        backend=NonRetryableBackend(),
    )
    assert await worker.process_once() is True
    assert await owner_value("SELECT status FROM ai_processing_jobs WHERE id=$1", job) == "failed"
    assert await owner_value("SELECT attempt_count FROM ai_processing_jobs WHERE id=$1", job) == 1
    assert await owner_value("SELECT last_error_code FROM ai_processing_jobs WHERE id=$1", job) == "groq_model_not_allowed"


@pytest.mark.asyncio
async def test_provider_usage_is_persisted_with_durable_draft(factory) -> None:
    await seed_knowledge()
    _, message, job = await seed_job(text_body="I need support")
    worker = AIJobWorker(
        factory, tenant_id=TENANT, worker_id="worker-metered", backend=MeteredBackend()
    )
    assert await worker.process_once() is True
    assert await owner_value("SELECT count(*) FROM ai_reply_drafts WHERE incoming_message_id=$1", message) == 1
    row = await owner_value(
        "SELECT row(provider,model,prompt_tokens,completion_tokens,total_tokens,latency_ms)::text "
        "FROM ai_agent_decisions WHERE job_id=$1", job,
    )
    assert row == '(groq,configured/test-model,40,16,56,24)'


@pytest.mark.asyncio
async def test_runtime_rls_hides_other_tenant_jobs(factory) -> None:
    await seed_job()
    async with factory() as session:
        async with session.begin():
            await set_worker_tenant(session, OTHER_TENANT)
            count = await session.scalar(text("SELECT count(*) FROM ai_processing_jobs"))
    assert count == 0


@pytest.mark.asyncio
async def test_runtime_rls_hides_other_tenant_knowledge(factory) -> None:
    connection = await asyncpg.connect(
        os.environ["MIGRATION_DATABASE_URL"].replace("+asyncpg", "")
    )
    try:
        await connection.execute(
            "INSERT INTO ai_knowledge_items (id,tenant_id,title,category,content,source_reference,approval_status,approved) "
            "VALUES ($1,$2,'Other tenant policy','policy','Private approved policy',$3,'approved',true)",
            uuid4(), OTHER_TENANT, f"test:other-policy:{uuid4()}",
        )
    finally:
        await connection.close()
    async with factory() as session:
        async with session.begin():
            await set_worker_tenant(session, TENANT)
            count = await session.scalar(text("SELECT count(*) FROM ai_knowledge_items"))
    assert count == 0


@pytest.mark.asyncio
async def test_duplicate_job_and_draft_are_prevented(factory) -> None:
    conversation, message, job = await seed_job()
    connection = await asyncpg.connect(os.environ["MIGRATION_DATABASE_URL"].replace("+asyncpg", ""))
    try:
        with pytest.raises(asyncpg.UniqueViolationError):
            await connection.execute(
                "INSERT INTO ai_processing_jobs (id,tenant_id,conversation_id,incoming_message_id) VALUES ($1,$2,$3,$4)",
                uuid4(), TENANT, conversation, message,
            )
    finally:
        await connection.close()
    worker = AIJobWorker(factory, tenant_id=TENANT, worker_id="worker-idempotent")
    assert await worker.process_once() is True
    assert await owner_value("SELECT count(*) FROM ai_reply_drafts WHERE job_id=$1", job) == 1
