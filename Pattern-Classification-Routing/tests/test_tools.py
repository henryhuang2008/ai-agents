"""Mock tools have strict inputs, fixed scope, and no writable state."""

import pytest
from pydantic import ValidationError

from routing_classification.tools.orders import get_order
from routing_classification.tools.products import get_product
from routing_classification.tools.support import get_support_policy


def test_order_data_is_synthetic_scoped_and_copied() -> None:
    result = get_order.invoke({"order_id": "ORD-1001"})
    assert result["status"] == "ok" and result["data"]["status"] == "shipped"
    assert "customer_id" not in result["data"]
    result["data"]["status"] = "changed"
    assert get_order.invoke({"order_id": "ORD-1001"})["data"]["status"] == "shipped"
    assert get_order.invoke({"order_id": "ORD-2001"}) == get_order.invoke({"order_id": "ORD-9999"})


def test_product_and_policy_have_real_mock_facts() -> None:
    product = get_product.invoke({"product_id": "PROD-001"})
    assert product["data"]["price_minor"] == 4999
    assert get_product.invoke({"product_id": "PROD-002"})["data"]["in_stock"] is False
    assert get_product.invoke({"product_id": "PROD-999"})["status"] == "not_found"
    assert get_support_policy.invoke({"topic": "returns"})["data"]["window_days"] == 30


@pytest.mark.parametrize(
    "arguments",
    [
        {},
        {"order_id": 1001},
        {"order_id": "ORD-12"},
        {"order_id": "../secret"},
        {"order_id": "ORD-1001", "customer_id": "another_customer"},
        {"order_id": "ORD-1001", "url": "http://example.com"},
    ],
)
def test_order_tool_rejects_invalid_arguments(arguments: dict) -> None:
    with pytest.raises(ValidationError):
        get_order.invoke(arguments)


@pytest.mark.parametrize("topic", ["refund_now", "", "RETURNS"])
def test_policy_tool_rejects_unsupported_topics(topic: str) -> None:
    with pytest.raises(ValidationError):
        get_support_policy.invoke({"topic": topic})


def test_product_requires_the_exact_identifier_format() -> None:
    with pytest.raises(ValidationError):
        get_product.invoke({"product_id": "ORD-1001"})
