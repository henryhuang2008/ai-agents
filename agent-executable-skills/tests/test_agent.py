"""Run the real graph with a deterministic model and real SSE tools, without API usage."""

import asyncio
import json
from pathlib import Path

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import PrivateAttr
import pytest

from business_skill_runner.agent.workflow import skill_view
from business_skill_runner.config import ConfigurationError, load_settings
from business_skill_runner.runner import run
from deepagents.backends import FilesystemBackend


class ScriptedModel(BaseChatModel):
    model_name: str = "scripted-model"
    _step: int = PrivateAttr(default=0)
    tamper: bool = False
    failure: str | None = None
    no_review: str | None = None

    @property
    def _llm_type(self):
        return "scripted"

    def _get_ls_params(self, **kwargs):
        return {"ls_provider": "fixture"}

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        step = self._step
        self._step += 1
        if self.failure:
            raise RuntimeError(self.failure)
        if self.no_review:
            args = {"response_type": self.no_review, "skill_name": None, "evidence_ref": None,
                    "result": {"status": "invented"} if step == 0 else None, "explanation": "Provide a supported task and record ID."}
            return ChatResult(generations=[ChatGeneration(message=AIMessage(content="", tool_calls=[{"id": str(step), "name": "AgentAnswer", "args": args}]))])
        if step < 2:
            name = "read_file"
            suffix = "SKILL.md" if step == 0 else "references/policy.md"
            args = {"file_path": "/skills/review-supplier-invoice/" + suffix}
        elif step == 2:
            name = "get_invoice_review_evidence"
            args = {"company_id": "DEMO-CO", "invoice_id": "INV-2005"}
        else:
            previous = messages[-1]
            if previous.artifact:
                value = previous.artifact["structured_content"]
            else:
                text = previous.content if isinstance(previous.content, str) else "".join(block["text"] for block in previous.content)
                value = json.loads(text)
            if step == 3:
                self._ref = value["evidence_ref"]
                name = "evaluate_supplier_invoice"
                args = {"evidence_ref": self._ref, "policy_version": "AP-001/1.0"}
            else:
                if self.tamper:
                    value["status"] = "hold"
                name = "AgentAnswer"
                args = {"response_type": "review", "skill_name": "review-supplier-invoice", "evidence_ref": self._ref,
                        "result": value, "explanation": "The configured checks passed; AP review is required."}
        answer = AIMessage(content="", tool_calls=[{"id": str(step), "name": name, "args": args}])
        return ChatResult(generations=[ChatGeneration(message=answer)])


def test_skill_backend_contains_only_runtime_markdown(tmp_path):
    skill_view(tmp_path)
    paths = list(tmp_path.rglob("*"))
    assert len([path for path in paths if path.name == "SKILL.md"]) == 3
    assert all(path.suffix == ".md" for path in paths if path.is_file())
    assert not any("examples" in path.parts or "scripts" in path.parts for path in paths)


def test_skill_backend_cannot_read_answers_or_escape_its_root(tmp_path):
    view = tmp_path / "view"
    view.mkdir()
    skill_view(view)
    (tmp_path / "private.txt").write_text("OUTSIDE-SENTINEL", encoding="utf-8")
    backend = FilesystemBackend(root_dir=view)
    with pytest.raises(ValueError, match="traversal"):
        backend.read("../private.txt")
    for path in ("/skills/review-supplier-onboarding/examples/cases.json", "/tests/test_policies.py"):
        result = backend.read(path)
        assert result.error is not None
        assert result.file_data is None


@pytest.mark.parametrize("tamper", [False, True])
def test_real_agent_graph_uses_tools_and_rejects_changed_decision(running_service, monkeypatch, tamper):
    model = ScriptedModel(tamper=tamper)
    monkeypatch.setattr("business_skill_runner.agent.workflow.create_chat_model", lambda _: model)
    settings = load_settings({"LLM_PROVIDER": "fixture", "LLM_MODEL": "scripted-model"}, mcp_url=running_service.url)

    async def scenario():
        return await run(settings, company_id="DEMO-CO", request="Review invoice INV-2005.")

    if tamper:
        with pytest.raises(ConfigurationError, match="changed"):
            asyncio.run(scenario())
    else:
        result = asyncio.run(scenario())
        assert result["result"]["status"] == "ready_for_review"
        assert len(result["audit"]["evaluations"]) == 1


@pytest.mark.parametrize("kind", ["clarification", "unsupported"])
def test_schema_repair_cannot_invent_a_business_result(running_service, monkeypatch, kind):
    model = ScriptedModel(no_review=kind)
    monkeypatch.setattr("business_skill_runner.agent.workflow.create_chat_model", lambda _: model)
    settings = load_settings({"LLM_PROVIDER": "fixture", "LLM_MODEL": "scripted-model"}, mcp_url=running_service.url)
    result = asyncio.run(run(settings, company_id="DEMO-CO", request="An unclear or unsupported request."))
    assert result["response_type"] == kind and result["result"] is None
    assert not result["audit"]["evaluations"]
    assert model._step == 2


@pytest.mark.parametrize("failure", ["authentication failure", "unsupported model", "rate limit"])
def test_model_failures_never_become_reviews(running_service, monkeypatch, failure):
    monkeypatch.setattr("business_skill_runner.agent.workflow.create_chat_model", lambda _: ScriptedModel(failure=failure))
    settings = load_settings({"LLM_PROVIDER": "fixture", "LLM_MODEL": "scripted-model"}, mcp_url=running_service.url)
    with pytest.raises(RuntimeError, match=failure):
        asyncio.run(run(settings, company_id="DEMO-CO", request="Review an invoice."))
