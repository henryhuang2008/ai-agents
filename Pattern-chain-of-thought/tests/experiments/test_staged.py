import copy
import json
import shutil
from decimal import Decimal
from pathlib import Path

import pytest

from cot_research.config import ConfigurationError
from cot_research.experiments.freeze import frozen_files
from cot_research.experiments.report import report
from cot_research.experiments.staged.plan_executor import StageValidationError, execute_plan
from cot_research.experiments.staged.models import CalculationPlan
from cot_research.experiments.staged.prompt_loader import load_templates
from cot_research.experiments.staged.workflow import execute_staged
from cot_research.llm.budget import BudgetExceeded
from cot_research.models import Question
from cot_research.storage import read_json, write_json


@pytest.fixture
def staged_root(tmp_path):
    source = Path(__file__).parents[2] / "prompts/staged"
    shutil.copytree(source, tmp_path / "prompts/staged")
    return tmp_path


def question():
    return Question(id="TEST-reconciliation", ticker="TEST", split="development", family="reconciliation",
                    prompt="Reconcile adjustment totals and residual. Keys: adjustments_current, adjustments_prior, residual_current.",
                    expected={"adjustments_current": "25", "adjustments_prior": "10", "residual_current": "0"},
                    tolerance="0.01", period="2025-12-31", required_evidence=["TEST-CF"])


def packet():
    return {"company": "TEST", "period": "2025-12-31", "prior_period": "2024-12-31", "unit": "USD millions",
            "evidence": [{"id": "TEST-CF", "columns": ["line", "2025-12-31", "2024-12-31"],
                          "rows": [["Net income", "100", "80"], ["Depreciation", "25", "10"], ["Operating cash flow", "125", "90"]]}]}


def outputs():
    return {
        "evidence": {"row_ids": ["TEST-CF:r0", "TEST-CF:r1", "TEST-CF:r2"], "narrative_ids": [], "limitations": []},
        "calculate": {"calculations": [
            {"key": "adjustments_current", "operation": "sum", "operands": ["TEST-CF:r1:2025-12-31"]},
            {"key": "adjustments_prior", "operation": "sum", "operands": ["TEST-CF:r1:2024-12-31"]},
            {"key": "residual_current", "operation": "subtract", "operands": ["TEST-CF:r2:2025-12-31", "TEST-CF:r0:2025-12-31", "adjustments_current"]}], "notes": []},
        "verify": {"verdict": "pass", "checks": [{"check": "Bridge reconciles", "status": "pass", "evidence_ids": ["TEST-CF"]}], "issues": []},
        "answer": {"answer": "Reported adjustments reconcile the source amounts.", "values": {
            "adjustments_current": 25, "adjustments_prior": 10, "residual_current": 0},
            "period": "2025-12-31", "unit": "USD millions", "citations": ["TEST-CF"], "limitations": "No expert interpretation review."},
    }


class FakeGateway:
    def __init__(self, responses=None, budget_stop_at=None):
        self.responses = responses or outputs()
        self.requests = []
        self.budget_stop_at = budget_stop_at
        self.observed_model = None

    def complete(self, messages, tools, label):
        stage = label.rsplit(":", 1)[-1]
        self.requests.append({"stage": stage, "messages": messages})
        assert tools is None
        if stage == self.budget_stop_at:
            raise BudgetExceeded("Test budget exhausted")
        return {"message": {"role": "assistant", "content": json.dumps(self.responses[stage])},
                "finish_reason": "stop", "provider_model": "mock", "prompt_tokens": 10,
                "completion_tokens": 10, "latency_seconds": 0.01, "estimated_upper_cost_usd": "0.001"}


def execute(root, config, client=None, **kwargs):
    return execute_staged(question(), packet(), 1, client or FakeGateway(), config, "frozen", root, mode="mock", **kwargs)


def test_four_stages_have_separate_prompts_and_python_results(staged_root, config):
    client = FakeGateway()
    checkpoints = []
    result = execute(staged_root, config, client, checkpoint=lambda state: checkpoints.append(copy.deepcopy(state)))
    assert result["status"] == "completed"
    assert [r["stage"] for r in client.requests] == ["evidence", "calculate", "verify", "answer"]
    assert len({r["messages"][0]["content"] for r in client.requests}) == 4
    assert result["tool_results"][-1]["resolved_values"] == ["125", "100", "25"]
    assert result["tool_results"][-1]["result"] == "0"
    assert all(c["passed"] for c in result["checks"])
    assert result["evaluation"]["numerical_pass"]
    assert checkpoints[-1]["status"] == "completed"


def test_reference_answers_are_never_sent_to_the_model(staged_root, config):
    q = question()
    q.expected["adjustments_current"] = Decimal("7777777777777")
    client = FakeGateway()
    result = execute_staged(q, packet(), 1, client, config, "frozen", staged_root, mode="mock")
    assert "7777777777777" not in json.dumps(client.requests)
    assert result["status"] == "completed"
    assert not result["evaluation"]["numerical_pass"]


def test_unknown_source_row_stops_before_calculation(staged_root, config):
    responses = outputs(); responses["evidence"]["row_ids"] = ["invented-row"]
    client = FakeGateway(responses)
    result = execute(staged_root, config, client)
    assert result["status"] == "invalid_answer"
    assert len(client.requests) == 1


def test_numeric_literals_cannot_be_used_as_calculation_operands(staged_root, config):
    responses = outputs(); responses["calculate"]["calculations"][0]["operands"] = ["25"]
    client = FakeGateway(responses)
    result = execute(staged_root, config, client)
    assert result["status"] == "invalid_answer"
    assert len(client.requests) == 2


def test_failed_verification_prevents_final_model_call(staged_root, config):
    responses = outputs(); responses["verify"]["verdict"] = "revise"
    client = FakeGateway(responses)
    result = execute(staged_root, config, client)
    assert result["status"] == "verification_failed"
    assert len(client.requests) == 3
    assert "answer" not in result


def test_verifier_may_cite_visible_row_and_fact_ids(staged_root, config):
    responses = outputs()
    responses["verify"]["checks"][0]["evidence_ids"] = ["TEST-CF:r1", "TEST-CF:r1:2025-12-31"]
    assert execute(staged_root, config, FakeGateway(responses))["status"] == "completed"


def test_verifier_cannot_cite_invented_fact_ids(staged_root, config):
    responses = outputs()
    responses["verify"]["checks"][0]["evidence_ids"] = ["TEST-CF:r999:2025-12-31"]
    client = FakeGateway(responses)
    result = execute(staged_root, config, client)
    assert result["status"] == "verification_failed"
    assert len(client.requests) == 3


@pytest.mark.parametrize("change", ["value", "unit", "citation"])
def test_final_answer_must_match_executed_results_and_sources(staged_root, config, change):
    responses = outputs()
    if change == "value":
        responses["answer"]["values"]["adjustments_current"] = 26
    elif change == "unit":
        responses["answer"]["unit"] = "USD"
    else:
        responses["answer"]["citations"] = ["invented-source"]
    assert execute(staged_root, config, FakeGateway(responses))["status"] == "verification_failed"


def test_budget_stop_keeps_completed_stage_checkpoint(staged_root, config):
    client = FakeGateway(budget_stop_at="calculate")
    result = execute(staged_root, config, client)
    assert result["status"] == "budget_stopped"
    assert result["stages"][0]["status"] == "completed"
    assert len(result["calls"]) == 1
    assert result["estimated_upper_cost_usd"] == "0.001"


def test_interrupted_run_reuses_completed_stage_without_repaying(staged_root, config):
    saved = []
    def interrupt(state):
        saved.append(copy.deepcopy(state))
        if len(state["stages"]) == 1 and state["stages"][0]["status"] == "completed":
            raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        execute(staged_root, config, checkpoint=interrupt)
    resumed = FakeGateway()
    result = execute(staged_root, config, resumed, resume=saved[-1])
    assert result["status"] == "completed"
    assert [r["stage"] for r in resumed.requests] == ["calculate", "verify", "answer"]
    assert len(result["calls"]) == 4
    assert result["estimated_upper_cost_usd"] == "0.004"


def test_max_abs_preserves_the_signed_driver_value():
    plan = CalculationPlan.model_validate({"calculations": [{"key": "largest", "operation": "max_abs", "operands": ["negative", "positive"]}]})
    values, trace = execute_plan(plan, {"negative": {"value": "-4"}, "positive": {"value": "3"}}, ["largest"])
    assert values == {"largest": "-4"}


def test_forward_calculation_references_are_rejected():
    plan = CalculationPlan.model_validate({"calculations": [{"key": "first", "operation": "sum", "operands": ["future"]}]})
    with pytest.raises(StageValidationError):
        execute_plan(plan, {}, ["first"])


def test_prompt_files_are_included_in_freeze_hashes(staged_root, config, monkeypatch):
    write_json(staged_root / "config/experiment.json", config)
    (staged_root / "pyproject.toml").write_text("# fixture")
    monkeypatch.setenv("EXPERIMENT_CONFIG", "config/experiment.json")
    before = frozen_files(staged_root)
    path = staged_root / "prompts/staged/01-evidence.md"
    path.write_text(path.read_text() + "\nChanged instruction.\n")
    after = frozen_files(staged_root)
    assert before["prompts/staged/01-evidence.md"] != after["prompts/staged/01-evidence.md"]


def test_missing_prompt_is_an_explicit_configuration_error(tmp_path):
    with pytest.raises(ConfigurationError, match="prompt"):
        load_templates(tmp_path)


def test_report_separates_staged_runs_and_writes_readable_trace(staged_root, config, monkeypatch):
    config.update(workflow="staged", experiment_id="staged-test")
    write_json(staged_root / "config/staged.json", config)
    write_json(staged_root / "data/benchmark/questions.json", [question().model_dump(mode="json")])
    monkeypatch.setenv("EXPERIMENT_CONFIG", "config/staged.json")
    result = execute(staged_root, config)
    write_json(staged_root / "results/staged-test" / (result["run_id"] + ".json"), result)
    summary = report(staged_root)
    assert summary["scheduled"] == 3
    assert summary["conditions"] == ["S"]
    assert summary["comparisons"] == []
    trace = staged_root / "results/staged-test/traces" / (result["run_id"] + ".md")
    assert "Executed in Python" in trace.read_text(encoding="utf-8")


def test_batch_runs_one_selected_staged_question_and_skips_completed_work(staged_root, config, monkeypatch):
    from cot_research.experiments import runner as batch
    from cot_research.experiments.freeze import freeze
    config.update(workflow="staged", experiment_id="batch-staged", repetitions=1,
                  companies=[{"ticker": "TEST", "cik": 1, "split": "development"}])
    write_json(staged_root / "config/staged.json", config)
    (staged_root / "pyproject.toml").write_text("# fixture")
    questions = [question().model_copy(update={"id": f"TEST-{family}", "family": family}).model_dump(mode="json")
                 for family in ["extraction", "reconciliation", "attribution", "interpretation", "sufficiency"]]
    write_json(staged_root / "data/benchmark/questions.json", questions)
    write_json(staged_root / "data/benchmark/packets/TEST.json", packet())
    monkeypatch.setenv("EXPERIMENT_CONFIG", "config/staged.json")
    freeze(staged_root)
    client = FakeGateway()
    class Ledger:
        def total(self):
            return Decimal("0.004")
    monkeypatch.setattr(batch, "create_gateway", lambda root, cfg: (client, Ledger()))
    first = batch.run(staged_root, "development", 1, question_id="TEST-reconciliation")
    assert first["counts"] == {"completed": 1}
    assert len(client.requests) == 4
    second = batch.run(staged_root, "development", question_id="TEST-reconciliation")
    assert second["scheduled_new"] == 0
    assert len(client.requests) == 4
