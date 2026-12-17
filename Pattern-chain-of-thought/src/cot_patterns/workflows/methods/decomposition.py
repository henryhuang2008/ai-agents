from __future__ import annotations

from typing import Any

from ..common.core import build_sequence, make_model_node


def build_decomposition(method: str, model: Any):
    if method == "least-to-most":
        steps = [
            ("identify_fields", "First identify the relevant fields and concise method; do not report the final result yet."),
            ("calculate_rows", "Calculate the requested per-record quantities using the selected fields."),
            ("report", "Report the final answer in the required schema using the prior calculation context."),
        ]
    else:
        steps = [
            ("plan", "Create a short explicit plan defining groups, denominators, coverage and checks."),
            ("calculate", "Calculate from the fixture, preserving intermediate numerical results."),
            ("answer", "Report the final answer in the required schema and use the prior plan/calculation."),
        ]
    return build_sequence([(name, make_model_node(model, directive)) for name, directive in steps])

