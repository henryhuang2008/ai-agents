from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from ..infrastructure.deepseek import create_chat_model, require_api_key
from ..models import (
    AirlineAnswer,
    RunRecord,
    SubwayAnswer,
    TaxiAnswer,
)
from ..infrastructure.paths import PROJECT_ROOT
from .references import (
    input_data,
    load_fixture,
    prompt_context,
    taxi_executor,
)
from ..workflows.registry import METHODS, build_workflow


ANSWER_MODELS = {
    "taxi": TaxiAnswer,
    "subway": SubwayAnswer,
    "airline": AirlineAnswer,
}
TOOL_PERMISSIONS = {
    "program-aided": ["local_taxi_calculator"],
    "tree-of-thoughts": ["local_route_branch_validator"],
    "react": ["read_only_subway_timetable", "read_only_service_notice"],
    "chain-of-verification": ["local_fixture_verifier"],
}


def prepare_workflow_input(
    case_id: str,
    method: str,
    fixture: Any,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    data = input_data(case_id, fixture)
    tool_data = None
    if case_id == "subway" and method == "react":
        tool_data = data
        data = {
            key: value
            for key, value in data.items()
            if key not in ("closure", "routes")
        }
    return data, tool_data


def load_few_shot_example(case_id: str, method: str) -> str:
    if case_id == "taxi" and method == "few-shot-cot":
        return (
            PROJECT_ROOT
            / "mock_data"
            / "taxi"
            / "examples.json"
        ).read_text(encoding="utf-8")
    return ""


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def run_method(case_id: str, fixture_id: str, method: str) -> Path:
    if method not in METHODS.get(case_id, []):
        raise ValueError(
            f"Unknown method {method!r} for {case_id}; "
            f"choose from {', '.join(METHODS.get(case_id, []))}"
        )

    model_config = require_api_key(PROJECT_ROOT)
    model = create_chat_model(PROJECT_ROOT)
    fixture = load_fixture(case_id, fixture_id)
    data, tool_data = prepare_workflow_input(case_id, method, fixture)
    example = load_few_shot_example(case_id, method)
    workflow = build_workflow(
        case_id,
        method,
        model,
        example=example,
        executor=taxi_executor if method == "program-aided" else None,
    )
    state = {
        "case_id": case_id,
        "method_id": method,
        "fixture_version": fixture.version,
        "input_data": data,
        "limits": {
            "model_calls": 5 if method == "self-consistency" else 8,
            "tool_calls": 4,
            "tokens": 45000,
        },
        "prompt_context": prompt_context(case_id),
        "artifacts": [],
        "tool_results": [],
        "calls": 0,
        "tools": 0,
        "tokens": {"input_tokens": 0, "output_tokens": 0},
    }
    if tool_data is not None:
        state["tool_data"] = tool_data

    started = time.perf_counter()
    try:
        output = workflow.invoke(state)
        status = output.get("status", "success")
        answer = output.get("answer")
        error = output.get("error")
    except Exception as exc:
        output = state
        status, answer, error = "failed", None, str(exc)

    if answer is not None and status in ("success", "abstained"):
        try:
            answer = ANSWER_MODELS[case_id].model_validate(answer).model_dump(mode="json")
        except ValidationError as exc:
            status, error = "failed", f"Invalid {case_id} answer: {exc}"
            output.setdefault("artifacts", []).append({
                "validation_error": str(exc),
                "invalid_answer": answer,
            })

    elapsed = time.perf_counter() - started
    run = RunRecord(
        run_id=uuid.uuid4().hex[:12],
        case_id=case_id,
        fixture_version=fixture.version,
        method_id=method,
        model_configuration=model_config,
        final_answer=answer,
        calculations={
            key: val
            for key, val in output.items()
            if key in ("answer", "plan")
        },
        tool_results=output.get("tool_results", []),
        intermediate_artifacts=output.get("artifacts", []),
        status=(
            status
            if status in ("success", "failed", "abstained", "limit_reached", "pending")
            else "failed"
        ),
        error=error,
        model_calls=output.get("calls", 0),
        tool_calls=output.get("tools", 0),
        token_usage=output.get("tokens", {}),
        limits=state["limits"],
        tool_permissions=TOOL_PERMISSIONS.get(method, []),
        elapsed_seconds=elapsed,
    )
    path = (
        PROJECT_ROOT
        / "generated_outputs"
        / "runs"
        / case_id
        / method
        / f"{run.run_id}.json"
    )
    write_json(path, run.model_dump(mode="json"))
    return path
