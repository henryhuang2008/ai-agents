import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field


class Order(BaseModel):
    order_id: str
    status: Literal["processing", "shipped", "delivered", "cancelled"]
    item: str
    expected_delivery: str | None = None


class OrderLookupFailure(RuntimeError):
    """Raised for the fixture's deterministic provider/tool failure case."""


class OrderLookupInput(BaseModel):
    order_id: str = Field(min_length=1, description="The exact customer order identifier.")


def load_orders(path: Path | None = None) -> dict[str, Order]:
    fixture_path = path or Path(__file__).resolve().parents[5] / "mock_data" / "orders" / "orders.json"
    records = json.loads(fixture_path.read_text(encoding="utf-8"))
    return {record["order_id"]: Order.model_validate(record) for record in records}


def lookup_order(order_id: str, orders: dict[str, Order] | None = None) -> Order:
    if order_id == "ORDER-FAIL":
        raise OrderLookupFailure("Simulated order lookup failure")
    order = (orders or load_orders()).get(order_id)
    if order is None:
        raise KeyError(f"Unknown order: {order_id}")
    return order

