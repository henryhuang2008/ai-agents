"""Read-only order lookup with trusted ownership checks."""

from react_support.models.business_models import Order
from react_support.services.orders import OrderService
from react_support.tools._common import observe
from react_support.tools.schemas import ToolResult


class OrderTools:
    def __init__(self, orders: OrderService) -> None:
        self._orders = orders

    def get_order(self, order_id: str) -> ToolResult[Order]:
        return observe(lambda: self._orders.get_order(order_id))
