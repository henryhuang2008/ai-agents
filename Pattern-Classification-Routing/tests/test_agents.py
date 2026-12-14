"""Tool calling is bounded, allowlisted, and required before an answer."""

import json

import pytest
from langchain_core.messages import AIMessage, ToolMessage

from routing_classification.agents.order import OrderAgent
from routing_classification.core.errors import WorkflowError
from tests.fakes import ScriptedModel, call, ready


def test_agent_sends_tool_message_back_to_model_before_answer() -> None:
    model = ScriptedModel(
        ready("order_status"),
        call("get_order", {"order_id": "ORD-1001"}),
        AIMessage(content="Demo order ORD-1001 has shipped."),
    )
    result = OrderAgent(model).run("Where is ORD-1001?")
    assert result.agent == "order_agent" and len(result.tools) == 1
    assert result.tools[0].result["data"]["tracking_number"] == "DEMO-TRACK-1001"
    messages = model.agent_calls[1][0]
    assert isinstance(messages[-1], ToolMessage)
    assert messages[-1].tool_call_id == "call_1"
    assert json.loads(str(messages[-1].content))["data"]["order_id"] == "ORD-1001"


@pytest.mark.parametrize(
    "reply,code",
    [
        (AIMessage(content="Invented answer."), "ungrounded_answer"),
        (call("get_product", {"product_id": "PROD-001"}), "tool_not_allowed"),
        (call("get_order", {"order_id": "ORD-12"}), "invalid_tool_arguments"),
        (
            call("get_order", {"order_id": "ORD-1001", "customer_id": "another_customer"}),
            "invalid_tool_arguments",
        ),
        (call("get_order", {"order_id": "ORD-2001"}), "record_not_found"),
        (call("get_order", {"order_id": "ORD-9999"}), "record_not_found"),
        (
            AIMessage(content="Partial", response_metadata={"finish_reason": "length"}),
            "invalid_agent_output",
        ),
    ],
)
def test_agent_stops_on_invalid_or_unavailable_tool_work(reply: AIMessage, code: str) -> None:
    model = ScriptedModel(ready("order_status"), reply)
    with pytest.raises(WorkflowError) as error:
        OrderAgent(model).run("Where is ORD-1001?")
    assert error.value.code == code and len(model.agent_calls) == 1


def test_multiple_tool_calls_are_rejected_before_any_tool_runs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from routing_classification.agents import order

    invoked = []
    monkeypatch.setattr(order.get_order, "func", lambda **kwargs: invoked.append(kwargs))
    reply = AIMessage(
        content="",
        tool_calls=[
            {"name": "get_order", "args": {"order_id": "ORD-1001"}, "id": "a"},
            {"name": "get_order", "args": {"order_id": "ORD-1002"}, "id": "b"},
        ],
    )
    with pytest.raises(WorkflowError, match="one allowed tool"):
        OrderAgent(ScriptedModel(ready("order_status"), reply)).run("Orders")
    assert invoked == []


def test_agent_cannot_repeat_a_call_id() -> None:
    model = ScriptedModel(ready("order_status"), *[call("get_order", {"order_id": "ORD-1001"})] * 2)
    with pytest.raises(WorkflowError) as error:
        OrderAgent(model).run("Where is ORD-1001?")
    assert error.value.code == "tool_not_allowed"


def test_agent_stops_at_turn_limit() -> None:
    model = ScriptedModel(
        ready("order_status"),
        *[call("get_order", {"order_id": "ORD-1001"}, str(index)) for index in range(3)],
    )
    with pytest.raises(WorkflowError) as error:
        OrderAgent(model).run("Where is ORD-1001?")
    assert error.value.code == "agent_turn_limit" and len(model.agent_calls) == 3


def test_large_answer_is_not_released() -> None:
    model = ScriptedModel(
        ready("order_status"),
        call("get_order", {"order_id": "ORD-1001"}),
        AIMessage(content="x" * 100),
    )
    with pytest.raises(WorkflowError) as error:
        OrderAgent(model, max_answer_chars=10).run("Where is ORD-1001?")
    assert error.value.code == "ungrounded_answer"
