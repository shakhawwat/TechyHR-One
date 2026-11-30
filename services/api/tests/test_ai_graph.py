from uuid import uuid4
import pytest

from app.ai.graph import AIConversationGraph, checkpoint_key
from app.ai.mock import DeterministicMockAgentBackend
from app.ai.schemas import ConversationTurn, DecisionStatus, HandoverRule, KnowledgeItem, OrchestrationRequest

def request(text:str,**changes)->OrchestrationRequest:
    values={"tenant_id":uuid4(),"conversation_id":uuid4(),"incoming_message_id":uuid4(),"provider_message_id":"wamid.graph","text":text}
    values.update(changes); return OrchestrationRequest(**values)

def knowledge(): return (KnowledgeItem(id=uuid4(),title="AI services",category="product_service",content="Approved AI chatbot development services."),)
def rule(name:str,priority:int,match_type:str,conditions:dict)->HandoverRule:
    return HandoverRule(id=uuid4(),name=name,priority=priority,match_type=match_type,match_conditions=conditions)

@pytest.mark.asyncio
async def test_normal_service_inquiry_uses_bounded_draft_and_review():
    backend=DeterministicMockAgentBackend(); graph=AIConversationGraph(backend)
    result=await graph.run(request("Tell me about your chatbot service",knowledge=knowledge()))
    assert result.agent_calls == 2 and backend.draft_calls == 1 and backend.review_calls == 1
    assert result.decision.status is DecisionStatus.DRAFT
    assert result.draft and result.draft.grounded_knowledge_ids

@pytest.mark.asyncio
async def test_greeting_and_missing_knowledge_avoid_model_calls_in_english_and_bangla():
    backend=DeterministicMockAgentBackend(); graph=AIConversationGraph(backend)
    greeting=await graph.run(request("হ্যালো")); missing=await graph.run(request("এই সেবা সম্পর্কে বিস্তারিত বলুন"))
    assert greeting.agent_calls==missing.agent_calls==0
    assert greeting.decision.status is DecisionStatus.APPROVED
    assert missing.decision.status is DecisionStatus.CLARIFICATION_NEEDED
    assert "বিস্তারিত" in missing.draft.text

@pytest.mark.asyncio
async def test_priority_rule_wins_and_context_can_match_without_model_call():
    high=rule("Urgent account",10,"keywords",{"keywords":["account locked"]})
    low=rule("General support",50,"intent",{"intents":["support"]})
    graph=AIConversationGraph(DeterministicMockAgentBackend())
    result=await graph.run(request("Please help",recent_context=(ConversationTurn(role="customer",text="My account locked yesterday"),),handover_rules=(low,high),knowledge=knowledge()))
    assert result.matched_rule_id==high.id
    assert result.decision.status is DecisionStatus.HUMAN_HANDOFF
    assert result.agent_calls==0 and result.conversation_summary

@pytest.mark.asyncio
async def test_no_matching_rule_continues_ai_and_human_request_is_mandatory():
    unrelated=rule("Payroll",1,"keywords",{"keywords":["payroll"]})
    graph=AIConversationGraph(DeterministicMockAgentBackend())
    normal=await graph.run(request("Tell me about AI",handover_rules=(unrelated,),knowledge=knowledge()))
    human=await graph.run(request("I need a human agent",handover_rules=(),knowledge=knowledge()))
    assert normal.agent_calls==2 and normal.matched_rule_id is None
    assert human.decision.status is DecisionStatus.HUMAN_HANDOFF and human.agent_calls==0

def test_checkpoint_key_is_stable_and_tenant_isolated():
    conversation=uuid4(); tenant_a=uuid4(); tenant_b=uuid4()
    assert checkpoint_key(tenant_a,conversation)==checkpoint_key(tenant_a,conversation)
    assert checkpoint_key(tenant_a,conversation)!=checkpoint_key(tenant_b,conversation)
