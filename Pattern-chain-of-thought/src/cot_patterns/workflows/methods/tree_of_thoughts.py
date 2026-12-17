from __future__ import annotations

from typing import Any

from ...cases.subway import route_is_valid
from ...models import SubwayFixture
from ..common.core import build_sequence, make_model_node


def build_tree_of_thoughts(model: Any):
    def check_branches(state):
        if state.get("status") in ("failed", "limit_reached"):
            return {"status": state["status"], "error": state.get("error")}
        if state.get("tools", 0) >= state.get("limits", {}).get("tool_calls", 4):
            return {"status": "limit_reached", "error": "Tool-call limit reached"}
        fixture = SubwayFixture.model_validate(state["input_data"])
        data = fixture.model_dump(mode="json")
        results = [
            {
                "route_id": route["route_id"],
                "valid": route_is_valid(
                    route, data["closure"], fixture.minimum_transfer_minutes,
                    fixture.origin, fixture.destination, fixture.departure_time,
                ),
                "arrival_time": route["arrival_time"],
                "evidence_ids": route["evidence_ids"],
            }
            for route in data["routes"]
        ]
        result = {"branches": results, "closure_notice_id": data["closure"]["notice_id"]}
        return {
            "tools": state.get("tools", 0) + 1,
            "tool_results": state.get("tool_results", []) + [{"tool": "route_branch_validator", "result": result}],
            "artifacts": state.get("artifacts", []) + [{"route_branches": results}],
        }

    return build_sequence([
        ("branch", make_model_node(model, "Generate candidate route branches, noting the timetable record and closure validity for each.")),
        ("check", check_branches),
        ("score_select", make_model_node(model, "Use the checked route branches to select earliest valid arrival; accept tied routes and cite timetable/notice IDs.")),
    ])
