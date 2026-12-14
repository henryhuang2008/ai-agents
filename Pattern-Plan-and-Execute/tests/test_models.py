import pytest
from conftest import plan, task
from pydantic import ValidationError

from plan_and_execute.models import PlanningResult, ResearchPlan, TaskAction


@pytest.mark.parametrize(
    "tasks",
    [
        [task(), task()],
        [task(deps=["unknown"])],
        [task(deps=["read"])],
        [task("a", deps=["b"]), task("b", deps=["a"])],
    ],
)
def test_invalid_dependencies(tasks):
    with pytest.raises(ValidationError):
        plan(*tasks)


def test_required_deliverables_have_producers():
    with pytest.raises(ValidationError):
        ResearchPlan(tasks=[task()], required_deliverables=["uncovered"])


@pytest.mark.parametrize(
    "value", [{}, {"plan": plan().model_dump(), "clarification": "Which goal?"}]
)
def test_planning_has_exactly_one_outcome(value):
    with pytest.raises(ValidationError):
        PlanningResult.model_validate(value)


@pytest.mark.parametrize(
    "value",
    [
        {"kind": "search"},
        {"kind": "search", "query": "q", "url": "https://example.com"},
        {"kind": "fetch", "url": ""},
        {"kind": "extract", "source_id": "s", "excerpt": ""},
        {"kind": "submit", "query": "q"},
        {"kind": "shell", "query": "q"},
    ],
)
def test_actions_are_typed_and_exclusive(value):
    with pytest.raises(ValidationError):
        TaskAction.model_validate(value)
