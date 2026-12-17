from __future__ import annotations

from typing import Any

from .methods.decomposition import build_decomposition
from .methods.program_aided import build_program_aided
from .methods.prompting import build_prompting
from .methods.react import build_react
from .methods.self_consistency import build_self_consistency
from .methods.tree_of_thoughts import build_tree_of_thoughts
from .methods.verification import build_verification


METHODS = {
    "taxi": ["direct", "zero-shot-cot", "few-shot-cot", "least-to-most", "program-aided", "self-consistency"],
    "subway": ["direct", "tree-of-thoughts", "react"],
    "airline": ["direct", "plan-and-solve", "chain-of-verification"],
}


def build_workflow(case_id: str, method: str, model: Any, example: str = "", executor=None):
    if method not in METHODS.get(case_id, []):
        raise ValueError(f"Unknown method {method!r} for case {case_id!r}")
    if method in ("direct", "zero-shot-cot", "few-shot-cot"):
        return build_prompting(method, model, example)
    if method in ("least-to-most", "plan-and-solve"):
        return build_decomposition(method, model)
    if method == "program-aided":
        return build_program_aided(model, executor)
    if method == "self-consistency":
        return build_self_consistency(model)
    if method == "tree-of-thoughts":
        return build_tree_of_thoughts(model)
    if method == "react":
        return build_react(model)
    if method == "chain-of-verification":
        return build_verification(model)
    raise ValueError(f"No workflow registered for {method}")
