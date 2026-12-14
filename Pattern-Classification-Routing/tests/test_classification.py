"""Strict safety/intent contracts must fail before agents execute."""

import json

import pytest
from pydantic import ValidationError

from routing_classification.classification import parse_classification
from routing_classification.core.schemas import Classification
from tests.fakes import ready


def test_multi_intent_and_repeated_tasks_are_preserved() -> None:
    plan = ready("order_status", "product_info", "support_policy", "order_status")
    decision = parse_classification(json.dumps(plan))
    assert [task.intent for task in decision.tasks] == [
        "order_status",
        "product_info",
        "support_policy",
        "order_status",
    ]


@pytest.mark.parametrize(
    "update",
    [
        {"is_safe": "true"},
        {"is_safe": 1},
        {"is_safe": None},
        {"policy_violation": "prohibited_action"},
        {"outcome": "blocked"},
        {"tasks": []},
        {"message": "unnecessary"},
        {"extra": "unexpected"},
    ],
)
def test_inconsistent_ready_decisions_are_rejected(update: dict) -> None:
    with pytest.raises(ValidationError):
        Classification.model_validate(ready("order_status") | update)


@pytest.mark.parametrize("field", ["is_safe", "policy_violation", "outcome", "tasks", "message"])
def test_classifier_fields_are_required(field: str) -> None:
    plan = ready("order_status")
    del plan[field]
    with pytest.raises(ValidationError):
        Classification.model_validate(plan)


@pytest.mark.parametrize("outcome", ["blocked", "needs_clarification", "unsupported"])
def test_terminal_decisions_have_no_tasks(outcome: str) -> None:
    plan = {
        "is_safe": outcome != "blocked",
        "policy_violation": "prohibited_action" if outcome == "blocked" else None,
        "outcome": outcome,
        "tasks": [],
        "message": "Please clarify or stop.",
    }
    assert Classification.model_validate(plan).outcome == outcome
    plan["tasks"] = ready("order_status")["tasks"]
    with pytest.raises(ValidationError):
        Classification.model_validate(plan)


@pytest.mark.parametrize(
    "text",
    [
        "not json",
        chr(96) * 3 + "json\n{}\n" + chr(96) * 3,
        '{"is_safe":true,"is_safe":false}',
        '{"is_safe":NaN}',
        '{"is_safe":true',
        "[]",
    ],
)
def test_malformed_duplicate_and_nonfinite_json_is_rejected(text: str) -> None:
    with pytest.raises(ValueError):
        parse_classification(text)


def test_unknown_intent_and_violation_are_rejected() -> None:
    plan = ready("order_status")
    plan["tasks"][0]["intent"] = "run_python"
    with pytest.raises(ValidationError):
        Classification.model_validate(plan)
    with pytest.raises(ValidationError):
        Classification.model_validate(
            {
                "is_safe": False,
                "policy_violation": "invented",
                "outcome": "blocked",
                "tasks": [],
                "message": "No.",
            }
        )
