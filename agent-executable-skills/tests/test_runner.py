"""Application invariants over real MCP evidence, without a model."""

import asyncio
import json
import os
import subprocess
import sys
from datetime import date

import pytest

from business_skill_runner.config import PROJECT_ROOT, ConfigurationError
from business_skill_runner.mcp_client import MCPClientError, connect_business_data
from business_skill_runner.policy.tools import PolicyTools
from business_skill_runner.runner import save_result


def test_policy_tools_require_current_evidence_and_matching_policy(running_service):
    async def scenario():
        async with connect_business_data(running_service.url, "DEMO-CO") as connection:
            found = await connection.call("get_supplier_application", {"company_id": "DEMO-CO", "application_id": "APP-2005"})
            policies = PolicyTools(connection, review_on=date(2026, 12, 14))
            with pytest.raises(ConfigurationError, match="version"):
                policies.evaluate("review-supplier-onboarding", found["evidence_ref"], "wrong-version")
            with pytest.raises(ConfigurationError, match="type"):
                policies.evaluate("review-purchase-request", found["evidence_ref"], "PUR-001/1.0")
            with pytest.raises(MCPClientError):
                policies.evaluate("review-supplier-onboarding", "unretrieved-ref", "SUP-001/1.0")
            result = policies.evaluate("review-supplier-onboarding", found["evidence_ref"], "SUP-001/1.0")
            assert {item["code"] for item in result["findings"]} == {"SCREENING_OUTDATED"}
            assert connection.resolve_evidence(found["evidence_ref"])["evidence"]["review_on"] == "2026-12-09"

    asyncio.run(scenario())


def test_output_cannot_escape_runs_directory(tmp_path, monkeypatch):
    monkeypatch.setattr("business_skill_runner.runner.PROJECT_ROOT", tmp_path)
    with pytest.raises(ConfigurationError, match="runs/"):
        save_result({"run_id": "test-run"}, tmp_path / "outside.json")
    path = save_result({"run_id": "test-run"})
    assert path == tmp_path / "runs/test-run.json"


def test_main_requires_a_configured_agent_model():
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.upper().startswith("LLM_") and key.upper() != "MCP_SSE_URL"
    }
    response = subprocess.run(
        [sys.executable, str(PROJECT_ROOT / "main.py")],
        cwd=PROJECT_ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )
    assert response.returncode == 1, response.stdout + response.stderr
    result = json.loads(response.stdout)
    assert result["response_type"] == "error"
    assert "LLM_PROVIDER" in result["message"]
