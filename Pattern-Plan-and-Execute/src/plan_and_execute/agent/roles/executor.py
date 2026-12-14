"""Execute one plan task using a bounded local action loop."""

import json

from plan_and_execute.agent import prompts
from plan_and_execute.agent.runtime.budget import RunBudget
from plan_and_execute.agent.runtime.state import RunState
from plan_and_execute.llm.roles import RoleModels
from plan_and_execute.models import ResearchTask, TaskAction, TaskResult
from plan_and_execute.tools.fetch import SourceError
from plan_and_execute.tools.registry import dispatch
from plan_and_execute.tools.search import SourceAdapter


def execute_task(
    task: ResearchTask,
    state: RunState,
    roles: RoleModels,
    adapter: SourceAdapter,
    budget: RunBudget,
    feedback: str = "",
) -> TaskResult:
    budget.task()
    state.current_task_id = task.task_id
    state.task_statuses[task.task_id] = "running"
    observations: list[dict] = []
    observation: dict
    observations_by_signature: dict[str, dict] = {}
    repeated: dict[str, int] = {}
    state.emit("task_started", task_id=task.task_id, objective=task.objective)
    while True:
        budget.action(task.task_id)
        sources = [source.model_dump() for source in list(state.store.sources.values())[-3:]]
        for source in sources:
            source["text"] = source["text"][:7000]
        action = roles.call(
            "executor",
            TaskAction,
            system=prompts.EXECUTOR,
            context={
                "task": task.model_dump(),
                "feedback": feedback,
                "source_mode": adapter.description(),
                "seed_urls": state.request.seed_urls,
                "dependencies": {key: state.results[key].model_dump() for key in task.depends_on},
                "sources": sources,
                "evidence": [
                    item.model_dump()
                    for item in list(state.store.evidence.values())[-16:]
                    if item.task_id not in state.superseded
                ],
                "observations": observations[-3:],
                "remaining": budget.counts(),
                "actions_left_including_this_turn": (
                    budget.settings.agent_max_actions_per_task - budget.actions[task.task_id] + 1
                ),
                "instruction": "Last action: submit findings or a blocked result.",
            },
            budget=budget,
        )
        if action.kind == "submit":
            assert action.result is not None
            try:
                state.store.validate_result(action.result, task.task_id, state.superseded)
                return action.result
            except ValueError as exc:
                observation = {
                    "submission_error": str(exc),
                    "instruction": "Use real evidence IDs and this task ID.",
                }
                observations.append(observation)
                state.emit("submission_rejected", task_id=task.task_id, reason=str(exc))
                continue
        signature = json.dumps(action.model_dump(), sort_keys=True)
        if signature in observations_by_signature:
            repeated[signature] = repeated.get(signature, 0) + 1
            if repeated[signature] > 1:
                return TaskResult(
                    task_id=task.task_id,
                    status="blocked",
                    summary="Repeated action made no progress.",
                    limitations=["Use existing observations or revise the strategy"],
                )
            observation = {
                **observations_by_signature[signature],
                "warning": "Cached result: submit or change strategy.",
            }
            observations.append(observation)
            state.emit("observation_reused", task_id=task.task_id, action=action.kind)
            continue
        try:
            observation = dispatch(action, task.task_id, adapter, state.store, budget)
            if "source" in observation:
                observation = {
                    **observation,
                    "source": {
                        key: value for key, value in observation["source"].items() if key != "text"
                    },
                }
            state.emit(
                "action",
                task_id=task.task_id,
                kind_name=action.kind,
                arguments=action.model_dump(exclude_none=True),
                result=observation,
            )
        except SourceError as exc:
            observation = {"error": str(exc)}
            state.emit("tool_error", task_id=task.task_id, action=action.kind, error=str(exc))
        observations.append(observation)
        observations_by_signature[signature] = observation
