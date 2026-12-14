"""The developer diagnostic is optional and checks returned evidence, not a guessed answer."""

import importlib.util
import json
from pathlib import Path
from unittest.mock import Mock

import pytest
from langchain_core.messages import AIMessage


@pytest.fixture
def diagnostic():
    path = Path(__file__).resolve().parents[1] / "scripts/verify_llm.py"
    spec = importlib.util.spec_from_file_location("verify_llm", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_diagnostic_accepts_text_blocks_and_preserves_tool_results(monkeypatch, diagnostic):
    monkeypatch.setenv("LLM_PROVIDER", "chosen-provider")
    monkeypatch.setenv("LLM_MODEL", "chosen-model")
    monkeypatch.setattr(diagnostic.secrets, "randbelow", lambda _: 234)
    model = Mock()
    responses = [
        AIMessage(content="", tool_calls=[{"name": "lookup_demo_quantity", "args": {"record_id": "STAGE1-DEMO"}, "id": "one"}]),
        AIMessage(content="", tool_calls=[{"name": "double_demo_quantity", "args": {"quantity": 1234}, "id": "two"}]),
        AIMessage(content=[{"type": "text", "text": "2468"}]),
    ]
    seen = []

    def respond(messages):
        seen.append(list(messages))
        return responses[len(seen) - 1]

    model.bind_tools.return_value.invoke.side_effect = respond
    monkeypatch.setattr(diagnostic, "create_chat_model", lambda _: model)
    report = diagnostic.verify()
    assert report["status"] == "passed"
    assert report["provider"] == "chosen-provider"
    assert json.loads(seen[1][-1].content) == 1234
    assert json.loads(seen[2][-1].content) == 2468


def test_diagnostic_rejects_guessed_output(monkeypatch, diagnostic):
    model = Mock()
    model.bind_tools.return_value.invoke.return_value = AIMessage(content="2468")
    monkeypatch.setattr(diagnostic, "create_chat_model", lambda _: model)
    with pytest.raises(RuntimeError, match="sequential tool calls"):
        diagnostic.verify("test-model", "test-provider")
