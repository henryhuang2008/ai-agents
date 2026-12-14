import json
from decimal import Decimal

import pytest

from cot_research.config import ConfigurationError, Settings
from cot_research.llm import gateway as gateway_module
from cot_research.llm import smoke as smoke_module
from cot_research.llm.budget import exclusive_run
from cot_research.llm.gateway import GatewayError
from cot_research.storage import read_json


def test_smoke_workflow_executes_calculator_and_saves_artifact(tmp_path, config, monkeypatch):
    class FakeLedger:
        def total(self):
            return Decimal("0.001")

    class FakeGateway:
        calls = 0

        def complete(self, conversation, tools, label, force_tool=False):
            self.calls += 1
            assert label == "smoke"
            if self.calls == 1:
                assert tools and force_tool
                return {"message": {"role": "assistant", "content": None, "tool_calls": [{
                    "id": "call-1", "type": "function", "function": {
                        "name": "calculate", "arguments": json.dumps({"operation": "sum", "values": ["2", "3"]})}}]}}
            assert tools is None
            assert conversation[-1]["tool_call_id"] == "call-1"
            assert json.loads(conversation[-1]["content"]) == {"result": "5"}
            return {"message": {"role": "assistant", "content": '{"result":5}'}}

    client = FakeGateway()
    monkeypatch.setattr(smoke_module, "experiment_config", lambda root: config)
    monkeypatch.setattr(smoke_module, "create_gateway", lambda root, cfg: (client, FakeLedger()))
    result = smoke_module.smoke(tmp_path)
    assert result == {"status": "passed", "tool_result": "5", "cumulative_upper_usd": "0.001"}
    artifact = read_json(tmp_path / "results/smoke.json")
    assert len(artifact["calls"]) == 2
    assert artifact["tool_result"] == "5"
    assert not (tmp_path / "results/.runner.lock").exists()


def test_smoke_releases_lock_after_provider_failure(tmp_path, config, monkeypatch):
    monkeypatch.setattr(smoke_module, "experiment_config", lambda root: config)

    def unavailable(root, cfg):
        raise GatewayError("Simulated provider failure.")

    monkeypatch.setattr(smoke_module, "create_gateway", unavailable)
    with pytest.raises(GatewayError):
        smoke_module.smoke(tmp_path)
    assert not (tmp_path / "results/.runner.lock").exists()
    assert not (tmp_path / "results/smoke.json").exists()


def test_smoke_cannot_overlap_another_budget_operation(tmp_path):
    lock = tmp_path / "results/.runner.lock"
    with exclusive_run(tmp_path):
        with pytest.raises(ConfigurationError, match="Another runner"):
            smoke_module.smoke(tmp_path)
        assert lock.exists()
    assert not lock.exists()


def test_shared_gateway_factory_uses_lower_authorized_limit(tmp_path, config, monkeypatch):
    settings = Settings("deepseek", "deepseek-flash", "https://api.deepseek.com", "factory-test-key",
                        True, Decimal("0.25"))
    monkeypatch.setattr(gateway_module, "load_settings", lambda root, require_key: settings)
    llm, ledger = gateway_module.create_gateway(tmp_path, config)
    try:
        assert ledger.limit == Decimal("0.25")
        assert ledger.total() == 0
        assert llm.ledger is ledger
    finally:
        llm.client.close()
