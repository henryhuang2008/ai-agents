"""Public schemas for the two read-only MCP tools."""

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

OrderId = Annotated[
    str,
    Field(strict=True, pattern=r"^[0-9]{5}$", description="Five-digit order ID, for example 10482"),
]


class OrderResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    order_id: OrderId
    customer_name: str
    item_summary: str
    status: Literal["processing", "shipped", "delivered"]
    shipment_reference: str | None


class ShipmentResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    order_id: OrderId
    tracking_reference: str | None
    status: Literal["delayed", "delivered", "not_shipped"]
    delay_reason: str | None
    estimated_delivery: date | None
