from decimal import Decimal

import pytest
from bs4 import BeautifulSoup

from cot_research.experiments.evaluate import evaluate
from cot_research.datasets.extract import numeric
from cot_research.experiments.prompts import BASE, CHECKLIST, messages
from cot_research.experiments.runner import execute, run
from cot_research.config import ConfigurationError
from cot_research.models import Question
from cot_research.experiments.calculations import calculate, reconcile


def question():
    return Question(id="TEST-extraction", ticker="TEST", split="development", family="extraction",
                    prompt="Extract cash flow. Return value key ocf.", expected={"ocf":"125"}, tolerance="0.01",
                    period="2025-12-31", required_evidence=["TEST-CF"])


def packet():
    return {"period":"2025-12-31", "unit":"USD millions", "evidence":[{"id":"TEST-CF", "text":"Cash flow 125"}]}


def answer(value="125", unit="USD millions", period="2025-12-31"):
    return {"answer":"Reported cash flow.","values":{"ocf":value},"period":period,"unit":unit,"citations":["TEST-CF"],"limitations":"Limited evidence."}


def test_display_sign_is_distinct_from_taxonomy_sign():
    soup = BeautifulSoup('<table><tr><td>(<ix:nonfraction sign="" scale="6">12</ix:nonfraction>)</td></tr></table>',"html.parser")
    fact = soup.find("ix:nonfraction")
    assert numeric(fact, True) == -12_000_000
    assert numeric(fact, False) == 12_000_000


@pytest.mark.parametrize("options", [{"limit": 0}, {"limit": -1}, {"split": "unknown"}])
def test_batch_arguments_are_validated_before_loading_data_or_calling_a_model(tmp_path, options):
    with pytest.raises(ConfigurationError):
        run(tmp_path, **options)
    assert not (tmp_path / "results").exists()


def test_decimal_tool_and_reconciliation():
    assert calculate({"operation":"sum","values":["0.1","0.2"]}) == "0.3"
    assert calculate({"operation":"subtract","values":["125","100","20"]}) == "5"
    assert reconcile(Decimal(100),[Decimal(20),Decimal(5)],Decimal(125)) == 0
    with pytest.raises(ValueError):
        calculate({"operation":"sum","values":["NaN"]})
    with pytest.raises(ValueError):
        calculate({"operation":"eval","values":["1"]})


@pytest.mark.parametrize("value,unit,period,expected", [("125","USD millions","2025-12-31",True),
    ("126","USD millions","2025-12-31",False),("125","USD","2025-12-31",False),
    ("125","USD millions","2024-12-31",False)])
def test_evaluation_catches_wrong_numbers_units_and_periods(value,unit,period,expected):
    record={"run_id":"run","condition":"A","repetition":1,"status":"completed","answer":answer(value,unit,period)}
    assert evaluate(record, question(), packet())["numerical_pass"] == expected


def test_checklist_does_not_leak_into_baseline_or_evidence():
    prompts = {c:messages(question(),packet(),c) for c in "ABCD"}
    assert prompts["A"] == prompts["C"]
    assert prompts["B"] == prompts["D"]
    assert CHECKLIST not in prompts["A"][0]["content"]
    assert all(p[1] == prompts["A"][1] for p in prompts.values())
    assert "125" in prompts["A"][1]["content"]  # evidence, not hidden reference injection


def test_runner_completes_bounded_tool_roundtrip(config):
    import json
    class FakeGateway:
        calls = 0
        def complete(self, conversation, tools, label):
            self.calls += 1
            message = {"role":"assistant","content":None,"tool_calls":[{"id":"tool1","type":"function","function":{"name":"calculate","arguments":'{"operation":"sum","values":["100","25"]}'}}]} if self.calls == 1 else {"role":"assistant","content":json.dumps(answer())}
            return {"message":message,"provider_model":"mock","finish_reason":"tool_calls" if self.calls==1 else "stop",
                    "estimated_upper_cost_usd":"0", "latency_seconds":0,"prompt_tokens":1,"completion_tokens":1}
    record=execute(question(),packet(),"D",1,FakeGateway(),config,"frozen","mock")
    assert record["status"] == "completed"
    assert record["tool_results"][0]["result"] == "125"
    assert record["evaluation"]["numerical_pass"]
