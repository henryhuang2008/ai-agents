"""The if/elif routes select a different agent and tool per intent."""

import pytest

from routing_classification.agents.order import OrderAgent
from routing_classification.agents.product import ProductAgent
from routing_classification.agents.support import SupportAgent
from routing_classification.core.config import Settings
from routing_classification.core.errors import WorkflowError
from routing_classification.core.schemas import Task
from routing_classification.router import route
from tests.fakes import ScriptedModel, ready


@pytest.mark.parametrize(
    "intent,agent_class,tool_name",
    [
        ("order_status", OrderAgent, "get_order"),
        ("product_info", ProductAgent, "get_product"),
        ("support_policy", SupportAgent, "get_support_policy"),
    ],
)
def test_conditional_route_selects_focused_agent(
    settings: Settings, intent: str, agent_class: type, tool_name: str
) -> None:
    task = Task.model_validate({"intent": intent, "query": "A demo query"})
    model = ScriptedModel(ready("order_status"))
    agent = route(task, model, settings)
    assert isinstance(agent, agent_class) and agent.tool.name == tool_name
    assert model.classify_calls == model.agent_calls == []


def test_unknown_route_has_an_explicit_else(settings: Settings) -> None:
    task = Task.model_construct(intent="run_python", query="No")
    with pytest.raises(WorkflowError, match="No agent"):
        route(task, ScriptedModel(ready("order_status")), settings)
