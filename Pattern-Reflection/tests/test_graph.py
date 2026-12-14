import json
from unittest.mock import Mock

import pytest

from reflection_agent.core.config import Settings
from reflection_agent.core.schemas import Draft, Issue, OptionKind, Request, Review
from reflection_agent.workflow.graph import run_agent

OPTIONS: list[OptionKind] = ["warranty_assessment", "protection_assessment"]


def good_draft():
    return Draft(
        answer="Request a warranty assessment or protection assessment. Neither promises "
        "a service date; ask support about timing before choosing.",
        covered_options=OPTIONS,
        next_step="warranty_assessment",
    )


class FakeModel:
    """Unit-test double, never selectable by main.py."""

    def __init__(self, request=None, failures=0, draft=None):
        self.request = request or Request(
            intent="recommendation",
            order_id="ORD1002",
            reported_problem="mechanical_failure",
            urgency="tomorrow",
        )
        self.failures = failures
        self.initial_draft = draft or good_draft()
        self.snapshots = []
        self.calls = []
        self.reviewed_answers = []

    def understand(self, message):
        self.calls.append("understand")
        return self.request

    def draft(self, snapshot):
        self.calls.append("draft")
        self.snapshots.append(snapshot)
        return self.initial_draft

    def review(self, snapshot, draft):
        self.calls.append("review")
        self.snapshots.append(snapshot)
        self.reviewed_answers.append(draft.answer)
        if len(self.reviewed_answers) <= self.failures:
            return Review(
                passed=False,
                issues=[
                    Issue(
                        problem="Unsupported promise or missing option.",
                        required_change="Use tool options and remove the service guarantee.",
                    )
                ],
            )
        return Review(passed=True, issues=[])

    def revise(self, snapshot, draft, review):
        assert not review.passed
        self.calls.append("revise")
        self.snapshots.append(snapshot)
        return good_draft()


def run(model, **settings):
    return run_agent("Help with my order", Settings(**settings), model=model)


def test_successful_revision_keeps_one_snapshot_and_reviews_exact_final_answer():
    model = FakeModel(
        failures=1,
        draft=Draft(
            answer="Guaranteed repair tomorrow.",
            covered_options=OPTIONS,
            next_step="warranty_assessment",
        ),
    )
    result = run(model)
    assert result.status == "answered" and result.route == "reflect"
    assert (result.revisions, result.reviews) == (1, 2)
    assert result.answer == model.reviewed_answers[-1]
    assert result.answer is not None
    assert "Guaranteed" not in result.answer
    assert len(set(model.snapshots)) == 1
    snapshot = json.loads(model.snapshots[0])
    assert snapshot["order"]["source"] == "mock_tool"
    assert snapshot["support"]["source"] == "mock_tool"
    assert result.tool_calls == ["get_order", "check_support_options"]


@pytest.mark.parametrize("budget", [0, 1, 2])
def test_exhaustion_never_exposes_a_draft_and_reviews_last_revision(budget):
    model = FakeModel(failures=99)
    result = run(model, max_revisions=budget)
    assert result.status == "human_review" and result.route == "human_review"
    assert result.answer is None
    assert result.revisions == budget and result.reviews == budget + 1
    assert model.calls[-1] == "review"


@pytest.mark.parametrize(
    "listed",
    [
        ["warranty_assessment"],
        ["return_request", "warranty_assessment", "protection_assessment"],
        ["warranty_assessment", "warranty_assessment", "protection_assessment"],
    ],
)
def test_passing_semantic_review_cannot_override_invalid_options(listed):
    model = FakeModel(
        draft=Draft(
            answer="Warranty only.",
            covered_options=listed,
            next_step="warranty_assessment",
        )
    )
    result = run(model)
    assert result.status == "answered" and result.revisions == 1 and result.reviews == 2
    blocked = run(FakeModel(draft=model.initial_draft), max_revisions=0)
    assert blocked.status == "human_review" and blocked.answer is None


@pytest.mark.parametrize(
    ("customer_request", "route", "tools"),
    [
        (Request(intent="tracking", order_id="ORD1001"), "direct", ["get_order"]),
        (
            Request(intent="return", order_id="ORD1003"),
            "rules",
            ["get_order", "check_support_options"],
        ),
        (
            Request(intent="warranty", order_id="ORD1002"),
            "rules",
            ["get_order", "check_support_options"],
        ),
        (Request(intent="return"), "clarify", []),
        (Request(intent="tracking", order_id="absent"), "clarify", ["get_order"]),
        (Request(intent="delivery_dispute", order_id="ORD1002"), "human_review", ["get_order"]),
    ],
)
def test_simple_and_terminal_routes_skip_reflection(customer_request, route, tools):
    model = FakeModel(request=customer_request)
    result = run(model)
    assert result.route == route and result.tool_calls == tools
    assert model.calls == ["understand"]
    assert result.reviews == result.revisions == 0


def test_runs_reset_counters_and_do_not_modify_tools():
    first = run(FakeModel(failures=1))
    second = run(FakeModel(request=Request(intent="tracking", order_id="ORD1001")))
    assert first.revisions == 1
    assert second.revisions == second.reviews == 0
    assert second.tool_calls == ["get_order"]


def test_tool_failure_is_explicit_and_does_not_draft(monkeypatch):
    def broken(_):
        raise RuntimeError("private tool details")

    monkeypatch.setattr("reflection_agent.workflow.graph.get_order", Mock(invoke=broken))
    model = FakeModel()
    result = run(model)
    assert result.status == "technical_failure" and result.answer is None
    assert result.tool_calls == ["get_order"] and model.calls == ["understand"]
    assert "private" not in result.reason


@pytest.mark.parametrize("operation", ["understand", "draft", "review", "revise"])
def test_model_failures_do_not_expose_partial_answers(monkeypatch, operation):
    model = FakeModel(failures=1)

    def broken(*args):
        raise RuntimeError("private prompt and secret")

    monkeypatch.setattr(model, operation, broken)
    result = run(model)
    assert result.status == "technical_failure" and result.answer is None
    assert "private" not in result.reason


def test_no_key_is_explicit_and_empty_input_needs_clarification():
    assert run_agent("question", Settings()).status == "technical_failure"
    assert run_agent(" ", Settings()).route == "clarify"


def test_reported_damage_conflict_does_not_override_record():
    result = run(
        FakeModel(
            request=Request(
                intent="recommendation", order_id="ORD1002", reported_problem="accidental_damage"
            )
        )
    )
    assert result.status == "human_review" and result.answer is None
    assert result.reviews == result.revisions == 0


def test_invalid_typed_model_output_is_caught(monkeypatch):
    model = FakeModel()
    monkeypatch.setattr(
        model,
        "draft",
        lambda _: good_draft().model_construct(answer="", covered_options=[], next_step="invalid"),
    )
    assert run(model).status == "technical_failure"


def test_simple_answer_content_failure_enters_reflection(monkeypatch):
    from reflection_agent.workflow.router import simple_draft

    calls = 0

    def damaged_once(decision, support):
        nonlocal calls
        calls += 1
        draft = simple_draft(decision, support)
        if calls == 1:
            return draft.model_copy(update={"answer": "Guaranteed repair tomorrow."})
        return draft

    monkeypatch.setattr("reflection_agent.workflow.graph.simple_draft", damaged_once)
    model = FakeModel(request=Request(intent="warranty", order_id="ORD1002"), failures=1)
    result = run(model)
    assert result.status == "answered" and result.route == "reflect"
    assert result.revisions == 1 and result.reviews == 2
    assert model.calls == ["understand", "review", "revise", "review"]
    assert result.answer == good_draft().answer
