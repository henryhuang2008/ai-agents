"""Synthetic business data contracts, without return-eligibility rules."""

from datetime import date
from typing import Literal, Self

from pydantic import Field, model_validator

from react_support.models.schemas import ContractModel, NonEmptyStr, Timestamp


class OrderItem(ContractModel):
    item_id: NonEmptyStr
    product_id: NonEmptyStr
    product_name: NonEmptyStr
    category: NonEmptyStr
    quantity: int = Field(gt=0)


class Order(ContractModel):
    order_id: NonEmptyStr
    customer_id: NonEmptyStr
    status: Literal["placed", "shipped", "delivered", "cancelled"]
    region: NonEmptyStr
    items: tuple[OrderItem, ...] = Field(min_length=1)
    purchased_at: Timestamp
    delivered_at: Timestamp | None = None

    @model_validator(mode="after")
    def check_order(self) -> Self:
        if len({item.item_id for item in self.items}) != len(self.items):
            raise ValueError("Order item IDs must be unique within an order.")
        if self.status == "delivered" and self.delivered_at is None:
            raise ValueError("Delivered orders require a delivery timestamp.")
        if self.delivered_at is not None:
            if self.status != "delivered":
                raise ValueError("Only delivered orders may have a delivery timestamp.")
            if self.delivered_at < self.purchased_at:
                raise ValueError("Delivery cannot precede purchase.")
        return self


class Inventory(ContractModel):
    product_id: NonEmptyStr
    available_quantity: int = Field(ge=0)
    checked_at: Timestamp


class DeliveryEstimate(ContractModel):
    is_estimate: Literal[True] = True
    product_id: NonEmptyStr
    region: NonEmptyStr
    earliest_date: date
    latest_date: date
    generated_at: Timestamp
    assumptions: tuple[NonEmptyStr, ...] = ()

    @model_validator(mode="after")
    def check_range(self) -> Self:
        if self.latest_date < self.earliest_date:
            raise ValueError("Latest delivery date must not precede earliest delivery date.")
        return self
