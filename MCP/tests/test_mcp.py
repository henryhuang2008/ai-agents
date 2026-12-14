"""Verify the mounted transport, typed results, and tool errors using MCP messages."""

import json

import pytest
from fastapi.testclient import TestClient
from mcp.types import LATEST_PROTOCOL_VERSION

from order_mcp.server import create_app


def read_sse(response):
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/event-stream")
    messages = [
        json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")
    ]
    assert len(messages) == 1
    return messages[0]


@pytest.fixture
def mcp_client():
    with TestClient(create_app(), base_url="http://127.0.0.1:8000") as client:
        client.headers.update({"Accept": "application/json, text/event-stream"})
        response = client.post(
            "/mcp/",
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": LATEST_PROTOCOL_VERSION,
                    "capabilities": {},
                    "clientInfo": {"name": "pytest", "version": "1.0"},
                },
            },
        )
        initialized = read_sse(response)
        client.headers["MCP-Protocol-Version"] = initialized["result"]["protocolVersion"]
        notification = client.post(
            "/mcp/", json={"jsonrpc": "2.0", "method": "notifications/initialized"}
        )
        assert notification.status_code == 202
        yield client


def test_health_and_tool_discovery(mcp_client):
    assert mcp_client.get("/health").json() == {"status": "ok"}
    response = mcp_client.post(
        "/mcp/", json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}
    )
    tools = {tool["name"]: tool for tool in read_sse(response)["result"]["tools"]}
    assert set(tools) == {"get_order", "get_shipment_status"}
    for tool in tools.values():
        assert tool["inputSchema"]["required"] == ["order_id"]
        assert "order_id" in tool["outputSchema"]["properties"]
        assert tool["annotations"]["readOnlyHint"] is True


@pytest.mark.parametrize(
    ("tool", "order_id", "expected_status"),
    [
        ("get_order", "10482", "shipped"),
        ("get_shipment_status", "10482", "delayed"),
        ("get_shipment_status", "10484", "not_shipped"),
    ],
)
def test_structured_tool_results_over_sse(mcp_client, tool, order_id, expected_status):
    response = mcp_client.post(
        "/mcp/",
        json={
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": tool, "arguments": {"order_id": order_id}},
        },
    )
    result = read_sse(response)["result"]
    assert not result.get("isError", False)
    assert result["structuredContent"]["status"] == expected_status
    assert result["structuredContent"]["order_id"] == order_id


@pytest.mark.parametrize("order_id", ["99999", "invalid"])
def test_tool_failures_are_mcp_errors(mcp_client, order_id):
    response = mcp_client.post(
        "/mcp/",
        json={
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": "get_order", "arguments": {"order_id": order_id}},
        },
    )
    assert read_sse(response)["result"]["isError"] is True
