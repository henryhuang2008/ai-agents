"""The standalone service has no model-provider dependency."""

import importlib.util

import business_data_mcp
from mcp.server.fastmcp import FastMCP


def test_sse_app_can_be_constructed_without_llm_packages():
    assert business_data_mcp.__name__ == "business_data_mcp"
    assert importlib.util.find_spec("langchain") is None
    assert importlib.util.find_spec("deepagents") is None
    app = FastMCP("environment-check").sse_app()
    assert any(route.path == "/sse" for route in app.routes)
