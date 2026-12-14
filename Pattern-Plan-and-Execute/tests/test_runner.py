import pytest
from conftest import TLS_EXCERPT, TLS_URL, plan, research_responses, submit, task, writer

from plan_and_execute.agent.roles.replanner import revise_plan
from plan_and_execute.agent.runner import run_research
from plan_and_execute.agent.runtime.budget import BudgetExceeded, RunBudget
from plan_and_execute.agent.runtime.state import RunState
from plan_and_execute.config import Settings
from plan_and_execute.models import Finding, ResearchRequest, ReviewDecision, TaskResult

REQUEST = ResearchRequest(goal="Explain TLS scope and limitations")


def test_initial_plan_controls_multiaction_and_tool_free_tasks(settings, sources, scripted):
    research_plan = plan(task("research", deliverable="facts"), task("compare", deps=["research"]))
    responses = research_responses(research_plan)
    responses[-1:-1] = [
        submit,
        {"decision": "accept", "reason": "Comparison supported by dependency output"},
    ]
    roles, model = scripted(responses)
    state, budget = run_research(REQUEST, roles, sources, settings)
    assert state.brief.status == "complete"
    assert list(state.results) == ["research", "compare"]
    assert budget.tool_calls == 2 and budget.revisions == 0
    assert sum(call["schema"] == "PlanningResult" for call in model.calls) == 1
    assert (
        sum(event["kind"] == "action" and event["task_id"] == "compare" for event in state.events)
        == 0
    )
    assert budget.actions == {"research": 4, "compare": 1}


@pytest.mark.parametrize("task_id", ["verify-tls", "audit-credentials"])
def test_changing_plan_changes_dispatched_work(settings, sources, scripted, task_id):
    roles, _ = scripted(research_responses(plan(task(task_id))))
    state, _ = run_research(REQUEST, roles, sources, settings)
    assert list(state.results) == [task_id]
    assert [event["task_id"] for event in state.events if event["kind"] == "task_started"] == [
        task_id
    ]


def test_material_gap_replaces_pending_task_preserving_completed(settings, sources, scripted):
    original = plan(task("read", deliverable="facts"), task("gap", deps=["read"]))
    revised = plan(original.tasks[0], task("replacement", deps=["read"]))
    responses = research_responses(original)[:-1] + [
        {
            "kind": "submit",
            "result": {
                "task_id": "gap",
                "status": "blocked",
                "summary": "A required premise is contradicted.",
                "limitations": ["Need verification"],
            },
        },
        {"decision": "replan", "reason": "Verify the new research gap"},
        {"plan": revised.model_dump(), "reason": "Replace blocked pending work with verification"},
        submit,
        {"decision": "accept", "reason": "Verified using accepted evidence"},
        writer,
    ]
    roles, _ = scripted(responses)
    state, budget = run_research(REQUEST, roles, sources, settings)
    assert state.brief.status == "complete"
    assert budget.revisions == 1
    assert state.plan.tasks[0] == original.tasks[0]
    assert list(state.results) == ["read", "replacement"]
    assert state.revisions[0]["before"]["tasks"][1]["task_id"] == "gap"


def test_supersession_cascades_and_blocks_stale_evidence(settings, sources, scripted):
    state = RunState(REQUEST, plan=plan(task("a", deliverable="facts"), task("b", deps=["a"])))
    source = state.store.register(TLS_URL, sources.fetch(TLS_URL, RunBudget(settings)), "fixture")
    evidence = state.store.extract("a", source.source_id, TLS_EXCERPT)
    for task_id in ("a", "b"):
        state.results[task_id] = TaskResult(
            task_id=task_id,
            status="completed",
            summary="old finding",
            findings=[Finding(text=TLS_EXCERPT, evidence_ids=[evidence.evidence_id])],
        )
    candidate = plan(*state.plan.tasks, task("replacement"))
    roles, _ = scripted(
        [
            {
                "plan": candidate.model_dump(),
                "reason": "Earlier premise invalidated",
                "supersede_task_ids": ["a"],
            }
        ]
    )
    revise_plan(
        state, ReviewDecision(decision="replan", reason="Contradiction"), roles, RunBudget(settings)
    )
    assert state.superseded == {"a", "b"}
    assert [item.task_id for item in state.ready()] == ["replacement"]
    with pytest.raises(ValueError, match="Superseded"):
        state.store.validate_ids([evidence.evidence_id], superseded=state.superseded)


def test_unchanged_replan_stops(settings, scripted):
    state = RunState(REQUEST, plan=plan())
    roles, _ = scripted([{"plan": state.plan.model_dump(), "reason": "No change"}])
    with pytest.raises(ValueError, match="changed no task"):
        revise_plan(
            state, ReviewDecision(decision="replan", reason="Gap"), roles, RunBudget(settings)
        )


@pytest.mark.parametrize(
    "limit,value,reason",
    [
        ("agent_max_tool_calls", 1, "tool_call_limit"),
        ("agent_max_actions_per_task", 2, "task_action_limit"),
        ("agent_max_model_calls", 3, "model_call_limit"),
    ],
)
def test_execution_limits_keep_partial_state(settings, sources, scripted, limit, value, reason):
    settings = Settings(_env_file=None, **{**settings.model_dump(), limit: value})
    roles, _ = scripted(research_responses())
    state, budget = run_research(REQUEST, roles, sources, settings)
    assert state.terminal_reason == reason
    assert state.brief.status == "partial"
    assert budget.tool_calls <= settings.agent_max_tool_calls
    assert budget.model_calls <= settings.agent_max_model_calls


@pytest.mark.parametrize(
    "method,limit", [("task", "agent_max_tasks"), ("revise", "agent_max_plan_revisions")]
)
def test_task_and_revision_admission(settings, method, limit):
    configured = Settings(_env_file=None, **{**settings.model_dump(), limit: 1})
    budget = RunBudget(configured)
    getattr(budget, method)()
    with pytest.raises(BudgetExceeded):
        getattr(budget, method)()


def test_runtime_budget_and_writer_reserve(settings):
    now = [0.0]
    budget = RunBudget(settings, clock=lambda: now[0])
    now[0] = 295
    with pytest.raises(BudgetExceeded, match="runtime"):
        budget.check()
    budget.model("writer")
    now[0] = 301
    with pytest.raises(BudgetExceeded):
        budget.model("writer")


def test_repeated_action_becomes_blocked_not_infinite(settings, sources, scripted):
    roles, _ = scripted(
        [
            {"plan": plan().model_dump()},
            *[{"kind": "search", "query": "TLS"}] * 3,
            {"decision": "stop", "reason": "Repeated action"},
            writer,
        ]
    )
    state, budget = run_research(REQUEST, roles, sources, settings)
    assert budget.tool_calls == 1
    assert state.brief.status == "partial"


def test_missing_discovery_asks_for_seeds_without_model_calls(settings, scripted):
    from plan_and_execute.tools.search import WebSources

    roles, model = scripted([])
    adapter = WebSources()
    state, budget = run_research(REQUEST, roles, adapter, settings)
    adapter.close()
    assert state.brief.status == "clarification"
    assert not model.calls and budget.model_calls == 0


def test_wrong_task_submission_stops_safely(settings, sources, scripted):
    roles, _ = scripted(
        [
            {"plan": plan().model_dump()},
            {
                "kind": "submit",
                "result": {"task_id": "other", "status": "blocked", "summary": "Wrong task"},
            },
            writer,
        ]
    )
    state, _ = run_research(REQUEST, roles, sources, settings)
    assert state.terminal_reason == "invalid_state_or_output"
    assert state.brief.status == "partial"


def test_writer_cannot_cite_unknown_evidence(settings, sources, scripted):
    responses = research_responses()
    responses[-1] = {
        "status": "complete",
        "title": "Bad",
        "summary": "Bad citation",
        "findings": [{"text": "Unsupported", "evidence_ids": ["invented"]}],
    }
    roles, _ = scripted(responses)
    state, _ = run_research(REQUEST, roles, sources, settings)
    assert state.brief.status == "partial"
    assert any(event["kind"] == "writer_failed" for event in state.events)


def test_invalid_submission_can_be_corrected_within_task_budget(settings, sources, scripted):
    responses = research_responses()
    responses.insert(
        4,
        {
            "kind": "submit",
            "result": {
                "task_id": "read",
                "status": "completed",
                "summary": "Incorrect ID",
                "findings": [{"text": TLS_EXCERPT, "evidence_ids": ["unknown"]}],
            },
        },
    )
    roles, _ = scripted(responses)
    state, budget = run_research(REQUEST, roles, sources, settings)
    assert state.brief.status == "complete"
    assert budget.actions["read"] == 5
    assert any(event["kind"] == "submission_rejected" for event in state.events)


def test_repeated_search_reuses_observation_without_tool_call(settings, sources, scripted):
    responses = research_responses()
    responses.insert(3, {"kind": "search", "query": "TLS credentials"})
    roles, _ = scripted(responses)
    state, budget = run_research(REQUEST, roles, sources, settings)
    assert state.brief.status == "complete" and budget.tool_calls == 2
    assert any(event["kind"] == "observation_reused" for event in state.events)


def test_completed_task_is_not_reexecuted_when_it_triggers_replanning(settings, sources, scripted):
    original = plan(task("read", deliverable="facts"), task("old-conclusion", deps=["read"]))
    revised = plan(original.tasks[0], task("corrected-conclusion", deps=["read"]))
    responses = research_responses(original)[:-2] + [
        {
            "decision": "replan",
            "reason": "Completed finding contradicts the pending premise",
            "accept_current_result": True,
        },
        {"plan": revised.model_dump(), "reason": "Replace the invalid pending conclusion"},
        submit,
        {"decision": "accept", "reason": "Corrected analysis meets criteria"},
        writer,
    ]
    roles, model = scripted(responses)
    state, budget = run_research(REQUEST, roles, sources, settings)
    assert state.brief.status == "complete" and budget.revisions == 1
    assert budget.actions["read"] == 4
    assert "old-conclusion" not in state.results
    review = next(call for call in model.calls if call["role"] == "reviewer")
    assert review["context"]["remaining_plan"]["tasks"][1]["task_id"] == "old-conclusion"


def test_progress_output_failure_does_not_erase_research(settings, sources, scripted):
    roles, _ = scripted(research_responses())

    def broken_output(event):
        raise OSError("output unavailable")

    state, _ = run_research(REQUEST, roles, sources, settings, on_event=broken_output)
    assert state.brief.status == "complete"
    assert any(event["kind"] == "progress_output_failed" for event in state.events)


def test_rejected_revision_receives_bounded_feedback(settings, sources, scripted):
    original = plan(task("read", deliverable="facts"), task("old-conclusion", deps=["read"]))
    revised = plan(original.tasks[0], task("corrected-conclusion", deps=["read"]))
    bad_task = original.tasks[0].model_copy(
        update={"objective": "Illegally rewrite completed work"}
    )
    invalid = plan(bad_task, revised.tasks[1])
    responses = research_responses(original)[:-2] + [
        {
            "decision": "replan",
            "reason": "Completed finding changes the pending premise",
            "accept_current_result": True,
        },
        {"plan": invalid.model_dump(), "reason": "Invalid edit"},
        {"plan": revised.model_dump(), "reason": "Preserve completed work and revise pending work"},
        submit,
        {"decision": "accept", "reason": "Corrected analysis"},
        writer,
    ]
    roles, _ = scripted(responses)
    state, budget = run_research(REQUEST, roles, sources, settings)
    assert state.brief.status == "complete"
    assert budget.revisions == 2 and len(state.revisions) == 1
    assert any(event["kind"] == "revision_rejected" for event in state.events)
    assert state.plan.tasks[0] == original.tasks[0]


def test_provided_catalog_urls_are_fetchable_without_a_search(settings, sources, scripted):
    responses = research_responses()
    del responses[1]
    roles, model = scripted(responses)
    state, budget = run_research(REQUEST, roles, sources, settings)
    assert state.brief.status == "complete" and budget.tool_calls == 1
    assert not any(event["kind"] == "tool_error" for event in state.events)
    review = next(call for call in model.calls if call["role"] == "reviewer")
    assert len(review["context"]["available_sources"]["catalog"]) == 8


def test_accept_with_explicit_supersession_is_routed_to_replanning(settings, sources, scripted):
    original = plan(task("read", deliverable="facts"), task("invalid-pending", deps=["read"]))
    replacement = task("replacement", deps=["read"])
    revised = plan(original.tasks[0], original.tasks[1], replacement)
    responses = research_responses(original)[:-2] + [
        {
            "decision": "accept",
            "reason": "Current work succeeds but invalidates pending work",
            "supersede_task_ids": ["invalid-pending"],
        },
        {
            "plan": revised.model_dump(),
            "reason": "Supersede the invalid premise",
            "supersede_task_ids": ["invalid-pending"],
        },
        submit,
        {"decision": "accept", "reason": "Replacement analysis supported"},
        writer,
    ]
    roles, _ = scripted(responses)
    state, budget = run_research(REQUEST, roles, sources, settings)
    assert state.brief.status == "complete" and budget.revisions == 1
    assert state.superseded == {"invalid-pending"}
    assert state.task_statuses["read"] == "completed"
    assert state.task_statuses["invalid-pending"] == "superseded"
