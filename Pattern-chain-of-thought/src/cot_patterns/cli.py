from __future__ import annotations

import argparse
import json
import sys
import time
import uuid
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from . import cases
from .cases import airline, subway, taxi
from .deepseek import MissingAPIKeyError, create_chat_model, require_api_key
from .evaluation import airline as airline_eval
from .evaluation import subway as subway_eval
from .evaluation import taxi as taxi_eval
from .models import (
    AirlineAnswer, AirlineFixture, RunRecord, SubwayAnswer, SubwayFixture,
    TaxiAnswer, TaxiFixture,
)
from .reporting import build_report, write_report
from .workflows.registry import METHODS, build_workflow

ROOT = Path(__file__).resolve().parents[2]
CASE_MODULES = {"taxi": taxi, "subway": subway, "airline": airline}
FIXTURE_MODELS = {"taxi": TaxiFixture, "subway": SubwayFixture, "airline": AirlineFixture}
EVALUATORS = {"taxi": taxi_eval, "subway": subway_eval, "airline": airline_eval}
ANSWER_MODELS = {"taxi": TaxiAnswer, "subway": SubwayAnswer, "airline": AirlineAnswer}
CASE_QUESTIONS = {
    "taxi": "For 100 synthetic trips, how many recorded totals match the sum of components and which differ?",
    "subway": "What is the earliest valid arrival during the simulated closure?",
    "airline": "On which day did the focal cancellation rate diverge most, using shared-airport weighted comparison?",
}


def _paths(case_id: str, fixture_id: str) -> tuple[Path, Path]:
    return (
        ROOT / "mock_data" / case_id / f"{fixture_id}.json",
        ROOT / "generated_outputs" / "references" / case_id / f"{fixture_id}.json",
    )


def _load(case_id: str, fixture_id: str):
    fixture_path, _ = _paths(case_id, fixture_id)
    return FIXTURE_MODELS[case_id].model_validate_json(fixture_path.read_text(encoding="utf-8"))


def _input_data(case_id: str, fixture: Any) -> dict[str, Any]:
    return fixture.model_dump(mode="json")


def _reference_record(case_id: str, fixture_id: str) -> dict[str, Any]:
    fixture = _load(case_id, fixture_id)
    result = CASE_MODULES[case_id].reference(fixture)
    record = {
        "case_id": case_id,
        "fixture_version": fixture.version,
        "question": CASE_QUESTIONS[case_id],
        "answer": result,
    }
    if case_id == "airline":
        record["evidence"] = {
            "notices": [
                {"notice_id": notice.notice_id, "classification": notice.classification}
                for notice in fixture.notices
            ],
            "flight_count_ids": [row.record_id for row in fixture.flight_counts],
        }
    return record


def _build_reference(case_id: str, fixture_id: str) -> Path:
    fixture_path, reference_path = _paths(case_id, fixture_id)
    fixture = _load(case_id, fixture_id)
    result = _reference_record(case_id, fixture_id)
    reference_path.parent.mkdir(parents=True, exist_ok=True)
    reference_path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return reference_path


def _taxi_executor(data: dict[str, Any], plan: Any) -> dict[str, Any]:
    fixture = TaxiFixture.model_validate(data)
    return taxi.reference(fixture)


def _prompt_context(case_id: str) -> str:
    if case_id == "taxi":
        return (
            f"{CASE_QUESTIONS[case_id]} Compute component sum; signed difference is "
            "recorded_total_cents minus sum. Return match_count and all mismatches "
            "as {trip_id, difference_cents}."
        )
    if case_id == "subway":
        return (
            f"{CASE_QUESTIONS[case_id]} Return route_id, arrival_time, "
            "closure_explanation and evidence_ids; do not use a segment during the closure."
        )
    return (
        f"{CASE_QUESTIONS[case_id]} Return daily counts, rates, shared/excluded coverage, "
        "largest absolute gap day(s), and claims with evidence IDs and labels. Compare cancellation "
        "rates over shared airports only; weight comparison rates by focal scheduled departures."
    )


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def run_method(case_id: str, fixture_id: str, method: str) -> Path:
    if method not in METHODS.get(case_id, []):
        raise ValueError(f"Unknown method {method!r} for {case_id}; choose from {', '.join(METHODS.get(case_id, []))}")
    model_config = require_api_key(ROOT)
    model = create_chat_model(ROOT)
    fixture = _load(case_id, fixture_id)
    input_data = _input_data(case_id, fixture)
    tool_data = None
    if case_id == "subway" and method == "react":
        tool_data = input_data
        input_data = {key: value for key, value in input_data.items() if key not in ("closure", "routes")}
    example = ""
    if case_id == "taxi" and method == "few-shot-cot":
        example = (ROOT / "mock_data" / "taxi" / "examples.json").read_text(encoding="utf-8")
    workflow = build_workflow(
        case_id, method, model, example=example,
        executor=_taxi_executor if method == "program-aided" else None,
    )
    state = {
        "case_id": case_id, "method_id": method, "fixture_version": fixture.version,
        "input_data": input_data, "limits": {"model_calls": 5 if method == "self-consistency" else 8,
                                             "tool_calls": 4, "tokens": 45000},
        "prompt_context": _prompt_context(case_id), "artifacts": [], "tool_results": [],
        "calls": 0, "tools": 0, "tokens": {"input_tokens": 0, "output_tokens": 0},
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
        run_id=uuid.uuid4().hex[:12], case_id=case_id, fixture_version=fixture.version,
        method_id=method, model_configuration=model_config, final_answer=answer,
        calculations={key: val for key, val in output.items() if key in ("answer", "plan")},
        tool_results=output.get("tool_results", []),
        intermediate_artifacts=output.get("artifacts", []),
        status=status if status in ("success", "failed", "abstained", "limit_reached", "pending") else "failed",
        error=error, model_calls=output.get("calls", 0), tool_calls=output.get("tools", 0),
        token_usage=output.get("tokens", {}), limits=state["limits"],
        tool_permissions={
            "program-aided": ["local_taxi_calculator"],
            "tree-of-thoughts": ["local_route_branch_validator"],
            "react": ["read_only_subway_timetable", "read_only_service_notice"],
            "chain-of-verification": ["local_fixture_verifier"],
        }.get(method, []),
        elapsed_seconds=elapsed,
    )
    path = ROOT / "generated_outputs" / "runs" / case_id / method / f"{run.run_id}.json"
    _write_json(path, run.model_dump(mode="json"))
    return path


def generate_report(case_id: str, fixture_id: str, run_ids: list[str] | None = None) -> Path:
    _, reference_path = _paths(case_id, fixture_id)
    if not reference_path.exists():
        _build_reference(case_id, fixture_id)
    reference = json.loads(reference_path.read_text(encoding="utf-8"))
    run_root = ROOT / "generated_outputs" / "runs" / case_id
    paths = list(run_root.glob("*/*.json")) if run_root.exists() else []
    runs = [json.loads(path.read_text(encoding="utf-8")) for path in paths]
    if run_ids:
        wanted = set(run_ids)
        runs = [run for run in runs if run["run_id"] in wanted]
        missing = wanted - {run["run_id"] for run in runs}
        if missing:
            raise ValueError(f"Run IDs not found for {case_id}: {', '.join(sorted(missing))}")
    runs = [run for run in runs if run["fixture_version"] == reference["fixture_version"]]
    runs.sort(key=lambda row: row["method_id"])
    scorer = EVALUATORS[case_id].score
    scores = {}
    for run in runs:
        if case_id == "airline":
            scores[run["run_id"]] = scorer(
                reference["answer"], run.get("final_answer"), reference.get("evidence", {})
            )
        else:
            scores[run["run_id"]] = scorer(reference["answer"], run.get("final_answer"))
    content = build_report(case_id, fixture_id, reference, runs, scores)
    report_path = ROOT / "generated_outputs" / "reports" / case_id / f"{case_id}-{fixture_id}-comparison.md"
    write_report(report_path, content)
    return report_path


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="cot-patterns", description="Run local synthetic reasoning-pattern demonstrations.")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("build-reference", "run", "report"):
        sub = commands.add_parser(name)
        sub.add_argument("--case", required=True, choices=sorted(METHODS))
        sub.add_argument("--fixture", default="v1")
        if name == "run":
            sub.add_argument("--method", required=True)
        if name == "report":
            sub.add_argument("--run-id", action="append", default=[])
    return parser


def main(argv: list[str] | None = None) -> int:
    args = make_parser().parse_args(argv)
    try:
        if args.command == "build-reference":
            path = _build_reference(args.case, args.fixture)
            print(f"Reference written: {path.relative_to(ROOT)}")
        elif args.command == "run":
            path = run_method(args.case, args.fixture, args.method)
            print(f"Run record written: {path.relative_to(ROOT)}")
        else:
            path = generate_report(args.case, args.fixture, args.run_id)
            print(f"Report written: {path.relative_to(ROOT)}")
    except MissingAPIKeyError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except (OSError, ValueError, ValidationError, json.JSONDecodeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
