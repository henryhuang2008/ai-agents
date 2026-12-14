"""Initial goal decomposition; no application-defined task sequence."""

from plan_and_execute.agent import prompts
from plan_and_execute.agent.runtime.budget import RunBudget
from plan_and_execute.agent.runtime.state import RunState
from plan_and_execute.llm.roles import RoleModels
from plan_and_execute.models import PlanningResult
from plan_and_execute.tools.search import SourceAdapter


def create_plan(state: RunState, roles: RoleModels, adapter: SourceAdapter, budget: RunBudget):
    result = roles.call(
        "planner",
        PlanningResult,
        system=prompts.PLANNER,
        context={
            "request": state.request.model_dump(),
            "sources": adapter.description(),
            "tools": [
                "search_sources(query)",
                "fetch_source(observed_or_seed_url)",
                "extract_exact_excerpt",
                "reason_from_dependency_outputs",
            ],
            "limits": {
                "max_tasks": budget.settings.agent_max_tasks,
                "max_actions_per_task": budget.settings.agent_max_actions_per_task,
            },
        },
        budget=budget,
    )
    if result.clarification:
        state.clarification = result.clarification
        return
    assert result.plan is not None
    if result.plan.revision != 1 or len(result.plan.tasks) > budget.settings.agent_max_tasks:
        raise ValueError("Initial plan revision or task count is invalid")
    state.plan = result.plan
    state.emit("plan_created", plan=result.plan.model_dump())
