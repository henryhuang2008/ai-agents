from __future__ import annotations

from typing import Any

from ...cases.airline import reference as airline_reference
from ...models import AirlineFixture
from ..common.core import build_sequence, make_model_node


def build_verification(model: Any):
    def check_fixture_records(state):
        if state.get("status") in ("failed", "limit_reached"):
            return {"status": state["status"], "error": state.get("error")}
        if state.get("tools", 0) >= state.get("limits", {}).get("tool_calls", 4):
            return {"status": "limit_reached", "error": "Tool-call limit reached"}
        fixture = AirlineFixture.model_validate(state["input_data"])
        ref = airline_reference(fixture)
        valid_ids = {row.notice_id for row in fixture.notices}
        valid_ids.update(row.record_id for row in fixture.flight_counts)
        claim_checks = []
        for claim in state.get("answer", {}).get("claims", []):
            ids = claim.get("evidence_ids", [])
            claim_checks.append({
                "claim": claim.get("claim", ""),
                "evidence_ids": ids,
                "all_evidence_ids_exist": bool(ids) and all(item in valid_ids for item in ids),
                "source_classification": claim.get("label", "unresolved"),
            })
        result = {
            "numerical_reference": ref,
            "valid_record_ids": sorted(valid_ids),
            "claim_checks": claim_checks,
        }
        return {
            "tool_results": state.get("tool_results", []) + [{"tool": "fixture_verifier", "result": result}],
            "tools": state.get("tools", 0) + 1,
            "artifacts": state.get("artifacts", []) + [{"verification_checks": result}],
        }
    nodes = [
        ("draft", make_model_node(model, "Draft the numerical answer and claims, clearly separating data from explanation.")),
        ("checks", make_model_node(model, "Generate concise factual verification questions for each material claim and identify fixture records to check.")),
        ("check_records", check_fixture_records),
        ("revise", make_model_node(model, "Revise the answer using only verified calculations and supported claims; preserve unresolved uncertainty.")),
    ]
    return build_sequence(nodes)
