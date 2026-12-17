from __future__ import annotations

from typing import Any

from ..common.core import build_sequence, make_model_node


def build_prompting(method: str, model: Any, example: str = ""):
    directives = {
        "direct": "Give the answer directly, with no intermediate plan.",
        "zero-shot-cot": "Give a concise calculation plan, then the requested answer.",
        "few-shot-cot": "Follow the separate worked example's output shape; independently calculate the evaluation data.",
    }
    return build_sequence([("answer", make_model_node(model, directives[method], example))])

