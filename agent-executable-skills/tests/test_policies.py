"""All supplied cases and meaningful policy boundaries, without an LLM."""

import copy
from pathlib import Path
import json

import pytest

from business_skill_runner.config import PROJECT_ROOT
from business_skill_runner.policy.checks import evaluate


def cases():
    result = []
    for skill in ("review-supplier-onboarding", "review-purchase-request"):
        fixture = json.loads((PROJECT_ROOT / "skills" / skill / "examples/cases.json").read_text())
        for case in fixture["cases"]:
            data = {**copy.deepcopy(fixture["base_input"]), **copy.deepcopy(case["input_overrides"])}
            result.append(pytest.param(skill, data, case["expected"], id=skill + "/" + case["case_id"]))
    return result


@pytest.mark.parametrize("skill,data,expected", cases())
def test_supplied_policy_cases(skill, data, expected):
    result = evaluate(skill, data)
    assert result["status"] == expected["status"]
    assert result["next_owner"] == expected["next_owner"]
    assert {item["code"] for item in result["findings"]} == set(expected["finding_codes"])
    if "required_approver_role" in expected:
        assert result["required_approver_role"] == expected["required_approver_role"]


def invoice():
    return json.loads((PROJECT_ROOT / "skills/review-supplier-invoice/examples/receipt-shortfall.json").read_text())


@pytest.mark.parametrize("change,status,codes", [
    ({}, "hold", {"RECEIPT_SHORTFALL"}),
    ({"quantity": 80, "net_amount": "2000.00"}, "ready_for_review", set()),
    ({"quantity": 80, "net_amount": "1999.99"}, "hold", {"AMOUNT_MISMATCH"}),
    ({"quantity": 80, "net_amount": "2000.00", "previously_invoiced_quantity": 1}, "hold", {"RECEIPT_SHORTFALL"}),
    ({"prior_invoice_ids": [" inv-1042 "]}, "hold", {"DUPLICATE", "RECEIPT_SHORTFALL"}),
    ({"history_complete": False}, "needs_info", {"INCOMPLETE_HISTORY"}),
    ({"quantity": True}, "needs_info", {"INVALID_INPUT"}),
    ({"net_amount": "NaN"}, "needs_info", {"INVALID_INPUT"}),
    ({"currency": "EUR"}, "needs_info", {"UNSUPPORTED_SCOPE"}),
])
def test_invoice_adapter_boundaries(change, status, codes):
    result = evaluate("review-supplier-invoice", {**invoice(), **change})
    assert result["status"] == status
    assert {item["code"] for item in result["findings"]} == codes


def test_unknown_screening_and_negative_budget_are_not_guessed_clean():
    data = json.loads((PROJECT_ROOT / "skills/review-supplier-onboarding/examples/cases.json").read_text())["base_input"]
    data.update(screening_status="unknown", screening_checked_on=None)
    result = evaluate("review-supplier-onboarding", data)
    assert {item["code"] for item in result["findings"]} == {"SCREENING_REQUIRED"}
    data = json.loads((PROJECT_ROOT / "skills/review-purchase-request/examples/cases.json").read_text())["base_input"]
    data.update(available_budget="-1.00")
    assert evaluate("review-purchase-request", data)["status"] == "hold"
    data.update(budget_complete=False)
    assert {item["code"] for item in evaluate("review-purchase-request", data)["findings"]} == {"BUDGET_UNCONFIRMED"}


@pytest.mark.parametrize("changes,expected", [
    ({"requested_total": "10000.01", "available_budget": "20000.00"}, "finance_director"),
    ({"requested_total": "1000.01"}, "department_head"),
    ({"requested_total": "1000.00"}, "line_manager"),
])
def test_approval_thresholds(changes, expected):
    data = json.loads((PROJECT_ROOT / "skills/review-purchase-request/examples/cases.json").read_text())["base_input"]
    result = evaluate("review-purchase-request", {**data, **changes})
    assert result["required_approver_role"] == expected
