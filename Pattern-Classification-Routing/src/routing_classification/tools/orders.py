"""Read-only order tool with fixed demo-customer scope."""

from copy import deepcopy

from langchain_core.tools import tool
from pydantic import Field

from routing_classification.core.schemas import Contract
from routing_classification.tools.mock_data import DEMO_CUSTOMER, ORDERS


class OrderArguments(Contract):
    order_id: str = Field(pattern=r"^ORD-[0-9]{4,10}$", strict=True)


@tool(args_schema=OrderArguments)
def get_order(order_id: str) -> dict:
    """Read a synthetic order by its exact ORD- identifier for the configured demo customer."""
    order = ORDERS.get(order_id)
    if order is None or order["customer_id"] != DEMO_CUSTOMER:
        return {"status": "not_found", "message": "Order not found for the demo customer."}
    data = deepcopy(order)
    data.pop("customer_id")
    return {"status": "ok", "data": data}
