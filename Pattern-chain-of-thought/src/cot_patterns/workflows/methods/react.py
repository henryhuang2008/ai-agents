from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph

from ..common.core import make_model_node
from ..common.state import WorkflowState


def build_react(model: Any):
    from ...models import SubwayLookupArgs

    def lookup_node(state):
        if state.get("status") in ("failed", "limit_reached"):
            return {"status": state["status"], "error": state.get("error")}
        if state.get("tools", 0) >= state.get("limits", {}).get("tool_calls", 4):
            return {"status": "limit_reached", "error": "Tool-call limit reached"}
        try:
            args = SubwayLookupArgs.model_validate(state.get("answer", {}).get("lookup", {}))
        except Exception as exc:
            return {
                "tools": state.get("tools", 0) + 1,
                "tool_results": state.get("tool_results", []) + [{"tool": "subway_lookup", "error": str(exc)}],
                "status": "failed",
                "error": f"Tool failure: {exc}",
            }
        if args.lookup_kind == "stop":
            return {"lookup_stopped": True}
        fixture = state.get("tool_data", state["input_data"])
        notice = fixture.get("closure", {}) if args.include_notice and args.lookup_kind == "service_notice" else None
        routes = fixture.get("routes", [])[:args.max_routes] if args.lookup_kind == "timetable" else []
        result = {
            "lookup_kind": args.lookup_kind, "notice": notice, "routes": routes,
            "lookup_limit": args.max_routes,
            "lookup_index": state.get("tools", 0) + 1,
        }
        return {
            "tool_results": state.get("tool_results", []) + [result],
            "tools": state.get("tools", 0) + 1,
            "artifacts": state.get("artifacts", []) + [{"react_observation": result}],
        }

    graph = StateGraph(WorkflowState)
    graph.add_node("decide_first", make_model_node(
        model,
        "Choose service_notice or timetable; return answer.lookup={lookup_kind, max_routes, include_notice}. "
        "Set max_routes to at most 4.",
    ))
    graph.add_node("lookup_first", lookup_node)
    graph.add_node("decide_again", make_model_node(
        model,
        "Review prior read-only observations. If another source is needed, request the other lookup kind. "
        "Otherwise stop with answer.lookup={lookup_kind:'stop', max_routes:1, include_notice:false}.",
    ))
    graph.add_node("lookup_again", lookup_node)
    graph.add_node("final_answer", make_model_node(
        model,
        "Answer from the read-only timetable/notice observations only; stop after at most two lookups and cite record IDs.",
    ))
    graph.add_edge(START, "decide_first")
    graph.add_edge("decide_first", "lookup_first")
    graph.add_edge("lookup_first", "decide_again")
    graph.add_conditional_edges(
        "decide_again",
        lambda state: "final_answer" if state.get("answer", {}).get("lookup", {}).get("lookup_kind") == "stop"
        else "lookup_again",
        {"final_answer": "final_answer", "lookup_again": "lookup_again"},
    )
    graph.add_edge("lookup_again", "final_answer")
    graph.add_edge("final_answer", END)
    return graph.compile()
