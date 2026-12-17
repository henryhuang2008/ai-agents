from __future__ import annotations

from typing import Any

from ...models import TaxiArithmeticPlan
from ..common.core import build_sequence, make_model_node


def build_program_aided(model: Any, executor):
    plan_node = make_model_node(
        model,
        "Return answer.operations exactly [sum_components, recorded_minus_sum] as the executable arithmetic plan.",
    )

    def execute(state):
        if state.get("status") in ("failed", "limit_reached"):
            return {"status": state["status"], "error": state.get("error")}
        if state.get("tools", 0) >= state.get("limits", {}).get("tool_calls", 4):
            return {"status": "limit_reached", "error": "Tool-call limit reached"}
        try:
            plan = TaxiArithmeticPlan.model_validate({
                "operations": state.get("answer", {}).get("operations", [])
            })
            if plan.operations != ["sum_components", "recorded_minus_sum"]:
                raise ValueError("Arithmetic plan must sum fare components before subtracting from the recorded total")
            result = executor(state["input_data"], plan)
        except Exception as exc:
            return {
                "tools": state.get("tools", 0) + 1,
                "tool_results": state.get("tool_results", []) + [{"tool": "deterministic_case_calculator", "error": str(exc)}],
                "status": "failed",
                "error": f"Tool failure: {exc}",
            }
        return {
            "answer": result,
            "tools": state.get("tools", 0) + 1,
            "tool_results": state.get("tool_results", []) + [{"tool": "deterministic_case_calculator", "result": result}],
            "artifacts": state.get("artifacts", []) + [{"validated_plan_executed": True}],
            "status": "success",
        }
    return build_sequence([("plan", plan_node), ("execute", execute)])

