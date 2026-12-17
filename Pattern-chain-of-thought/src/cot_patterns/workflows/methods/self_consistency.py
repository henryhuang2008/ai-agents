from __future__ import annotations

from collections import Counter
from typing import Any

from langgraph.graph import END, START, StateGraph

from ..common.core import make_model_node
from ..common.state import WorkflowState


def build_self_consistency(model: Any):
    names = [f"sample_{i}" for i in range(1, 6)]
    graph = StateGraph(WorkflowState)
    for name in names:
        sample_node = make_model_node(
            model,
            "Use a concise zero-shot calculation plan and return an independent answer without relying on earlier samples.",
            include_prior=False,
        )

        def capture(state, key=name, call=sample_node):
            outcome = call(state)
            return {key: outcome}

        graph.add_node(f"call_{name}", capture)

    def vote(state):
        samples = [state.get(name, {}) for name in names]
        answers = [sample.get("answer", {}) for sample in samples if sample.get("status") == "success"]
        calls = sum(sample.get("calls", 0) for sample in samples)
        tokens = {
            key: sum(sample.get("tokens", {}).get(key, 0) for sample in samples)
            for key in ("input_tokens", "output_tokens")
        }
        artifacts = []
        for name, sample in zip(names, samples):
            artifacts.append({
                "sample": name,
                "status": sample.get("status", "not_run"),
                "error": sample.get("error"),
                "answer": sample.get("answer"),
                "details": sample.get("artifacts", []),
            })
        if not answers:
            return {"calls": calls, "tokens": tokens, "artifacts": artifacts,
                    "status": "failed", "error": "No self-consistency samples were returned"}
        if sum(tokens.values()) > state.get("limits", {}).get("tokens", 9000):
            return {
                "calls": calls, "tokens": tokens, "artifacts": artifacts,
                "status": "limit_reached", "error": "Token limit reached across parallel samples",
            }
        counts = Counter(a.get("match_count") for a in answers if a.get("match_count") is not None)
        if not counts:
            return {"calls": calls, "tokens": tokens, "artifacts": artifacts,
                    "status": "failed", "error": "Samples did not contain match_count"}
        winner, occurrences = counts.most_common(1)[0]
        winner_rows = [
            a.get("mismatches", [])
            for a in answers if a.get("match_count") == winner
        ]
        same_rows = bool(winner_rows) and all(rows == winner_rows[0] for rows in winner_rows)
        return {
            "answer": {
                "match_count": winner if occurrences >= 3 else None,
                "mismatches": winner_rows[0] if occurrences >= 3 and same_rows else [],
                "count_disagreement": occurrences < 3 or len(counts) > 1,
                "row_disagreement": not same_rows,
            },
            "artifacts": state.get("artifacts", []) + [{
                "sample_count": len(answers), "count_votes": dict(counts),
                "row_agreement_among_winners": same_rows,
            }] + artifacts,
            "calls": calls,
            "tokens": tokens,
            "status": "success" if occurrences >= 3 else "abstained",
        }
    graph.add_node("join_vote", vote)
    graph_nodes = [f"call_{name}" for name in names]
    for node in graph_nodes:
        graph.add_edge(START, node)
    graph.add_edge(graph_nodes, "join_vote")
    graph.add_edge("join_vote", END)
    return graph.compile()

