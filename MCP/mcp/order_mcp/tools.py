"""Register mock tools on the FastMCP instance owned by the HTTP server."""

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import TypeAdapter

from order_mcp.mock_data import ORDERS, SHIPMENTS
from order_mcp.schemas import OrderId, OrderResult, ShipmentResult

_order_id_validator = TypeAdapter(OrderId)


def get_order(order_id: OrderId) -> OrderResult:
    """Look up a mock order's customer, item, order status, and shipment reference."""
    validated_id = _order_id_validator.validate_python(order_id)
    order = ORDERS.get(validated_id)
    if order is None:
        raise ValueError(f"Order {validated_id} was not found in the mock records.")
    return order


def get_shipment_status(order_id: OrderId) -> ShipmentResult:
    """Get mock tracking, delay reason, and estimated delivery; report unshipped orders."""
    order = get_order(order_id)
    if order.shipment_reference is None:
        return ShipmentResult(
            order_id=order.order_id,
            tracking_reference=None,
            status="not_shipped",
            delay_reason=None,
            estimated_delivery=None,
        )
    return SHIPMENTS[order.shipment_reference]


def register_tools(mcp: FastMCP) -> None:
    annotations = ToolAnnotations(readOnlyHint=True, idempotentHint=True)
    mcp.tool(annotations=annotations)(get_order)
    mcp.tool(annotations=annotations)(get_shipment_status)
