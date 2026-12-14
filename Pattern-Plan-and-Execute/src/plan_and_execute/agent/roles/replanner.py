"""Validate meaningful revisions and explicitly invalidate dependent work."""

from plan_and_execute.agent import prompts
from plan_and_execute.agent.runtime.budget import RunBudget
from plan_and_execute.agent.runtime.state import RunState
from plan_and_execute.llm.roles import RoleModels
from plan_and_execute.models import ReplanningResult, ReviewDecision, TaskResult


def revise_plan(
    state: RunState,
    decision: ReviewDecision,
    roles: RoleModels,
    budget: RunBudget,
    failed_result: TaskResult | None = None,
):
    assert state.plan is not None
    budget.revise()
    previous = state.plan
    outcome = roles.call(
        "planner",
        ReplanningResult,
        system=prompts.REPLANNER,
        context={
            "request": state.request.model_dump(),
            "plan": previous.model_dump(),
            "review": decision.model_dump(),
            "accepted_outputs": state.compact_results(),
            "failed_or_unaccepted_result": failed_result.model_dump() if failed_result else None,
            "evidence": [item.model_dump() for item in list(state.store.evidence.values())[-16:]],
            "superseded_task_ids": sorted(state.superseded),
        },
        budget=budget,
    )
    candidate = outcome.plan
    if len(candidate.tasks) > budget.settings.agent_max_tasks:
        raise ValueError("Revised plan exceeds task limit")
    if candidate.tasks == previous.tasks:
        raise ValueError("Replanning changed no task")
    if set(candidate.required_deliverables) != set(previous.required_deliverables):
        raise ValueError("Replanning cannot silently drop required deliverables")
    old = {task.task_id: task for task in previous.tasks}
    new = {task.task_id: task for task in candidate.tasks}
    invalidated = set(outcome.supersede_task_ids) | set(decision.supersede_task_ids)
    if not invalidated <= set(old):
        raise ValueError("Cannot supersede an unknown task")
    # Invalidation propagates, including through previously completed analyses.
    changed = True
    while changed:
        before = set(invalidated)
        invalidated.update(
            task.task_id for task in previous.tasks if set(task.depends_on) & invalidated
        )
        changed = before != invalidated
    for task_id, result in state.results.items():
        if result.status == "completed" and new.get(task_id) != old.get(task_id):
            raise ValueError("Completed tasks must remain unchanged in revision history")
    if any(task_id in new and new[task_id] != old[task_id] for task_id in invalidated):
        raise ValueError("Superseded task definitions must remain unchanged")
    for task in candidate.tasks:
        if task.task_id not in invalidated | state.superseded and set(task.depends_on) & (
            invalidated | state.superseded
        ):
            raise ValueError("Active tasks cannot depend on stale outputs")
    state.superseded.update(invalidated)
    state.task_statuses.update({task_id: "superseded" for task_id in state.superseded})
    for task_id in old.keys() - new.keys():
        state.task_statuses[task_id] = "replaced"
    for task_id in new:
        if task_id not in state.superseded and task_id not in state.results:
            state.task_statuses[task_id] = "pending"
    state.historical_results.extend(
        state.results[key].model_dump() for key in invalidated if key in state.results
    )
    state.plan = candidate.model_copy(update={"revision": previous.revision + 1})
    revision = {
        "before": previous.model_dump(),
        "after": state.plan.model_dump(),
        "reason": outcome.reason,
        "superseded_task_ids": sorted(invalidated),
    }
    state.revisions.append(revision)
    state.emit("plan_revised", **revision)
