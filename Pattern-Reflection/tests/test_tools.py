from decimal import Decimal

import pytest

from reflection_agent.core.schemas import OrderResult, SupportResult
from reflection_agent.integrations.mock_support import MOCK_ORDERS, check_support_options, get_order


def options(order_id="ORD1002", problem="unknown"):
    result = SupportResult.model_validate(
        check_support_options.invoke(
            {
                "order_id": order_id,
                "reported_problem": problem,
            }
        )
    )
    return {o.kind: o for o in result.options}


def test_lookup_normalizes_id_and_returns_independent_data():
    result = get_order.invoke({"order_id": " ord1002 "})
    assert result["source"] == "mock_tool"
    result["order"]["protection"] = "none"
    assert get_order.invoke({"order_id": "ORD1002"})["order"]["protection"] == "plus"


def test_unknown_order_has_no_fallback():
    assert OrderResult.model_validate(get_order.invoke({"order_id": "absent"})).found is False
    result = check_support_options.invoke({"order_id": "absent"})
    assert result["found"] is False and result["options"] == []


@pytest.mark.parametrize(
    ("age", "kind", "eligible"),
    [
        (30, "return_request", True),
        (31, "return_request", False),
        (365, "warranty_assessment", True),
        (366, "warranty_assessment", False),
        (730, "protection_assessment", True),
        (731, "protection_assessment", False),
    ],
)
def test_inclusive_boundaries(monkeypatch, age, kind, eligible):
    order = MOCK_ORDERS["ORD1002"].model_copy(
        update={
            "delivery_age_days": age,
            "condition": "unopened",
            "original_packaging": True,
        }
    )
    monkeypatch.setitem(MOCK_ORDERS, "ORD1002", order)
    assert options()[kind].eligible is eligible


def test_unknown_is_not_ineligible_and_claim_cannot_override_recorded_data(monkeypatch):
    order = MOCK_ORDERS["ORD1002"].model_copy(update={"damage_type": None})
    monkeypatch.setitem(MOCK_ORDERS, "ORD1002", order)
    assert options(problem="mechanical_failure")["warranty_assessment"].eligible is None
    assert options()["return_request"].eligible is False
    assert "recorded_mechanical_failure" in options()["warranty_assessment"].missing_fields


def test_return_and_limit_are_mock_tool_facts():
    assert options("ORD1003")["return_request"].eligible is True
    result = SupportResult.model_validate(check_support_options.invoke({"order_id": "ORD1004"}))
    assert result.refund_limit == Decimal("500")
    assert MOCK_ORDERS["ORD1004"].price == Decimal("1200")
