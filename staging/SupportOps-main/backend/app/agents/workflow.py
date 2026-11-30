from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.agents.nodes import DeterministicSupportNodes
from app.agents.state import AgentState


def build_support_workflow(
    nodes: DeterministicSupportNodes,
) -> CompiledStateGraph:
    graph = StateGraph(AgentState)

    graph.add_node(
        "load_context",
        nodes.load_context,
    )
    graph.add_node(
        "classify_ticket",
        nodes.classify_ticket,
    )
    graph.add_node(
        "retrieve_customer_context",
        nodes.retrieve_customer_context,
    )
    graph.add_node(
        "retrieve_order_context",
        nodes.retrieve_order_context,
    )
    graph.add_node(
        "retrieve_knowledge_context",
        nodes.retrieve_knowledge_context,
    )
    graph.add_node(
        "assess_risk",
        nodes.assess_risk,
    )
    graph.add_node(
        "evaluate_escalation_routing",
        nodes.evaluate_escalation_routing,
    )
    graph.add_node(
        "draft_response",
        nodes.draft_response,
    )
    graph.add_node(
        "decide_approval",
        nodes.decide_approval,
    )
    graph.add_node(
        "persist_result",
        nodes.persist_result,
    )

    graph.add_edge(
        START,
        "load_context",
    )
    graph.add_edge(
        "load_context",
        "classify_ticket",
    )
    graph.add_edge(
        "classify_ticket",
        "retrieve_customer_context",
    )
    graph.add_edge(
        "retrieve_customer_context",
        "retrieve_order_context",
    )
    graph.add_edge(
        "retrieve_order_context",
        "retrieve_knowledge_context",
    )
    graph.add_edge(
        "retrieve_knowledge_context",
        "assess_risk",
    )
    graph.add_edge(
        "assess_risk",
        "evaluate_escalation_routing",
    )
    graph.add_edge(
        "evaluate_escalation_routing",
        "draft_response",
    )
    graph.add_edge(
        "draft_response",
        "decide_approval",
    )
    graph.add_edge(
        "decide_approval",
        "persist_result",
    )
    graph.add_edge(
        "persist_result",
        END,
    )

    return graph.compile()
