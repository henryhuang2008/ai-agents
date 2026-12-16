import re
from typing import TypedDict

from langchain_core.messages import HumanMessage, ToolMessage
from langgraph.graph import END, StateGraph

from ..config import get_model
from ..retrieval import retrieve_tools
from ..catalog import TOOL_CATALOG, TOOLS_BY_NAME


class WorkflowState(TypedDict, total=False):
    messages: list
    order_id: str | None
    shortlist: list[str]
    tool_rounds: int
    executed_tools: list[str]
    answer: str
    all_tools: bool


def _order_id_from(text: str) -> str | None:
    match = re.search(r"\bORD-\d+\b", text, flags=re.IGNORECASE)
    return match.group(0).upper() if match else None


def retrieve_node(state: WorkflowState) -> WorkflowState:
    latest = next(
        (message.content for message in reversed(state["messages"]) if isinstance(message, HumanMessage)),
        "",
    )
    shortlist = [tool_obj.name for tool_obj in TOOL_CATALOG] if state.get("all_tools") else retrieve_tools(latest)
    return {
        **state,
        "order_id": state.get("order_id") or _order_id_from(latest),
        "shortlist": shortlist,
        "tool_rounds": 0,
        "executed_tools": [],
    }


def clarify_node(state: WorkflowState) -> WorkflowState:
    shortlist = state.get("shortlist", [])
    if not shortlist:
        answer = (
            "I can help with order status, shipment tracking, delivery estimates, "
            "returns, refunds, payments, or invoices. Please ask an order-related question."
        )
    else:
        answer = "Which order ID should I look up? Please provide an ID such as ORD-1042."
    return {**state, "answer": answer}


def route_after_retrieval(state: WorkflowState) -> str:
    if not state.get("shortlist"):
        return "clarify"
    if not state.get("order_id"):
        return "clarify"
    return "select"


def select_node(state: WorkflowState) -> WorkflowState:
    tools = [TOOLS_BY_NAME[name] for name in state["shortlist"] if name in TOOLS_BY_NAME]
    model = get_model().bind_tools(tools)
    response = model.invoke(state["messages"])
    messages = state["messages"] + [response]
    return {**state, "messages": messages}


def execute_node(state: WorkflowState) -> WorkflowState:
    response = state["messages"][-1]
    tool_calls = getattr(response, "tool_calls", []) or []
    shortlist = set(state["shortlist"])
    executed = list(state.get("executed_tools", []))
    messages = list(state["messages"])

    for call in tool_calls:
        name = call["name"]
        call_id = call["id"]
        args = call["args"]

        if name not in shortlist:
            result = {
                "status": "invalid_tool",
                "message": f"Tool {name} is outside the retrieved shortlist.",
            }
        else:
            args = dict(args)
            args["order_id"] = state["order_id"]
            tool_obj = TOOLS_BY_NAME[name]
            try:
                result = tool_obj.invoke(args)
            except Exception as exc:
                result = {"status": "lookup_error", "message": str(exc)}
            executed.append(name)
        messages.append(ToolMessage(content=str(result), tool_call_id=call_id, name=name))

    if not tool_calls:
        return {**state, "messages": messages, "executed_tools": executed}

    return {
        **state,
        "messages": messages,
        "executed_tools": executed,
        "tool_rounds": state.get("tool_rounds", 0) + 1,
    }


def route_after_execution(state: WorkflowState) -> str:
    if state["tool_rounds"] == 1:
        return "follow_up"
    return "respond"


def follow_up_node(state: WorkflowState) -> WorkflowState:
    tools = [TOOLS_BY_NAME[name] for name in state["shortlist"] if name in TOOLS_BY_NAME]
    model = get_model().bind_tools(tools)
    response = model.invoke(state["messages"])
    return {**state, "messages": state["messages"] + [response]}


def route_after_follow_up(state: WorkflowState) -> str:
    response = state["messages"][-1]
    if getattr(response, "tool_calls", None):
        return "execute"
    return "respond"


def respond_node(state: WorkflowState) -> WorkflowState:
    model = get_model()
    response = model.invoke([
        *state["messages"],
        HumanMessage(
            content=(
                "Answer the customer's question using only the tool results above. "
                "Do not invent dates or statuses. If information is unavailable, say so."
            )
        ),
    ])
    return {**state, "answer": response.content}


def compile_workflow(model=None):
    builder = StateGraph(WorkflowState)
    builder.add_node("retrieve", retrieve_node)
    builder.add_node("clarify", clarify_node)
    builder.add_node("select", select_node)
    builder.add_node("execute", execute_node)
    builder.add_node("follow_up", follow_up_node)
    builder.add_node("respond", respond_node)

    builder.set_entry_point("retrieve")
    builder.add_conditional_edges(
        "retrieve",
        route_after_retrieval,
        {"clarify": "clarify", "select": "select"},
    )
    builder.add_edge("clarify", END)
    builder.add_edge("select", "execute")
    builder.add_conditional_edges(
        "execute",
        route_after_execution,
        {"follow_up": "follow_up", "respond": "respond"},
    )
    builder.add_conditional_edges(
        "follow_up",
        route_after_follow_up,
        {"execute": "execute", "respond": "respond"},
    )
    builder.add_edge("respond", END)
    return builder.compile()


def run_workflow(question: str, order_id: str | None = None, all_tools: bool = False) -> dict:
    state: WorkflowState = {
        "messages": [HumanMessage(content=question)],
        "order_id": order_id,
        "shortlist": [],
        "tool_rounds": 0,
        "executed_tools": [],
        "all_tools": all_tools,
    }
    final = compile_workflow().invoke(state)
    return {
        "answer": final.get("answer", ""),
        "shortlist": final.get("shortlist", []),
        "executed_tools": final.get("executed_tools", []),
        "order_id": final.get("order_id"),
    }
