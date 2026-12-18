from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..evaluation import airline as airline_eval
from ..evaluation import subway as subway_eval
from ..evaluation import taxi as taxi_eval
from ..infrastructure.paths import PROJECT_ROOT
from .references import build_reference, paths


EVALUATORS = {
    "taxi": taxi_eval,
    "subway": subway_eval,
    "airline": airline_eval,
}


def build_report(case_id: str, fixture_version: str, reference: dict[str, Any],
                 runs: list[dict[str, Any]], scores: dict[str, dict[str, Any]]) -> str:
    lines = [
        f"# Synthetic {case_id.title()} comparison — {fixture_version}",
        "",
        "> Demonstration on one frozen synthetic sample; this is not evidence that a method is generally superior.",
        "",
        f"**Case definition:** `docs/PLAN.md` · **Mock data:** `mock_data/{case_id}/{fixture_version}.json`",
        f"**Reference:** `generated_outputs/references/{case_id}/{fixture_version}.json`",
        f"**Question:** {reference.get('question', 'See the case definition.')}",
        "",
        "## Deterministic reference",
        "",
        "```json",
        json.dumps(reference.get("answer", reference), indent=2, ensure_ascii=False),
        "```",
        "",
        "## Method results",
        "",
        f"Run outcomes: **{sum(run.get('status') == 'success' for run in runs)} success**, "
        f"**{sum(run.get('status') == 'failed' for run in runs)} failed**, "
        f"**{sum(run.get('status') == 'abstained' for run in runs)} abstained**, "
        f"**{sum(run.get('status') == 'limit_reached' for run in runs)} limit reached**.",
        "",
        "| Method | Status | Calls | Tools | Tokens (in/out) | Seconds | Score |",
        "|---|---:|---:|---:|---:|---:|---|",
    ]
    if not runs:
        lines += [
            "",
            "No matching live run records are present yet. Run one or more methods to populate this comparison; "
            "the reference above was generated locally without credentials.",
        ]
    for run in runs:
        usage = run.get("token_usage", {})
        score = scores.get(run["run_id"], {})
        lines.append(
            f"| {run['method_id']} | {run['status']} | {run['model_calls']} | {run['tool_calls']} | "
            f"{usage.get('input_tokens', 0)}/{usage.get('output_tokens', 0)} | "
            f"{run.get('elapsed_seconds', 0):.2f} | `{json.dumps(score, ensure_ascii=False)}` |"
        )
    for run in runs:
        lines += [
            "",
            f"### {run['method_id']} (`{run['run_id']}`)",
            "",
            f"Model configuration: `{json.dumps(run.get('model_configuration', {}), ensure_ascii=False)}`",
            "",
            "Final answer:",
            "",
            "```json",
            json.dumps(run.get("final_answer"), indent=2, ensure_ascii=False),
            "```",
        ]
        if run.get("error"):
            lines += ["", f"Run error: {run['error']}"]
        if run.get("intermediate_artifacts"):
            lines += ["", "Representative plans/calculations:", "", "```json",
                      json.dumps(run["intermediate_artifacts"], indent=2, ensure_ascii=False), "```"]
        if run.get("tool_results"):
            lines += ["", "Auditable tool evidence:", "", "```json",
                      json.dumps(run["tool_results"], indent=2, ensure_ascii=False), "```"]
    lines += [
        "",
        "Rerunning a model can produce different answers even with the same frozen fixture. "
        "Reference calculations are deterministic and require no API credentials.",
        "",
    ]
    if case_id == "taxi":
        mismatch_count = len(reference.get("answer", reference).get("mismatches", []))
        lines += [
            f"Reference mismatch rows: **{mismatch_count}**. "
            + ("No row-level mismatch denominator is needed; an empty expected and actual list scores exactly."
               if mismatch_count == 0 else
               "Row accuracy is reported by the exact ID/sign comparison and missing/extra ID lists."),
            "",
        ]
    return "\n".join(lines)


def write_report(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def generate_report(
    case_id: str,
    fixture_id: str,
    run_ids: list[str] | None = None,
) -> Path:
    _, reference_path = paths(case_id, fixture_id)
    if not reference_path.exists():
        build_reference(case_id, fixture_id)
    reference = json.loads(
        reference_path.read_text(encoding="utf-8")
    )

    run_root = PROJECT_ROOT / "generated_outputs" / "runs" / case_id
    run_paths = list(run_root.glob("*/*.json")) if run_root.exists() else []
    runs = [
        json.loads(path.read_text(encoding="utf-8"))
        for path in run_paths
    ]
    if run_ids:
        wanted = set(run_ids)
        runs = [run for run in runs if run["run_id"] in wanted]
        missing = wanted - {run["run_id"] for run in runs}
        if missing:
            raise ValueError(
                f"Run IDs not found for {case_id}: {', '.join(sorted(missing))}"
            )

    runs = [
        run
        for run in runs
        if run["fixture_version"] == reference["fixture_version"]
    ]
    runs.sort(key=lambda row: row["method_id"])
    scorer = EVALUATORS[case_id].score
    scores = {}
    for run in runs:
        if case_id == "airline":
            scores[run["run_id"]] = scorer(
                reference["answer"],
                run.get("final_answer"),
                reference.get("evidence", {}),
            )
        else:
            scores[run["run_id"]] = scorer(
                reference["answer"],
                run.get("final_answer"),
            )

    content = build_report(case_id, fixture_id, reference, runs, scores)
    report_path = (
        PROJECT_ROOT
        / "generated_outputs"
        / "reports"
        / case_id
        / f"{case_id}-{fixture_id}-comparison.md"
    )
    write_report(report_path, content)
    return report_path
