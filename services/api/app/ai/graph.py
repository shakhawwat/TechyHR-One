from __future__ import annotations

import hashlib
import re
from typing import TypedDict
from uuid import UUID

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from app.ai.orchestration import (
    PROMPT_INJECTION,
    ConversationAgentBackend,
    _simple_greeting,
    classify_intake,
)
from app.ai.schemas import (
    DecisionStatus,
    DraftReply,
    HandoverRule,
    IntakeResult,
    OrchestrationRequest,
    OrchestrationResult,
    QualityDecision,
)


class GraphState(TypedDict, total=False):
    request: OrchestrationRequest
    intake: IntakeResult
    matched_rule: HandoverRule | None
    draft: DraftReply | None
    decision: QualityDecision
    agent_calls: int
    summary: str | None
    unresolved_count: int
    failure_count: int


def checkpoint_key(tenant_id: UUID, conversation_id: UUID) -> str:
    """Opaque tenant+conversation key; never shares a namespace across tenants."""
    raw = f"{tenant_id}:{conversation_id}".encode()
    return "techyhr:" + hashlib.sha256(raw).hexdigest()


def match_rule(rule: HandoverRule, request: OrchestrationRequest, intake: IntakeResult) -> bool:
    conditions = rule.match_conditions or {}
    if rule.match_type == "human_request":
        return intake.human_requested
    if rule.match_type == "sensitive":
        return intake.sensitive or intake.urgent
    if rule.match_type == "intent":
        values = conditions.get("intents", [])
        return isinstance(values, list) and intake.intent.value in values
    if rule.match_type in {"keywords", "semantic", "context", "department"}:
        values = conditions.get("phrases", conditions.get("keywords", []))
        if not isinstance(values, list):
            return False
        haystack = " ".join(
            [request.text, *(turn.text for turn in request.recent_context[-8:])]
        ).casefold()
        return any(
            isinstance(value, str)
            and re.search(rf"(?<!\w){re.escape(value.casefold())}(?!\w)", haystack)
            for value in values
        )
    if rule.match_type == "repeated_failure":
        threshold = conditions.get("minimum_failures", 2)
        return isinstance(threshold, int) and request.failure_count >= threshold
    return False


class AIConversationGraph:
    """LangGraph StateGraph conversation workflow with 8 canonical nodes."""

    def __init__(
        self,
        backend: ConversationAgentBackend,
        *,
        checkpointer: MemorySaver | None = None,
    ) -> None:
        self.backend = backend
        self.checkpointer = checkpointer or MemorySaver()

        builder = StateGraph(GraphState)
        builder.add_node("load_conversation", self._load_conversation)
        builder.add_node("detect_intent", self._detect_intent)
        builder.add_node("evaluate_rules", self._evaluate_rules)
        builder.add_node("retrieve_knowledge", self._retrieve_knowledge)
        builder.add_node("generate_response", self._generate_response)
        builder.add_node("validate_response", self._validate_response)
        builder.add_node("handover_or_reply", self._handover_or_reply)
        builder.add_node("save_state", self._save_state)

        builder.add_edge(START, "load_conversation")
        builder.add_edge("load_conversation", "detect_intent")
        builder.add_edge("detect_intent", "evaluate_rules")
        builder.add_conditional_edges(
            "evaluate_rules",
            self._after_evaluate_rules,
            {"handover": "handover_or_reply", "continue": "retrieve_knowledge"},
        )
        builder.add_conditional_edges(
            "retrieve_knowledge",
            self._after_retrieve_knowledge,
            {"generate": "generate_response", "deterministic": "validate_response"},
        )
        builder.add_edge("generate_response", "validate_response")
        builder.add_edge("validate_response", "handover_or_reply")
        builder.add_edge("handover_or_reply", "save_state")
        builder.add_edge("save_state", END)

        self.compiled = builder.compile(checkpointer=self.checkpointer)

    async def run(self, request: OrchestrationRequest) -> OrchestrationResult:
        thread_id = checkpoint_key(request.tenant_id, request.conversation_id)
        state = await self.compiled.ainvoke(
            {"request": request, "agent_calls": 0, "matched_rule": None},
            config={"configurable": {"thread_id": thread_id}},
        )
        return OrchestrationResult(
            intake=state["intake"],
            draft=state.get("draft"),
            decision=state["decision"],
            agent_calls=state.get("agent_calls", 0),
            matched_rule_id=state["matched_rule"].id if state.get("matched_rule") else None,
            conversation_summary=state.get("summary"),
        )

    async def _load_conversation(self, state: GraphState) -> dict:
        request = state["request"]
        return {
            "unresolved_count": request.unresolved_count,
            "failure_count": request.failure_count,
        }

    async def _detect_intent(self, state: GraphState) -> dict:
        return {"intake": classify_intake(state["request"].text)}

    async def _evaluate_rules(self, state: GraphState) -> dict:
        request, intake = state["request"], state["intake"]
        mandatory = request.human_assigned or intake.human_requested or intake.urgent or intake.sensitive
        injection = bool(PROMPT_INJECTION.search(request.text)) or any(
            PROMPT_INJECTION.search(item.content) for item in request.knowledge
        )
        if mandatory or injection:
            reason = "Mandatory safety or human-ownership restriction"
            return {
                "decision": QualityDecision(
                    status=DecisionStatus.HUMAN_HANDOFF, reason=reason, confidence=0.99
                )
            }
        matched = next(
            (
                rule
                for rule in sorted(request.handover_rules, key=lambda x: (x.priority, str(x.id)))
                if match_rule(rule, request, intake)
            ),
            None,
        )
        if matched:
            if matched.action in {"human_handoff", "pause_ai"}:
                return {
                    "matched_rule": matched,
                    "decision": QualityDecision(
                        status=DecisionStatus.HUMAN_HANDOFF,
                        reason=f"Matched handover rule: {matched.name}",
                        confidence=0.99,
                    ),
                }
            if matched.action == "clarification_needed":
                return {
                    "matched_rule": matched,
                    "decision": QualityDecision(
                        status=DecisionStatus.CLARIFICATION_NEEDED,
                        reason=f"Clarification required: {matched.name}",
                        confidence=0.95,
                    ),
                }
            if matched.action == "continue_ai":
                return {"matched_rule": matched}
        return {}

    def _after_evaluate_rules(self, state: GraphState) -> str:
        if state.get("decision") and state["decision"].status is DecisionStatus.HUMAN_HANDOFF:
            return "handover"
        return "continue"

    async def _retrieve_knowledge(self, state: GraphState) -> dict:
        request, intake = state["request"], state["intake"]
        if intake.intent.value == "greeting":
            return {
                "draft": DraftReply(text=_simple_greeting(intake.language)),
                "decision": QualityDecision(
                    status=DecisionStatus.APPROVED,
                    reason="Deterministic greeting",
                    confidence=0.99,
                ),
            }
        if not request.knowledge:
            text = "Could you share a little more detail so I can answer accurately?"
            if intake.language.value == "bn":
                text = "সঠিকভাবে উত্তর দিতে অনুগ্রহ করে আরেকটু বিস্তারিত জানাবেন?"
            elif intake.language.value == "mixed":
                text = "সঠিক উত্তর দিতে could you share a little more detail?"
            return {
                "draft": DraftReply(text=text),
                "decision": QualityDecision(
                    status=DecisionStatus.CLARIFICATION_NEEDED,
                    reason="No approved knowledge; safe clarification",
                    confidence=0.95,
                ),
            }
        return {}

    def _after_retrieve_knowledge(self, state: GraphState) -> str:
        return "deterministic" if state.get("draft") is not None else "generate"

    async def _generate_response(self, state: GraphState) -> dict:
        draft = await self.backend.draft(state["request"], state["intake"])
        return {"draft": draft, "agent_calls": state.get("agent_calls", 0) + 1}

    async def _validate_response(self, state: GraphState) -> dict:
        if state.get("decision") is not None:
            return {}
        decision = await self.backend.review(
            state["request"], state["intake"], state["draft"]
        )
        return {"decision": decision, "agent_calls": state.get("agent_calls", 0) + 1}

    async def _handover_or_reply(self, state: GraphState) -> dict:
        if state.get("decision") and state["decision"].status is DecisionStatus.HUMAN_HANDOFF:
            rule_name = state["matched_rule"].name if state.get("matched_rule") else "safety rule"
            department = state["matched_rule"].target_department if state.get("matched_rule") else None
            dept_info = f" Target team: {department}." if department else ""
            turns = state["request"].recent_context[-3:]
            query = state["request"].text[:120]
            summary = (
                f"Handover triggered by {rule_name}.{dept_info} "
                f"Customer query: '{query}'. ({len(turns) + 1} interaction(s))"
            )
            return {"summary": summary[:1000]}
        return {}

    async def _save_state(self, state: GraphState) -> dict:
        return {
            "unresolved_count": (
                state.get("unresolved_count", 0) + 1
                if state.get("decision") and state["decision"].status is DecisionStatus.CLARIFICATION_NEEDED
                else 0
            ),
            "failure_count": 0,
        }
