"""Run one bounded, non-persisting Groq validation against approved tenant knowledge."""
import argparse
import asyncio
import json
from uuid import UUID, uuid4

from sqlalchemy import text

from app.ai.groq import GroqConversationBackend
from app.ai.orchestration import ConversationOrchestrator
from app.ai.schemas import KnowledgeItem, OrchestrationRequest
from app.core.config import get_settings
from app.db.session import SessionFactory


async def run(tenant_id: UUID, prompt: str) -> None:
    async with SessionFactory() as session:
        async with session.begin():
            await session.execute(
                text("SELECT set_config('app.tenant_id',:tenant,true)"),
                {"tenant": str(tenant_id)},
            )
            rows = (
                await session.execute(text("""
                    SELECT id,title,category,content FROM ai_knowledge_items
                    WHERE approved AND approval_status='approved' AND active
                    ORDER BY updated_at DESC,id LIMIT 6
                """))
            ).mappings().all()
    request = OrchestrationRequest(
        tenant_id=tenant_id, conversation_id=uuid4(), incoming_message_id=uuid4(),
        provider_message_id=f"live-validation-{uuid4()}", text=prompt,
        knowledge=tuple(KnowledgeItem(**row) for row in rows),
    )
    result = await ConversationOrchestrator(
        GroqConversationBackend(get_settings())
    ).run(request)
    print(json.dumps({
        "decision": result.decision.status.value,
        "reason": result.decision.reason,
        "draft": result.draft.text if result.draft else None,
        "grounded_knowledge_ids": [str(value) for value in result.draft.grounded_knowledge_ids] if result.draft else [],
        "agent_calls": result.agent_calls,
        "usage": [item.model_dump() for item in result.usage],
    }, ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tenant-id", type=UUID, required=True)
    parser.add_argument("--prompt", required=True)
    args = parser.parse_args()
    asyncio.run(run(args.tenant_id, args.prompt))


if __name__ == "__main__":
    main()
