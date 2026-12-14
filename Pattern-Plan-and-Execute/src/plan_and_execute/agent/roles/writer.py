"""Produce a cited report, preserving partial status and provenance constraints."""

from plan_and_execute.agent import prompts
from plan_and_execute.agent.runtime.budget import RunBudget
from plan_and_execute.agent.runtime.state import RunState
from plan_and_execute.llm.roles import RoleModels
from plan_and_execute.models import ResearchBrief


def fallback_brief(state: RunState) -> ResearchBrief:
    findings = [
        finding
        for key, result in state.results.items()
        if key not in state.superseded and result.status == "completed"
        for finding in result.findings
    ]
    return ResearchBrief(
        status="clarification" if state.clarification else "partial",
        title="Research brief",
        summary=state.clarification
        or "Research ended before a fully reviewed brief could be produced.",
        findings=findings,
        gaps=[state.terminal_reason],
    )


def write_brief(state: RunState, roles: RoleModels, budget: RunBudget, source_description: dict):
    if state.clarification:
        state.brief = fallback_brief(state)
        return
    status = "complete" if state.satisfied() else "partial"
    outputs = state.compact_results()
    allowed_ids = {
        eid
        for result in outputs.values()
        for finding in result["findings"]
        for eid in finding["evidence_ids"]
    }
    try:
        result = roles.call(
            "writer",
            ResearchBrief,
            system=prompts.WRITER,
            context={
                "request": state.request.model_dump(),
                "status": status,
                "source_mode": source_description,
                "accepted_outputs": outputs,
                "evidence": [state.store.evidence[key].model_dump() for key in allowed_ids],
                "stop_reason": state.terminal_reason,
            },
            budget=budget,
        )
        ids = {eid for finding in result.findings for eid in finding.evidence_ids} | set(
            result.recommendation_evidence_ids
        )
        if not ids <= allowed_ids:
            raise ValueError("Writer used evidence outside accepted task outputs")
        state.store.validate_ids(list(ids), superseded=state.superseded)
        if status == "complete" and not result.findings:
            raise ValueError("Complete brief requires cited findings")
        if result.recommendation and not result.recommendation_evidence_ids:
            raise ValueError("Recommendation requires supporting evidence")
        state.brief = result.model_copy(update={"status": status})
    except Exception:
        state.emit(
            "writer_failed",
            reason="Writer or finalization failed; retained deterministic partial output.",
        )
        state.brief = fallback_brief(state)
