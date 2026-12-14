"""Compile the shared investigation workflow with optional checkpoints and memory."""

from langgraph.graph import END, START, StateGraph

from context_engineering.graph.nodes import InvestigationNodes
from context_engineering.graph.state import InvestigationState


def build_investigation_graph(foundation, adapter, diagnostics, *, persistence=None, checkpointer=None,
                              pause_after_diagnostics=False, pipeline=False):
    nodes = InvestigationNodes(foundation, adapter, diagnostics, persistence=persistence)
    graph = StateGraph(InvestigationState)
    for name in ("agent", "tools", "request_evidence", "report", "extract"):
        graph.add_node(name, getattr(nodes, name))
    if pipeline:
        graph.add_node("prepare_context", nodes.prepare_context)
        graph.add_node("persist_memory", nodes.persist_memory)
        graph.add_edge(START, "prepare_context")
        graph.add_edge("prepare_context", "agent")
    else:
        graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", nodes.route, {
        "tools": "tools", "request_evidence": "request_evidence", "report": "report",
    })
    graph.add_edge("tools", "prepare_context" if pipeline else "agent")
    graph.add_edge("request_evidence", "prepare_context" if pipeline else "agent")
    graph.add_edge("report", "extract")
    if pipeline:
        graph.add_edge("extract", "persist_memory")
        graph.add_edge("persist_memory", END)
    else:
        graph.add_edge("extract", END)
    return graph.compile(checkpointer=checkpointer, interrupt_after=["tools"] if pause_after_diagnostics else None)
