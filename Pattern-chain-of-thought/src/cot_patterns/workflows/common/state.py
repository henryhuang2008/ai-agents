from __future__ import annotations

from typing import Any, TypedDict


class WorkflowState(TypedDict, total=False):
    case_id: str
    method_id: str
    fixture_version: str
    input_data: dict[str, Any]
    tool_data: dict[str, Any]
    limits: dict[str, int]
    artifacts: list[dict[str, Any]]
    tool_results: list[dict[str, Any]]
    prompt_context: str
    answer: dict[str, Any]
    calls: int
    tools: int
    tokens: dict[str, int]
    status: str
    error: str
    sample_1: dict[str, Any]
    sample_2: dict[str, Any]
    sample_3: dict[str, Any]
    sample_4: dict[str, Any]
    sample_5: dict[str, Any]

