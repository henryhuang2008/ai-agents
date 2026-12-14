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
from plan_and_execute.models import ResearchPlan, ResearchRequest, ReviewDecision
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
    emitted = 0

    def progress():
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

    def revise_with_feedback(decision, result=None):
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

    try:
        if (
            adapter.mode == "web"
            and not adapter.description()["search_available"]
            and not request.seed_urls
        ):
            state.clarification = "Provide seed URLs or configure Brave Search for live discovery."
            state.terminal_reason = "discovery_unavailable"
        else:
            if initial_plan is not None:
                if len(initial_plan.tasks) > settings.agent_max_tasks or initial_plan.revision != 1:
                    raise ValueError("Invalid seeded plan")
                state.plan = ResearchPlan.model_validate(initial_plan.model_dump())
                state.emit(
                    "plan_seeded",
                    plan=state.plan.model_dump(),
                    notice="Controlled seed or fixed baseline; not a live-generated plan",
                )
            else:
                create_plan(state, roles, adapter, budget)
            if state.plan:
                state.task_statuses.update({task.task_id: "pending" for task in state.plan.tasks})
            progress()
            while state.plan and not state.satisfied() and not state.clarification:
                budget.check()
                ready = state.ready()
                if not ready:
                    revise_with_feedback(
                        ReviewDecision(
                            decision="replan",
                            reason="Unfinished tasks have no runnable dependency path.",
                        ),
                    )
                    progress()
                    continue
                task = ready[0]
                feedback = ""
                while True:
                    result = execute_task(task, state, roles, adapter, budget, feedback)
                    state.attempt_results.append(result)
                    state.task_statuses[task.task_id] = (
                        "blocked" if result.status == "blocked" else "review"
                    )
                    progress()
                    decision = review_task(task, result, state, roles, budget)
                    if decision.decision == "accept":
                        if decision.supersede_task_ids:
                            raise ValueError("Invalidation requires an explicit replan")
                        state.results[task.task_id] = result
                        state.task_statuses[task.task_id] = "completed"
                        state.emit(
                            "task_completed", task_id=task.task_id, result=result.model_dump()
                        )
                        break
                    if decision.decision == "retry":
                        state.task_statuses[task.task_id] = "pending"
                        feedback = decision.reason
                        continue
                    if decision.decision == "replan":
                        if decision.accept_current_result:
                            state.results[task.task_id] = result
                            state.task_statuses[task.task_id] = "completed"
                            state.emit(
                                "task_completed", task_id=task.task_id, result=result.model_dump()
                            )
                        revise_with_feedback(decision, result)
                        break
                    if decision.decision == "clarify":
                        state.clarification = decision.reason
                    state.terminal_reason = decision.reason
                    break
                progress()
                if state.terminal_reason != "running":
                    break
            if state.terminal_reason == "running":
                state.terminal_reason = (
                    "clarification"
                    if state.clarification
                    else "completed"
                    if state.satisfied()
                    else "incomplete"
                )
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
    for task_id, status in state.task_statuses.items():
        if status in {"running", "review"}:
            state.task_statuses[task_id] = (
                "failed" if state.terminal_reason == "invalid_state_or_output" else "blocked"
            )
    state.emit("research_stopped", reason=state.terminal_reason, counts=budget.counts())
    write_brief(state, roles, budget, adapter.description())
    # A failure to write cannot turn the run into a completed brief.
    state.emit("brief_ready", status=state.brief.status if state.brief else "partial")
    try:
        progress()
    except Exception:
        state.emit(
            "progress_output_failed", reason="Progress callback failed; artifacts remain available."
        )
    return state, budget
