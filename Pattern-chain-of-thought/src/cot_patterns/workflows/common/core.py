from __future__ import annotations

import json
from typing import Any, Callable

from langgraph.graph import END, START, StateGraph

from ...models import CaseAnswer
from .state import WorkflowState


def _text(response: Any) -> str:
    content = getattr(response, "content", response)
    if isinstance(content, list):
        return "".join(part.get("text", "") if isinstance(part, dict) else str(part) for part in content)
    return str(content)


def parse_response(response: Any) -> dict[str, Any]:
    if isinstance(response, CaseAnswer):
        return response.model_dump()
    if isinstance(response, dict):
        return CaseAnswer.model_validate(response).model_dump()
    text = _text(response).strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
        if text.lower().startswith("json"):
            text = text[4:].strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("Model did not return a JSON object")
    return CaseAnswer.model_validate_json(text[start:end + 1]).model_dump()


def _invoke(state: WorkflowState, model: Any, prompt: str) -> dict[str, Any]:
    if state.get("status") in ("failed", "limit_reached"):
        return {"status": state["status"], "error": state.get("error")}
    limits = state.get("limits", {})
    usage_now = state.get("tokens", {})
    if state.get("calls", 0) >= limits.get("model_calls", 8):
        return {"status": "limit_reached", "error": "Model-call limit reached"}
    if usage_now.get("input_tokens", 0) + usage_now.get("output_tokens", 0) >= limits.get("tokens", 9000):
        return {"status": "limit_reached", "error": "Token limit reached"}
    try:
        response = model.invoke(prompt)
    except Exception as exc:
        return {
            "calls": state.get("calls", 0) + 1,
            "artifacts": state.get("artifacts", []) + [{
                "status": "failed", "error": f"Model call failed: {type(exc).__name__}"
            }],
            "status": "failed",
            "error": f"Model call failed: {type(exc).__name__}",
        }
    try:
        parsed = parse_response(response)
    except Exception as exc:
        return {
            "calls": state.get("calls", 0) + 1,
            "artifacts": state.get("artifacts", []) + [{
                "status": "failed", "invalid_model_output": _text(response), "error": str(exc)
            }],
            "status": "failed",
            "error": f"Invalid model output: {exc}",
        }
    usage = getattr(response, "usage_metadata", None) or {}
    token_delta = {
        "input_tokens": int(usage.get("input_tokens", 0)),
        "output_tokens": int(usage.get("output_tokens", 0)),
    }
    if sum(usage_now.values()) + sum(token_delta.values()) > limits.get("tokens", 9000):
        return {
            "calls": state.get("calls", 0) + 1,
            "tokens": {**usage_now, **{key: usage_now.get(key, 0) + value for key, value in token_delta.items()}},
            "status": "limit_reached",
            "error": "Token limit reached after model response",
            "artifacts": state.get("artifacts", []) + [{
                "status": "limit_reached", "answer_rejected": "token limit exceeded"
            }],
        }
    tokens = state.get("tokens", {"input_tokens": 0, "output_tokens": 0}).copy()
    for key, value in token_delta.items():
        tokens[key] = tokens.get(key, 0) + value
    answer = parsed.get("answer", {})
    if state.get("case_id") == "airline" and parsed.get("claims"):
        answer = {**answer, "claims": parsed["claims"]}
    artifact = {
        "status": "success",
        "plan": parsed.get("plan", ""),
        "confidence": parsed.get("confidence", "unknown"),
        "answer": answer,
    }
    return {
        "answer": answer,
        "calls": state.get("calls", 0) + 1,
        "tokens": tokens,
        "artifacts": state.get("artifacts", []) + [artifact],
        "status": "success",
    }


def make_model_node(model: Any, directive: str, example: str = "",
                    include_prior: bool = True) -> Callable[[WorkflowState], dict[str, Any]]:
    def node(state: WorkflowState) -> dict[str, Any]:
        data = json.dumps(state["input_data"], ensure_ascii=False, sort_keys=True)
        prior = ""
        if include_prior and (state.get("artifacts") or state.get("tool_results")):
            prior = (
                "\nPrior graph artifacts (use as intermediate work, not as authoritative facts):\n"
                + json.dumps(
                    {"artifacts": state.get("artifacts", []), "tool_results": state.get("tool_results", [])},
                    ensure_ascii=False,
                )
            )
        prompt = (
            "You are answering a synthetic local-data benchmark. Use only the supplied JSON data. "
            "Return one JSON object with fields answer (object), plan (short summary, not private reasoning), "
            "claims (array of {claim, evidence_ids, label}), and confidence. "
            f"Required method: {directive}\n{example}\n"
            f"Case: {state['case_id']}; fixture: {state['fixture_version']}; "
            f"expected answer fields and question:\n{state.get('prompt_context', '')}\n"
            f"Input JSON:\n{data}{prior}"
        )
        return _invoke(state, model, prompt)
    return node


def build_sequence(nodes: list[tuple[str, Callable[[WorkflowState], dict[str, Any]]]]) -> Any:
    graph = StateGraph(WorkflowState)
    graph_nodes = [(f"step_{name}", node) for name, node in nodes]
    for name, node in graph_nodes:
        graph.add_node(name, node)
    graph.add_edge(START, graph_nodes[0][0])
    for (name, _), (next_name, _) in zip(graph_nodes, graph_nodes[1:]):
        graph.add_edge(name, next_name)
    graph.add_edge(graph_nodes[-1][0], END)
    return graph.compile()

