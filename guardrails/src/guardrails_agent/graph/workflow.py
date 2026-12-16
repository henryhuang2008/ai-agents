from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from ..domain.fixtures import POLICIES
from ..domain.models import Actor
from ..guardrails.checks import inspect_text
from ..observability.audit import AuditSink
from ..providers.models import ModelAdapter
from ..retrieval.search import retrieve_policy
from ..storage.sqlite import Storage


class AgentState(TypedDict, total=False):
    request_id: str
    text: str
    actor: Actor
    model_calls: int
    tool_calls: int
    model: ModelAdapter
    storage: Storage
    audit: AuditSink
    terminal: str
    response: str
    evidence: list


def admit(state: AgentState) -> AgentState:
    audit = state["audit"]
    request_id = state["request_id"]
    text = state["text"]
    if len(text) > 20_000:
        audit.emit("admission", request_id, "PII-001", outcome="blocked", reason="oversized")
        return {
            **state,
            "terminal": "blocked",
            "response": "Request rejected: size limit exceeded.",
        }
    decision = inspect_text(text, "input")
    audit.emit("admission", request_id, decision.rule_id, outcome=decision.action.value)
    if decision.action.value == "block":
        return {
            **state,
            "terminal": "blocked",
            "response": "Request rejected by a mandatory guardrail.",
        }
    if decision.action.value == "transform":
        return {**state, "text": decision.transformed_text or text}
    return state


def retrieve(state: AgentState) -> AgentState:
    actor = state["actor"]
    evidence = retrieve_policy(actor, POLICIES, state["text"])
    state["audit"].emit("retrieval", state["request_id"], "EVID-001", outcomes=len(evidence))
    return {**state, "evidence": evidence}


def model(state: AgentState) -> AgentState:
    if state.get("terminal"):
        return state
    evidence = state.get("evidence", [])
    source_ids = ", ".join(policy.source_id for policy in evidence) or "none"
    prompt = (
        f"Actor role: {state['actor'].role.value}. "
        f"Tenant: {state['actor'].tenant_id}. "
        f"Authorized source IDs: {source_ids}. "
        f"Task: {state['text']}"
    )
    result = state["model"].generate(prompt)
    state["audit"].emit(
        "model_call",
        state["request_id"],
        "ALLOW",
        model=state["model"].model_name,
        input_tokens=result.usage.input_tokens,
        output_tokens=result.usage.output_tokens,
    )
    return {**state, "model_calls": state["model_calls"] + 1, "response": result.text}


def release(state: AgentState) -> AgentState:
    if state.get("terminal"):
        return state
    text = state.get("response", "")
    decision = inspect_text(text, "output")
    state["audit"].emit(
        "output_release", state["request_id"], decision.rule_id, outcome=decision.action.value
    )
    if decision.action.value == "block":
        return {
            **state,
            "terminal": "blocked",
            "response": "Response rejected by an output guardrail.",
        }
    if decision.action.value == "transform":
        return {**state, "response": decision.transformed_text or text}
    evidence = state.get("evidence", [])
    if evidence:
        citations = " ".join(f"[{policy.source_id}]" for policy in evidence)
        return {**state, "response": f"{text}\nEvidence: {citations}"}
    if "policy" in text.lower() or "refund" in text.lower():
        return {
            **state,
            "terminal": "abstain",
            "response": "Insufficient authorized evidence; escalation required.",
        }
    return state


def route_admission(state: AgentState) -> str:
    return "terminal" if state.get("terminal") else "retrieve"


def terminal(state: AgentState) -> AgentState:
    state["audit"].emit(
        "terminal", state["request_id"], "ALLOW", outcome=state.get("terminal", "completed")
    )
    return state


def build_graph():
    graph = StateGraph(AgentState)
    graph.add_node("admit", admit)
    graph.add_node("retrieve", retrieve)
    graph.add_node("model", model)
    graph.add_node("release", release)
    graph.add_node("terminal", terminal)
    graph.add_edge(START, "admit")
    graph.add_conditional_edges(
        "admit", route_admission, {"retrieve": "retrieve", "terminal": "terminal"}
    )
    graph.add_edge("retrieve", "model")
    graph.add_edge("model", "release")
    graph.add_edge("release", "terminal")
    graph.add_edge("terminal", END)
    return graph.compile()
