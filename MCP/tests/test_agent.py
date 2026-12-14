"""Exercise the actual LangChain loop with a fake tool-calling model, without API costs."""

from collections.abc import Sequence
from itertools import count
from typing import Any, Self
from unittest.mock import AsyncMock

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langchain_core.tools import StructuredTool
from pydantic import SecretStr

from agent import client as agent_module
from agent.client import AgentError, answer_question
from agent.settings import Settings


class ToolCallingFake(GenericFakeChatModel):
    def bind_tools(self, tools: Sequence[Any], **kwargs: Any) -> Self:
        return self


def mock_order(order_id: str) -> dict[str, str]:
    """Return a sample order response from the MCP boundary."""
    return {"order_id": order_id, "status": "shipped"}


def test_settings_require_a_key_only_for_the_agent():
    settings = Settings(deepseek_api_key=SecretStr(""))
    assert str(settings.mcp_server_url) == "http://127.0.0.1:8000/mcp/"
    with pytest.raises(ValueError, match="Set DEEPSEEK_API_KEY"):
        settings.require_api_key()


async def test_langchain_calls_discovered_tools(monkeypatch):
    calls: list[str] = []

    def read_order(order_id: str):
        """Return the mock order."""
        calls.append("get_order")
        return mock_order(order_id)

    def read_shipment(order_id: str):
        """Return the mock shipment."""
        calls.append("get_shipment_status")
        return {"order_id": order_id, "status": "delayed", "estimated_delivery": "2026-12-16"}

    tools = [
        StructuredTool.from_function(read_order, name="get_order"),
        StructuredTool.from_function(read_shipment, name="get_shipment_status"),
    ]
    fake = ToolCallingFake(
        messages=iter(
            [
                AIMessage(
                    content="",
                    tool_calls=[
                        {"name": "get_order", "args": {"order_id": "10482"}, "id": "order-call"},
                        {
                            "name": "get_shipment_status",
                            "args": {"order_id": "10482"},
                            "id": "ship-call",
                        },
                    ],
                ),
                AIMessage(content="Order 10482 is delayed by severe weather; arrival 2026-12-16."),
            ]
        )
    )
    monkeypatch.setattr(agent_module, "create_model", lambda settings: fake)
    monkeypatch.setattr(
        agent_module.MultiServerMCPClient, "get_tools", AsyncMock(return_value=tools)
    )
    result = await answer_question("Investigate order 10482.")
    assert sorted(calls) == ["get_order", "get_shipment_status"]
    assert "2026-12-16" in result


async def test_missing_credentials_fail_before_connecting(monkeypatch):
    discover = AsyncMock()
    monkeypatch.setattr(agent_module.MultiServerMCPClient, "get_tools", discover)
    with pytest.raises(AgentError, match="Set DEEPSEEK_API_KEY"):
        await answer_question("Investigate order 10482", Settings(deepseek_api_key=SecretStr("")))
    discover.assert_not_awaited()


async def test_unreachable_server_has_a_clear_error(monkeypatch):
    monkeypatch.setattr(agent_module, "create_model", lambda settings: object())
    monkeypatch.setattr(
        agent_module.MultiServerMCPClient, "get_tools", AsyncMock(side_effect=ConnectionError())
    )
    with pytest.raises(AgentError, match="Cannot load MCP tools"):
        await answer_question("Investigate order 10482")


async def test_model_failures_do_not_expose_provider_details(monkeypatch):
    fake = ToolCallingFake(messages=iter([]))
    monkeypatch.setattr(agent_module, "create_model", lambda settings: fake)
    monkeypatch.setattr(
        agent_module.MultiServerMCPClient,
        "get_tools",
        AsyncMock(return_value=[StructuredTool.from_function(mock_order, name="get_order")]),
    )
    with pytest.raises(AgentError, match="failed during a model or tool call"):
        await answer_question("Investigate order 10482")


async def test_empty_question_is_rejected():
    with pytest.raises(AgentError, match="non-empty question"):
        await answer_question("   ")


async def test_repeated_tool_calls_are_bounded(monkeypatch):
    fake = ToolCallingFake(
        messages=(
            AIMessage(
                content="",
                tool_calls=[
                    {"name": "get_order", "args": {"order_id": "10482"}, "id": f"repeat-{index}"}
                ],
            )
            for index in count()
        )
    )
    monkeypatch.setattr(agent_module, "create_model", lambda settings: fake)
    monkeypatch.setattr(
        agent_module.MultiServerMCPClient,
        "get_tools",
        AsyncMock(return_value=[StructuredTool.from_function(mock_order, name="get_order")]),
    )
    with pytest.raises(AgentError, match="step limit"):
        await answer_question("Investigate order 10482")


async def test_empty_tool_catalog_is_an_error(monkeypatch):
    monkeypatch.setattr(agent_module, "create_model", lambda settings: object())
    monkeypatch.setattr(agent_module.MultiServerMCPClient, "get_tools", AsyncMock(return_value=[]))
    with pytest.raises(AgentError, match="did not expose any tools"):
        await answer_question("Investigate order 10482")
