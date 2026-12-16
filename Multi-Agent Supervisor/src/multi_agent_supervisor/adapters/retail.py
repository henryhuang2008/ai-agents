from collections.abc import Iterable
from datetime import datetime
from enum import StrEnum
from typing import Protocol

from pydantic import Field, field_validator

from multi_agent_supervisor.contracts import Contract, Money


class RecordNotFound(LookupError):
    """Raised when an authorized business record cannot be found."""


class OrderStatus(StrEnum):
    PLACED = "placed"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"


class DeliveryStatus(StrEnum):
    IN_TRANSIT = "in_transit"
    DELIVERED = "delivered"
    DELIVERY_EXCEPTION = "delivery_exception"


class PaymentStatus(StrEnum):
    PAID = "paid"
    REFUNDED = "refunded"
    PAYMENT_FAILED = "payment_failed"


class OrderRecord(Contract):
    order_id: str = Field(min_length=1)
    customer_id: str = Field(min_length=1)
    status: OrderStatus
    sku: str = Field(min_length=1)
    quantity: int = Field(gt=0)
    total: Money


class DeliveryRecord(Contract):
    order_id: str = Field(min_length=1)
    status: DeliveryStatus
    carrier: str = Field(min_length=1)
    last_event_at: datetime
    estimated_arrival: datetime | None = None

    @field_validator("last_event_at", "estimated_arrival")
    @classmethod
    def require_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("Delivery timestamps must be timezone-aware.")
        return value


class InventoryRecord(Contract):
    sku: str = Field(min_length=1)
    available_quantity: int = Field(ge=0)
    estimated_arrival: datetime | None = None

    @field_validator("estimated_arrival")
    @classmethod
    def require_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("Inventory timestamps must be timezone-aware.")
        return value


class PaymentRecord(Contract):
    order_id: str = Field(min_length=1)
    amount: Money
    status: PaymentStatus
    prior_remedy: bool = False


class RetailDataAdapter(Protocol):
    def get_order(self, customer_id: str, order_id: str) -> OrderRecord: ...

    def get_delivery(self, customer_id: str, order_id: str) -> DeliveryRecord: ...

    def get_inventory(
        self, customer_id: str, order_id: str, sku: str
    ) -> InventoryRecord: ...

    def get_payment(self, customer_id: str, order_id: str) -> PaymentRecord: ...


class SyntheticRetailStore:
    """Read-only synthetic records with customer ownership enforced at lookup."""

    def __init__(
        self,
        orders: Iterable[OrderRecord],
        deliveries: Iterable[DeliveryRecord],
        inventory: Iterable[InventoryRecord],
        payments: Iterable[PaymentRecord],
    ) -> None:
        self._orders = {record.order_id: record for record in orders}
        self._deliveries = {record.order_id: record for record in deliveries}
        self._inventory = {record.sku: record for record in inventory}
        self._payments = {record.order_id: record for record in payments}

    def get_order(self, customer_id: str, order_id: str) -> OrderRecord:
        order = self._orders.get(order_id)
        if order is None or order.customer_id != customer_id:
            raise RecordNotFound("Order record not found.")
        return order

    def get_delivery(self, customer_id: str, order_id: str) -> DeliveryRecord:
        self.get_order(customer_id, order_id)
        delivery = self._deliveries.get(order_id)
        if delivery is None:
            raise RecordNotFound("Delivery record not found.")
        return delivery

    def get_inventory(
        self, customer_id: str, order_id: str, sku: str
    ) -> InventoryRecord:
        order = self.get_order(customer_id, order_id)
        if order.sku != sku:
            raise RecordNotFound("Inventory record not found.")
        inventory = self._inventory.get(sku)
        if inventory is None:
            raise RecordNotFound("Inventory record not found.")
        return inventory

    def get_payment(self, customer_id: str, order_id: str) -> PaymentRecord:
        self.get_order(customer_id, order_id)
        payment = self._payments.get(order_id)
        if payment is None:
            raise RecordNotFound("Payment record not found.")
        return payment
