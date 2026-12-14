"""Service settings, readiness contracts and pre-dispatch argument validation."""

import asyncio
import json
from pathlib import Path

import pytest

from business_data_mcp.config import SERVICE_ROOT, load_service_settings
from business_data_mcp.repository import RepositoryLoadError
from business_data_mcp.server import ARGUMENTS, create_server


def test_default_data_path_is_service_relative(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    settings = load_service_settings({})
    assert settings.data_dir == SERVICE_ROOT / "data/demo"
    assert settings.host == "127.0.0.1" and settings.port == 8000


def test_launch_options_override_environment():
    settings = load_service_settings(
        {"MCP_HOST": "localhost", "MCP_PORT": "invalid", "MCP_DATA_DIR": "other"},
        host="127.0.0.1", port=8123, data_dir="data/demo",
    )
    assert settings.port == 8123
    assert settings.data_dir == SERVICE_ROOT / "data/demo"


@pytest.mark.parametrize("env", [{"MCP_PORT": "invalid"}, {"MCP_PORT": "0"}, {"MCP_HOST": " "}])
def test_invalid_launch_configuration_fails(env):
    with pytest.raises(ValueError):
        load_service_settings(env)


def test_tool_discovery_is_readonly_and_matches_strict_contracts():
    server = create_server(SERVICE_ROOT / "data/demo")
    tools = asyncio.run(server.list_tools())
    assert {item.name for item in tools} == set(ARGUMENTS)
    for tool in tools:
        assert tool.inputSchema["additionalProperties"] is False
        assert tool.annotations.readOnlyHint is True
        assert tool.annotations.destructiveHint is False


@pytest.mark.parametrize("name,args", [
    ("unknown", {}),
    ("get_invoice_review_evidence", {"company_id": "DEMO-CO"}),
    ("get_invoice_review_evidence", {"company_id": "DEMO-CO", "invoice_id": "INV-2005", "data_dir": "/tmp"}),
    ("get_purchase_request", {"company_id": "DEMO-CO", "request_id": 123}),
    ("list_invoices", {"company_id": "DEMO-CO", "limit": True}),
    ("list_invoices", {"company_id": "DEMO-CO", "limit": 101}),
])
def test_bad_arguments_fail_instead_of_becoming_not_found(name, args):
    server = create_server(SERVICE_ROOT / "data/demo")
    with pytest.raises(ValueError):
        asyncio.run(server.call_tool(name, args))


def test_corrupt_dataset_prevents_server_construction(tmp_path):
    (tmp_path / "manifest.json").write_text("{invalid", encoding="utf-8")
    with pytest.raises(RepositoryLoadError, match="manifest.json"):
        create_server(tmp_path)
