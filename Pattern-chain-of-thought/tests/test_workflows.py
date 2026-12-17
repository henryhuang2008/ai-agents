import json
from pathlib import Path

from cot_patterns.cli import METHODS, _load, _input_data, _prompt_context, _taxi_executor
from cot_patterns.workflows.registry import build_workflow


ROOT = Path(__file__).resolve().parents[1]


class FakeModel:
    def invoke(self, prompt):
        answer = {
            "match_count": 82,
            "mismatches": [],
            "operations": ["sum_components", "recorded_minus_sum"],
            "lookup": {"lookup_kind": "service_notice", "max_routes": 4, "include_notice": True},
            "claims": [],
            "route_id": "R-RIVER",
            "arrival_time": "2026-06-03T08:45:00-04:00",
        }
        return json.dumps({"answer": answer, "plan": "Use supplied records.", "claims": [], "confidence": "high"})


def test_every_registered_workflow_compiles_and_runs_offline():
    model = FakeModel()
    for case_id, methods in METHODS.items():
        fixture = _load(case_id, "v1")
        for method in methods:
            graph = build_workflow(
                case_id, method, model,
                example="example records" if method == "few-shot-cot" else "",
                executor=_taxi_executor if method == "program-aided" else None,
            )
            result = graph.invoke({
                "case_id": case_id, "method_id": method, "fixture_version": "v1",
                "input_data": _input_data(case_id, fixture),
                "prompt_context": _prompt_context(case_id),
                "limits": {"model_calls": 5, "tool_calls": 4, "tokens": 9000},
                "artifacts": [], "tool_results": [], "calls": 0, "tools": 0,
                "tokens": {"input_tokens": 0, "output_tokens": 0},
            })
            assert result["status"] in ("success", "abstained")
            assert result.get("answer") is not None
            assert result.get("calls", 0) <= 5
