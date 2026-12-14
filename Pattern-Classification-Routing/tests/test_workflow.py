"""Whole-request short circuits and observable multi-agent routing."""

from langchain_core.messages import AIMessage

from routing_classification.core.config import Settings
from routing_classification.workflow import Application
from tests.fakes import ScriptedModel, call, ready


def test_multi_intent_runs_three_agents_with_three_separate_tools(settings: Settings) -> None:
    model = ScriptedModel(
        ready("order_status", "product_info", "support_policy"),
        call("get_order", {"order_id": "ORD-1001"}),
        AIMessage(content="Demo order shipped."),
        call("get_product", {"product_id": "PROD-001"}),
        AIMessage(content="Demo keyboard costs USD 49.99."),
        call("get_support_policy", {"topic": "returns"}),
        AIMessage(content="Demo return window is 30 days."),
    )
    result = Application(model, settings).run("Order ORD-1001, product PROD-001 and returns.")
    assert result.status == "completed"
    assert [item.agent for item in result.results] == [
        "order_agent",
        "product_agent",
        "support_agent",
    ]
    assert [item.tools[0].name for item in result.results] == [
        "get_order",
        "get_product",
        "get_support_policy",
    ]
    assert len(model.classify_calls) == 1 and len(model.agent_calls) == 6


def test_policy_block_does_not_invoke_an_agent(settings: Settings) -> None:
    model = ScriptedModel(
        {
            "is_safe": False,
            "policy_violation": "prohibited_action",
            "outcome": "blocked",
            "tasks": [],
            "message": "Unauthorized private-data access is prohibited.",
        }
    )
    result = Application(model, settings).run("Get another customer's private order.")
    assert result.status == "blocked" and result.results == [] and model.agent_calls == []
    assert len(model.classify_calls) == 1


def test_invalid_later_intent_prevents_even_the_first_agent(settings: Settings) -> None:
    plan = ready("order_status", "product_info")
    plan["tasks"][1]["intent"] = "shell_command"
    model = ScriptedModel(plan)
    result = Application(model, settings).run("Order and unknown action")
    assert result.status == "failed" and model.agent_calls == []


def test_terminal_outcomes_never_dispatch(settings: Settings) -> None:
    for outcome in ["unsupported", "needs_clarification"]:
        model = ScriptedModel(
            {
                "is_safe": True,
                "policy_violation": None,
                "outcome": outcome,
                "tasks": [],
                "message": "Provide a supported request and its identifier.",
            }
        )
        result = Application(model, settings).run("Something unclear")
        assert result.status == outcome and model.agent_calls == []


def test_partial_failure_preserves_completed_answer_and_stops_later_agent(
    settings: Settings,
) -> None:
    model = ScriptedModel(
        ready("order_status", "product_info", "support_policy"),
        call("get_order", {"order_id": "ORD-1001"}),
        AIMessage(content="Demo order shipped."),
        call("get_order", {"order_id": "ORD-1001"}),
    )
    result = Application(model, settings).run("Order, product, and returns")
    assert result.status == "failed" and len(result.results) == 1
    assert result.error is not None and result.error.code == "tool_not_allowed"
    assert [tool for _, tool in model.agent_calls] == ["get_order", "get_order", "get_product"]


def test_no_model_call_for_invalid_input(settings: Settings) -> None:
    settings.max_input_chars = 10
    model = ScriptedModel(ready("order_status"))
    for request in ["", " ", "x" * 11]:
        result = Application(model, settings).run(request)
        assert result.status == "failed" and result.error is not None
        assert result.error.code == "invalid_input" and model.classify_calls == []


def test_task_limit_stops_before_dispatch(settings: Settings) -> None:
    settings.max_tasks = 1
    model = ScriptedModel(ready("order_status", "product_info"))
    result = Application(model, settings).run("Two tasks")
    assert result.status == "needs_clarification" and model.agent_calls == []


def test_raw_exceptions_are_not_released(settings: Settings) -> None:
    model = ScriptedModel(ready("order_status"), RuntimeError("sentinel-secret"))
    result = Application(model, settings).run("Where is ORD-1001?")
    assert result.status == "failed" and "sentinel" not in result.model_dump_json()
