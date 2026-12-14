"""Task validation and semantic assessment; ordinary success does not replan."""

from plan_and_execute.agent import prompts
from plan_and_execute.agent.runtime.budget import RunBudget
from plan_and_execute.agent.runtime.state import RunState
from plan_and_execute.llm.roles import RoleModels
from plan_and_execute.models import ResearchTask, ReviewDecision, TaskResult


def review_task(
    task: ResearchTask, result: TaskResult, state: RunState, roles: RoleModels, budget: RunBudget
) -> ReviewDecision:
    state.store.validate_result(result, task.task_id, state.superseded)
    ids = {eid for finding in result.findings for eid in finding.evidence_ids}
    decision = roles.call(
        "reviewer",
        ReviewDecision,
        system=prompts.REVIEWER,
        context={
            "request": state.request.model_dump(),
            "available_sources": state.source_description,
            "task": task.model_dump(),
            "remaining_plan": state.plan.model_dump() if state.plan else None,
            "result": result.model_dump(),
            "accepted_outputs": state.compact_results(),
            "evidence": [state.store.evidence[key].model_dump() for key in ids],
            "source_metadata": [
                {key: value for key, value in source.model_dump().items() if key != "text"}
                for source in state.store.sources.values()
            ],
            "tool_failures": [
                event
                for event in state.events
                if event["kind"] == "tool_error" and event["task_id"] == task.task_id
            ][-4:],
        },
        budget=budget,
    )
    if decision.decision == "accept" and decision.supersede_task_ids:
        decision = decision.model_copy(
            update={"decision": "replan", "accept_current_result": result.status == "completed"}
        )
    if decision.decision == "accept" and result.status != "completed":
        raise ValueError("Blocked output cannot be accepted")
    if decision.accept_current_result and (
        decision.decision not in {"accept", "replan"} or result.status != "completed"
    ):
        raise ValueError("Only a completed result can be accepted during replanning")
    state.emit("review", task_id=task.task_id, **decision.model_dump())
    return decision
