"""Idempotently stage reviewed Techy Fellow knowledge for administrator approval."""
import argparse
import asyncio
import json
from uuid import UUID, uuid4

from sqlalchemy import text

from app.db.session import SessionFactory


ITEMS = (
    ("AI and intelligent automation", "product_service",
     "Techy Fellow Limited documents TechyHR One as using governed AI assistance and workflow automation with human approval for sensitive actions.",
     "docs:README.md#ai-and-automation"),
    ("AI agents and chatbot development", "product_service",
     "The TechyHR One architecture includes a bounded multi-agent conversation system, tenant-scoped tools, human escalation, and draft review controls.",
     "docs:docs/architecture/03-ai-agent-architecture.md"),
    ("RAG and knowledge systems", "product_service",
     "The documented platform design uses tenant-scoped approved knowledge for retrieval-augmented generation and treats retrieved documents as untrusted content.",
     "docs:docs/architecture/03-ai-agent-architecture.md#rag-and-knowledge-lifecycle"),
    ("Custom web and mobile application engineering", "product_service",
     "TechyHR One documentation specifies a React and TypeScript enterprise web experience and a Flutter employee mobile experience.",
     "docs:README.md#technology-stack"),
    ("SaaS and enterprise software", "company_profile",
     "TechyHR One is a Techy Fellow Limited product designed for shared SaaS and dedicated enterprise deployment profiles.",
     "docs:README.md#hybrid-saas-and-dedicated-deployment"),
    ("IoT and robotics enquiries", "general_company_information",
     "IoT or robotics enquiries require a consultation with a human representative; the available TechyHR One documentation does not define pricing, scope, or delivery commitments for these services.",
     "phase4:review-required:iot-robotics"),
    ("Cloud, APIs and system integration", "product_service",
     "The documented TechyHR One platform uses containerized services, authorized APIs, enterprise webhooks, and controlled third-party integrations, with an AWS reference environment and portable deployment design.",
     "docs:README.md#technology-stack-and-operations"),
    ("Digital business solutions", "general_company_information",
     "Techy Fellow Limited documentation presents TechyHR One as an enterprise workforce, HR, customer-support, workflow, integration, and governed AI platform.",
     "docs:README.md#product-scope"),
    ("Contact and consultation workflow", "support_procedure",
     "For pricing, quotations, project scope, SLAs, customer-specific commitments, IoT, robotics, or services not explicitly documented, request contact details through the approved support workflow and hand the conversation to an authorized human representative.",
     "phase4:review-required:consultation-workflow"),
)


async def seed(tenant_id: UUID) -> tuple[int, int]:
    inserted = updated = 0
    async with SessionFactory() as session:
        async with session.begin():
            await session.execute(
                text("SELECT set_config('app.tenant_id', :tenant, true)"),
                {"tenant": str(tenant_id)},
            )
            tenant_name = await session.scalar(
                text("SELECT name FROM tenants WHERE id=:tenant"), {"tenant": tenant_id}
            )
            if tenant_name != "Techy Fellow Limited":
                raise RuntimeError("Seed target must be the Techy Fellow Limited tenant")
            for title, category, content, source in ITEMS:
                item_id = uuid4()
                value = await session.scalar(text("""
                    INSERT INTO ai_knowledge_items
                      (id,tenant_id,title,category,content,source_reference,
                       approval_status,approved,active)
                    VALUES (:id,:tenant,:title,:category,:content,:source,'draft',false,true)
                    ON CONFLICT (tenant_id,source_reference) DO UPDATE
                    SET title=EXCLUDED.title,category=EXCLUDED.category,
                        content=EXCLUDED.content,version=ai_knowledge_items.version+1,
                        updated_at=now()
                    WHERE ai_knowledge_items.approval_status<>'approved'
                      AND (ai_knowledge_items.title,ai_knowledge_items.category,
                           ai_knowledge_items.content)
                          IS DISTINCT FROM (EXCLUDED.title,EXCLUDED.category,EXCLUDED.content)
                    RETURNING (xmax=0)
                """), {"id": item_id, "tenant": tenant_id, "title": title,
                         "category": category, "content": content, "source": source})
                if value is True:
                    inserted += 1
                elif value is False:
                    updated += 1
            await session.execute(text("""
                INSERT INTO audit_events
                  (id,tenant_id,actor_reference,action_type,resource_type,
                   resource_id,outcome,sanitized_metadata)
                VALUES (:id,:tenant,'phase4_seed','ai.knowledge.seeded',
                        'ai_knowledge_item',NULL,'succeeded',CAST(:metadata AS jsonb))
            """), {"id": uuid4(), "tenant": tenant_id,
                     "metadata": json.dumps({"inserted": inserted, "updated": updated,
                                              "approval_status": "draft"})})
    return inserted, updated


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tenant-id", type=UUID, required=True)
    args = parser.parse_args()
    inserted, updated = asyncio.run(seed(args.tenant_id))
    print(f"knowledge_seed inserted={inserted} updated={updated} approval_status=draft")


if __name__ == "__main__":
    main()
