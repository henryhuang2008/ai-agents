"""Order access bound to the trusted caller's customer identity."""

from dataclasses import dataclass

from react_support.models.business_models import Order, OrderItem
from react_support.models.schemas import ContractModel, NonEmptyStr
from react_support.services.errors import ServiceError
from react_support.services.repositories import OrderRepository


class CustomerContext(ContractModel):
    customer_id: NonEmptyStr


@dataclass(frozen=True)
class OrderSelection:
    order: Order
    item: OrderItem


class OrderService:
    def __init__(self, repository: OrderRepository, *, context: CustomerContext) -> None:
        self._repository = repository
        self._context = context

    def get_order(self, order_id: str) -> Order:
        order = self._repository.get_order(order_id)
        if order is None:
            raise ServiceError("not_found", "No order was found for the supplied order ID.")
        if order.customer_id != self._context.customer_id:
            raise ServiceError(
                "unauthorized", "This order is not available to the current customer."
            )
        return order

    def resolve_item(self, order_id: str, item_id: str | None = None) -> OrderSelection:
        """Authorize the order before looking up an explicitly selected item."""
        order = self.get_order(order_id)
        if item_id is None:
            if len(order.items) != 1:
                raise ServiceError("item_required", "Specify an item ID for this multi-item order.")
            return OrderSelection(order, order.items[0])
        for item in order.items:
            if item.item_id == item_id:
                return OrderSelection(order, item)
        raise ServiceError("item_not_found", "The selected item was not found in this order.")
