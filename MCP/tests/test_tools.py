"""Business behavior: mock facts, validation, missing records, and shipment resolution."""

from datetime import date

import pytest
from pydantic import ValidationError

from order_mcp.mock_data import ORDERS, SHIPMENTS
from order_mcp.tools import get_order, get_shipment_status


def test_delayed_order_and_shipment_agree():
    order = get_order("10482")
    shipment = get_shipment_status("10482")
    assert order.status == "shipped"
    assert order.shipment_reference == shipment.tracking_reference
    assert shipment.status == "delayed"
    assert shipment.delay_reason == "Severe weather at the regional sorting center."
    assert shipment.estimated_delivery == date(2026, 12, 16)


def test_delivered_order_has_no_future_estimate():
    assert get_order("10483").status == "delivered"
    shipment = get_shipment_status("10483")
    assert shipment.status == "delivered"
    assert shipment.estimated_delivery is None
    assert shipment.delay_reason is None


def test_unshipped_order_is_a_valid_result():
    assert get_order("10484").shipment_reference is None
    shipment = get_shipment_status("10484")
    assert shipment.status == "not_shipped"
    assert shipment.tracking_reference is None
    assert shipment.estimated_delivery is None


@pytest.mark.parametrize("lookup", [get_order, get_shipment_status])
def test_unknown_order_is_an_error(lookup):
    with pytest.raises(ValueError, match="Order 99999 was not found"):
        lookup("99999")


@pytest.mark.parametrize("order_id", ["", "1048", "104820", "#10482", "abcde"])
def test_invalid_order_id_is_rejected(order_id: str):
    with pytest.raises(ValidationError):
        get_order(order_id)


def test_mock_order_and_shipment_references_are_consistent():
    for order in ORDERS.values():
        if order.shipment_reference is not None:
            assert SHIPMENTS[order.shipment_reference].order_id == order.order_id
