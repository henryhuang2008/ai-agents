"""Plan once, execute plan-derived tasks, and revise only when findings require it."""

from collections.abc import Callable

from plan_and_execute.agent.roles.executor import execute_task
from plan_and_execute.agent.roles.planner import create_plan
from plan_and_execute.agent.roles.replanner import revise_plan
from plan_and_execute.agent.roles.reviewer import review_task
from plan_and_execute.agent.roles.writer import write_brief
from plan_and_execute.agent.runtime.budget import BudgetExceeded, RunBudget
from plan_and_execute.agent.runtime.state import RunState
from plan_and_execute.config import Settings
from plan_and_execute.llm.gateway import GatewayError
from plan_and_execute.llm.roles import RoleModels
from plan_and_execute.models import (
    ResearchPlan,
    ResearchRequest,
    ResearchTask,
    ReviewDecision,
    TaskResult,
)
from plan_and_execute.tools.search import SourceAdapter


def run_research(
    request: ResearchRequest,
    roles: RoleModels,
    adapter: SourceAdapter,
    settings: Settings,
    *,
    budget: RunBudget | None = None,
    on_event: Callable[[dict], None] | None = None,
    initial_plan: ResearchPlan | None = None,
) -> tuple[RunState, RunBudget]:
    budget = budget if budget is not None else RunBudget(settings)
    state = RunState(request, source_description=adapter.description())
    state.store.allowed_urls.update(request.seed_urls)
    state.store.allowed_urls.update(
        item["url"] for item in state.source_description.get("catalog", [])
    )
    progress = _progress_reporter(state, on_event)

    try:
        _prepare_plan(state, roles, adapter, settings, budget, initial_plan)
        progress()
        while state.plan and not state.clarification and not state.satisfied():
            budget.check()
            ready = state.ready()
            if ready:
                _run_task(ready[0], state, roles, adapter, budget, progress)
            else:
                _revise_with_feedback(
                    state,
                    ReviewDecision(
                        decision="replan",
                        reason="Unfinished tasks have no runnable dependency path.",
                    ),
                    roles,
                    budget,
                )
            progress()
            if state.terminal_reason != "running":
                break

        if state.terminal_reason == "running":
            if state.clarification:
                state.terminal_reason = "clarification"
            elif state.satisfied():
                state.terminal_reason = "completed"
            else:
                state.terminal_reason = "incomplete"
    except BudgetExceeded as exc:
        state.terminal_reason = str(exc)
    except GatewayError:
        state.terminal_reason = "model_request_failed"
    except KeyboardInterrupt:
        state.terminal_reason = "interrupted"
    except Exception as exc:
        state.emit(
            "run_error",
            error_type=type(exc).__name__,
            reason=str(exc)[:200]
            if type(exc) is ValueError
            else "Invalid state or structured output",
        )
        state.terminal_reason = "invalid_state_or_output"

    _finish_run(state, roles, adapter, budget, progress)
    return state, budget


def _prepare_plan(
    state: RunState,
    roles: RoleModels,
    adapter: SourceAdapter,
    settings: Settings,
    budget: RunBudget,
    initial_plan: ResearchPlan | None,
) -> None:
    if (
        adapter.mode == "web"
        and not adapter.description()["search_available"]
        and not state.request.seed_urls
    ):
        state.clarification = "Provide seed URLs or configure Brave Search for live discovery."
        state.terminal_reason = "discovery_unavailable"
        return

    if initial_plan is None:
        create_plan(state, roles, adapter, budget)
    else:
        if len(initial_plan.tasks) > settings.agent_max_tasks or initial_plan.revision != 1:
            raise ValueError("Invalid seeded plan")
        state.plan = ResearchPlan.model_validate(initial_plan.model_dump())
        state.emit(
            "plan_seeded",
            plan=state.plan.model_dump(),
            notice="Controlled seed or fixed baseline; not a live-generated plan",
        )

    if state.plan:
        state.task_statuses.update({task.task_id: "pending" for task in state.plan.tasks})


def _run_task(
    task: ResearchTask,
    state: RunState,
    roles: RoleModels,
    adapter: SourceAdapter,
    budget: RunBudget,
    progress: Callable[[], None],
) -> None:
    feedback = ""
    while True:
        result = execute_task(task, state, roles, adapter, budget, feedback)
        state.attempt_results.append(result)
        state.task_statuses[task.task_id] = "blocked" if result.status == "blocked" else "review"
        progress()
        decision = review_task(task, result, state, roles, budget)

        if decision.decision == "retry":
            state.task_statuses[task.task_id] = "pending"
            feedback = decision.reason
            continue
        if decision.decision == "accept":
            if decision.supersede_task_ids:
                raise ValueError("Invalidation requires an explicit replan")
            _accept_result(state, result)
            return
        if decision.decision == "replan":
            if decision.accept_current_result:
                _accept_result(state, result)
            _revise_with_feedback(state, decision, roles, budget, result)
            return

        if decision.decision == "clarify":
            state.clarification = decision.reason
        state.terminal_reason = decision.reason
        return


def _accept_result(state: RunState, result: TaskResult) -> None:
    state.results[result.task_id] = result
    state.task_statuses[result.task_id] = "completed"
    state.emit("task_completed", task_id=result.task_id, result=result.model_dump())


def _revise_with_feedback(
    state: RunState,
    decision: ReviewDecision,
    roles: RoleModels,
    budget: RunBudget,
    result: TaskResult | None = None,
) -> None:
    for attempt in range(2):
        try:
            revise_plan(state, decision, roles, budget, result)
            return
        except ValueError as exc:
            reason = str(exc) if type(exc) is ValueError else "Invalid revised plan structure"
            state.emit("revision_rejected", reason=reason)
            if attempt:
                raise
            decision = decision.model_copy(
                update={"reason": decision.reason + "; rejected revision: " + reason}
            )


def _progress_reporter(
    state: RunState, on_event: Callable[[dict], None] | None
) -> Callable[[], None]:
    emitted = 0

    def progress() -> None:
        nonlocal emitted
        for event in state.events[emitted:]:
            if on_event:
                try:
                    on_event(event)
                except Exception:
                    state.emit(
                        "progress_output_failed",
                        reason="Progress callback failed; research state retained.",
                    )
        emitted = len(state.events)

    return progress


def _finish_run(
    state: RunState,
    roles: RoleModels,
    adapter: SourceAdapter,
    budget: RunBudget,
    progress: Callable[[], None],
) -> None:
    for task_id, status in state.task_statuses.items():
        if status in {"running", "review"}:
            state.task_statuses[task_id] = (
                "failed" if state.terminal_reason == "invalid_state_or_output" else "blocked"
            )
    state.emit("research_stopped", reason=state.terminal_reason, counts=budget.counts())
    write_brief(state, roles, budget, adapter.description())
    state.emit("brief_ready", status=state.brief.status if state.brief else "partial")
    try:
        progress()
    except Exception:
        state.emit(
            "progress_output_failed", reason="Progress callback failed; artifacts remain available."
        )
