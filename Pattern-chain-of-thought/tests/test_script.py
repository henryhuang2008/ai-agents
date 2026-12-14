"""Offline checks for the custom-question Python script."""
import importlib.util
import io
import json
import shutil
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from cot_research.config import ConfigurationError
from cot_research.llm.budget import BudgetExceeded
from cot_research.storage import read_json, write_json


@pytest.fixture
def script(tmp_path, config, monkeypatch):
    spec = importlib.util.spec_from_file_location("run_project", Path(__file__).parents[1] / "run_project.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(module, "experiment_config", lambda root: config)
    shutil.copytree(Path(__file__).parents[1] / "prompts/staged", tmp_path / "prompts/staged")
    write_json(tmp_path / "data/benchmark/packets/MSFT.json", {
        "company": "MSFT", "period": "2025-06-30", "prior_period": "2024-06-30", "unit": "USD millions",
        "evidence": [{"id": "MSFT-CF", "columns": ["line", "2025-06-30", "2024-06-30"],
                      "rows": [["Operating cash flow", "125", "100"]]}],
    })
    return module


class FakeGateway:
    def __init__(self, citation="MSFT-CF", budget_stopped=False, numeric=True, verification_failed=False):
        self.messages = []
        self.stages = []
        self.closed = False
        self.citation = citation
        self.budget_stopped = budget_stopped
        self.numeric = numeric
        self.verification_failed = verification_failed
        self.client = SimpleNamespace(close=lambda: setattr(self, "closed", True))

    def complete(self, conversation, tools, label):
        self.messages.append(conversation.copy())
        stage = label.rsplit(":", 1)[-1]
        self.stages.append(stage)
        assert tools is None
        if self.budget_stopped:
            raise BudgetExceeded("Budget exhausted")
        responses = {
            "evidence": {"row_ids": ["MSFT-CF:r0"], "narrative_ids": [], "limitations": []},
            "calculate": {"calculations": [
                {"key": "ocf", "operation": "sum", "operands": ["MSFT-CF:r0:2025-06-30"]}
            ] if self.numeric else [], "notes": []},
            "verify": {"verdict": "revise" if self.verification_failed else "pass", "checks": [{
                "check": "Source value matches the calculation", "status": "fail" if self.verification_failed else "pass",
                "evidence_ids": ["MSFT-CF"]}], "issues": []},
            "answer": {
                "answer": "Operating cash flow was 125 million USD.", "values": {"ocf": "125"},
                "period": "2025-06-30", "unit": "USD millions", "citations": [self.citation],
                "limitations": "Only the supplied filing evidence was used.",
            },
        }
        if not self.numeric:
            responses["answer"].update(answer="The packet contains limited cash-flow evidence.", values={})
        message = {"role": "assistant", "content": json.dumps(responses[stage])}
        return {"message": message, "finish_reason": "stop", "provider_model": "mock",
                "estimated_upper_cost_usd": "0", "latency_seconds": 0, "prompt_tokens": 1, "completion_tokens": 1}


def connect(script, monkeypatch, gateway):
    monkeypatch.setattr(script, "create_gateway", lambda root, config: (
        gateway, SimpleNamespace(total=lambda: Decimal("0.001"))))


def test_custom_question_uses_four_staged_prompts_and_saves_an_unscored_answer(script, monkeypatch):
    gateway = FakeGateway()
    connect(script, monkeypatch, gateway)
    result = script.ask("What was operating cash flow?", ticker=" msft ")
    assert result["status"] == "completed"
    assert result["answer"]["values"] == {"ocf": "125"}
    assert gateway.stages == ["evidence", "calculate", "verify", "answer"]
    payload = json.loads(gateway.messages[0][1]["content"])
    assert payload["question"] == "What was operating cash flow?"
    assert payload["evidence_packet"]["evidence"][0]["id"] == "MSFT-CF"
    assert payload["required_value_keys"] is None
    assert json.loads(gateway.messages[1][1]["content"])["required_value_keys"] is None
    assert json.loads(gateway.messages[2][1]["content"])["calculated_values"] == {"ocf": "125"}
    assert json.loads(gateway.messages[3][1]["content"])["required_value_keys"] == ["ocf"]
    saved = read_json(Path(result["saved_to"]))
    assert saved["question"] == payload["question"]
    assert saved["benchmark_scored"] is False
    assert saved["workflow"] == "staged"
    assert saved["condition"] == "S"
    assert all(check["passed"] for check in saved["checks"])
    assert "evaluation" not in saved
    assert "freeze_hash" not in saved
    assert saved["tool_results"][0]["result"] == "125"
    assert Path(result["saved_to"]).parent == script.ROOT / "results/answers"
    report = Path(result["report_path"]).read_text(encoding="utf-8")
    assert "## Staged prompts, evidence, and results" in report
    for index, filename in enumerate(["01-evidence.md", "02-calculate.md", "03-verify.md", "04-answer.md"]):
        prompt = (script.ROOT / "prompts/staged" / filename).read_text(encoding="utf-8").strip()
        assert gateway.messages[index][0]["content"] == prompt
        assert prompt in report
        assert filename in report
    assert "What was operating cash flow?" in report
    assert "MSFT-CF:r0:2025-06-30" in report
    assert "Calculations executed in Python" in report
    assert '"result": "125"' in report
    assert gateway.closed
    assert not (script.ROOT / "results/.runner.lock").exists()


@pytest.mark.parametrize("question,ticker", [(" ", "MSFT"), ("Question", "../MSFT"), ("Question", "UNKNOWN")])
def test_invalid_input_is_rejected_before_gateway_creation(script, monkeypatch, question, ticker):
    monkeypatch.setattr(script, "create_gateway", lambda *args: pytest.fail("Must validate input before model setup"))
    with pytest.raises(ConfigurationError):
        script.ask(question, ticker)


def test_unknown_citations_are_not_presented_as_an_answer(script, monkeypatch):
    gateway = FakeGateway(citation="INVENTED")
    connect(script, monkeypatch, gateway)
    result = script.ask("What was operating cash flow?")
    assert result["status"] == "verification_failed"
    assert result["answer"] is None
    assert "citations" in result["error"]
    assert gateway.closed


def test_budget_stop_saves_details_and_releases_resources(script, monkeypatch):
    gateway = FakeGateway(budget_stopped=True)
    connect(script, monkeypatch, gateway)
    result = script.ask("What was operating cash flow?")
    assert result["status"] == "budget_stopped"
    assert result["answer"] is None
    assert Path(result["saved_to"]).is_file()
    report = Path(result["report_path"]).read_text(encoding="utf-8")
    assert "No validated final answer" in report
    assert "No successful model response was recorded for this stage." in report
    assert "01-evidence.md" in report
    assert gateway.closed
    assert not (script.ROOT / "results/.runner.lock").exists()


def test_editing_the_evidence_markdown_changes_the_prompt_sent_to_ai(script, monkeypatch):
    prompt_path = script.ROOT / "prompts/staged/01-evidence.md"
    prompt_path.write_text(prompt_path.read_text(encoding="utf-8") + "\nCustom evidence instruction.\n", encoding="utf-8")
    gateway = FakeGateway()
    connect(script, monkeypatch, gateway)
    result = script.ask("What was operating cash flow?")
    assert result["status"] == "completed"
    assert "Custom evidence instruction." in gateway.messages[0][0]["content"]
    assert "Custom evidence instruction." in Path(result["report_path"]).read_text(encoding="utf-8")


def test_qualitative_custom_question_can_have_no_numeric_outputs(script, monkeypatch):
    gateway = FakeGateway(numeric=False)
    connect(script, monkeypatch, gateway)
    result = script.ask("What are the limitations of this evidence?")
    assert result["status"] == "completed"
    assert result["answer"]["values"] == {}
    assert gateway.stages == ["evidence", "calculate", "verify", "answer"]
    assert read_json(Path(result["saved_to"]))["tool_results"] == []


def test_failed_verification_stops_before_final_answer_and_is_reported(script, monkeypatch):
    gateway = FakeGateway(verification_failed=True)
    connect(script, monkeypatch, gateway)
    result = script.ask("What was operating cash flow?")
    assert result["status"] == "verification_failed"
    assert result["answer"] is None
    assert gateway.stages == ["evidence", "calculate", "verify"]
    report = Path(result["report_path"]).read_text(encoding="utf-8")
    assert "03-verify.md" in report
    assert "FAIL: Verifier found no failed checks" in report
    assert "No validated final answer" in report
    assert gateway.closed


def test_main_prints_unicode_model_output_on_a_legacy_console(script, monkeypatch):
    output = io.BytesIO()
    console = io.TextIOWrapper(output, encoding="ascii")
    monkeypatch.setattr(script.sys, "stdout", console)
    monkeypatch.setattr(script, "ask", lambda *args: {
        "status": "completed", "saved_to": "results/answers/example.json", "report_path": "results/answers/example.md",
        "answer": {"answer": "Microsoft’s operating cash flow was $136,162 million.",
                   "values": {"ocf": "136162"}, "unit": "USD millions", "period": "2025-06-30",
                   "citations": ["MSFT-CF"], "limitations": "Reported for fiscal year 2025\u202fonly."},
    })
    assert script.main() == 0
    console.flush()
    printed = output.getvalue().decode("utf-8")
    assert "Microsoft’s operating cash flow" in printed
    assert "2025\u202fonly" in printed
    assert "Saved answer: results/answers/example.json" in printed
    assert "Report with prompts: results/answers/example.md" in printed


def test_report_can_be_generated_from_saved_json_without_model_calls(script, monkeypatch):
    path = script.ROOT / "results/answers/existing.json"
    write_json(path, {
        "status": "api_error", "question": "Saved question", "ticker": "MSFT",
        "messages": [{"role": "system", "content": "An original saved prompt with ```code``` in it."}],
        "calls": [], "tool_results": [], "error": "Provider rejected the request.",
    })
    original = path.read_bytes()
    monkeypatch.setattr(script, "create_gateway", lambda *args: pytest.fail("Reporting must not request a model"))
    report_path = script.report_from_file(path)
    report = report_path.read_text(encoding="utf-8")
    assert report_path == path.with_suffix(".md")
    assert path.read_bytes() == original
    assert "An original saved prompt with ```code``` in it." in report
    assert "````text" in report
    assert "Provider rejected the request." in report
