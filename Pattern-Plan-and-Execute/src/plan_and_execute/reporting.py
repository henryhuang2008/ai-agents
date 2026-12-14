"""Human-readable progress and auditable Markdown/JSON output."""

import json
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from plan_and_execute.agent.runtime.budget import RunBudget
from plan_and_execute.agent.runtime.state import RunState
from plan_and_execute.llm.roles import RoleModels


def print_progress(event: dict):
    kind = event["kind"]
    if kind in {"plan_created", "plan_seeded"}:
        print("Initial plan:", flush=True)
        for task in event["plan"]["tasks"]:
            print(f"  {task['task_id']}: {task['objective']}", flush=True)
    elif kind == "task_started":
        print(f"Starting {event['task_id']}: {event['objective']}", flush=True)
    elif kind == "task_completed":
        print(f"Completed {event['task_id']}", flush=True)
    elif kind == "plan_revised":
        print(f"Plan revised: {event['reason']}", flush=True)
    elif kind == "research_stopped":
        print(f"Research stopped: {event['reason']}", flush=True)


def render_brief(state: RunState, source_description: dict) -> str:
    brief = state.brief
    if brief is None:
        raise ValueError("Brief was not finalized")
    lines = [
        f"# {brief.title}",
        "",
        f"Status: **{brief.status}**",
        "",
        f"Source mode: {source_description.get('mode')}. {source_description.get('notice', '')}",
        "",
        brief.summary,
        "",
        "## Findings",
        "",
    ]
    for finding in brief.findings:
        citations = " ".join(f"[^{eid}]" for eid in finding.evidence_ids)
        lines.append(f"- {finding.text} {citations}")
    if brief.recommendation:
        lines.extend(
            [
                "",
                "## Recommendation",
                "",
                brief.recommendation
                + " "
                + " ".join(f"[^{eid}]" for eid in brief.recommendation_evidence_ids),
            ]
        )
    for title, items in (("Assumptions", brief.assumptions), ("Gaps and limitations", brief.gaps)):
        if items:
            lines.extend(["", f"## {title}", "", *[f"- {item}" for item in items]])
    lines.extend(["", "## Sources and cited excerpts", ""])
    ids = {eid for finding in brief.findings for eid in finding.evidence_ids} | set(
        brief.recommendation_evidence_ids
    )
    for eid in sorted(ids):
        evidence = state.store.evidence[eid]
        source = state.store.sources[evidence.source_id]
        excerpt = " ".join(evidence.excerpt.splitlines())
        lines.append(
            f"[^{eid}]: {source.title} — <{source.url}>. "
            f"Published: {source.published_at or 'unknown'}; retrieved: {source.retrieved_at}. "
            f"Exact excerpt: “{excerpt}” (characters {evidence.start}–{evidence.end})."
        )
    return "\n".join(lines) + "\n"


def write_artifacts(
    state: RunState,
    budget: RunBudget,
    roles: RoleModels,
    source_description: dict,
    output_root: Path,
) -> Path:
    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:8]
    directory = output_root / run_id
    directory.mkdir(parents=True, exist_ok=False)
    manifest = {
        "run_id": run_id,
        "request": state.request.model_dump(),
        "source_mode": source_description,
        "plan": state.plan.model_dump() if state.plan else None,
        "plan_history": state.revisions,
        "task_results": {key: value.model_dump() for key, value in state.results.items()},
        "superseded_task_ids": sorted(state.superseded),
        "task_statuses": state.task_statuses,
        "task_attempt_outputs": [result.model_dump() for result in state.attempt_results],
        "historical_results": state.historical_results,
        "sources": {key: value.model_dump() for key, value in state.store.sources.items()},
        "evidence": {key: value.model_dump() for key, value in state.store.evidence.items()},
        "roles": roles.assignments(),
        "counts": budget.counts(),
        "model_usage": roles.usage(),
        "limits": {
            name: getattr(budget.settings, name)
            for name in type(budget.settings).model_fields
            if name.startswith("agent_")
        },
        "terminal_reason": state.terminal_reason,
        "brief": state.brief.model_dump() if state.brief else None,
    }
    # Write the audit record first so a Markdown rendering failure cannot erase it.
    (directory / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (directory / "events.jsonl").write_text(
        "".join(json.dumps(event, ensure_ascii=False) + "\n" for event in state.events),
        encoding="utf-8",
    )
    try:
        markdown = render_brief(state, source_description)
    except Exception:
        markdown = (
            "# Partial research report\n\nRendering failed. "
            "See manifest.json for retained evidence and termination details.\n"
        )
    (directory / "brief.md").write_text(markdown, encoding="utf-8")
    return directory
