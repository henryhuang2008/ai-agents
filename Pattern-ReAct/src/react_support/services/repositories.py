"""Explicitly loaded, validated, read-only fixture repository adapters."""

from collections.abc import Callable, Hashable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal, Protocol, Self

from pydantic import Field, ValidationError, model_validator

from react_support.config import PROJECT_ROOT
from react_support.models.business_models import DeliveryEstimate, Inventory, Order
from react_support.models.schemas import ContractModel, NonEmptyStr, Timestamp
from react_support.services.clock import BusinessClock, Clock


class FixtureDataError(ValueError):
    """Fixture files are missing, invalid, or contain duplicate identifiers."""


class OrderRepository(Protocol):
    def get_order(self, order_id: str) -> Order | None: ...


class InventoryRepository(Protocol):
    def get_inventory(self, product_id: str) -> Inventory | None: ...


class DeliveryRepository(Protocol):
    def get_estimate(self, product_id: str, region: str) -> DeliveryEstimate | None: ...


class StockRecord(ContractModel):
    product_id: NonEmptyStr
    available_quantity: int = Field(ge=0)


class DeliveryRule(ContractModel):
    product_id: NonEmptyStr
    region: NonEmptyStr
    minimum_days: int = Field(ge=0)
    maximum_days: int = Field(ge=0)

    @model_validator(mode="after")
    def check_offsets(self) -> Self:
        if self.maximum_days < self.minimum_days:
            raise ValueError("Maximum delivery days must not precede minimum delivery days.")
        return self


class _OrdersFile(ContractModel):
    synthetic: Literal[True]
    reference_time: Timestamp
    orders: tuple[Order, ...] = Field(min_length=1)


class _InventoryFile(ContractModel):
    synthetic: Literal[True]
    inventory: tuple[StockRecord, ...] = Field(min_length=1)


class _DeliveryFile(ContractModel):
    synthetic: Literal[True]
    rules: tuple[DeliveryRule, ...] = Field(min_length=1)


class FixtureOrderRepository:
    def __init__(self, orders: Sequence[Order]) -> None:
        self._orders = _index_unique(orders, lambda order: order.order_id)

    def get_order(self, order_id: str) -> Order | None:
        return self._orders.get(order_id)


class FixtureInventoryRepository:
    def __init__(self, inventory: Sequence[StockRecord], *, clock: Clock) -> None:
        self._inventory = _index_unique(inventory, lambda record: record.product_id)
        self._clock = clock

    def get_inventory(self, product_id: str) -> Inventory | None:
        record = self._inventory.get(product_id)
        if record is None:
            return None
        return Inventory(
            product_id=record.product_id,
            available_quantity=record.available_quantity,
            checked_at=self._clock.now(),
        )


class FixtureDeliveryRepository:
    def __init__(self, rules: Sequence[DeliveryRule], *, clock: BusinessClock) -> None:
        self._rules = _index_unique(rules, lambda rule: (rule.product_id, rule.region))
        self._clock = clock

    def get_estimate(self, product_id: str, region: str) -> DeliveryEstimate | None:
        rule = self._rules.get((product_id, region))
        if rule is None:
            return None
        now = self._clock.now()
        return DeliveryEstimate(
            product_id=product_id,
            region=region,
            earliest_date=now.date() + timedelta(days=rule.minimum_days),
            latest_date=now.date() + timedelta(days=rule.maximum_days),
            generated_at=now,
            assumptions=(
                "Synthetic estimate in calendar days from the current demo business date.",
                "Assumes stock remains available; carrier arrival is not guaranteed.",
            ),
        )


@dataclass(frozen=True)
class FixtureRepositories:
    orders: OrderRepository
    inventory: InventoryRepository
    delivery: DeliveryRepository
    reference_time: datetime


def load_fixture_repositories(
    *,
    clock: BusinessClock,
    fixture_dir: Path = PROJECT_ROOT / "data" / "fixtures",
) -> FixtureRepositories:
    """Load synthetic fixtures only when called, never during module import.

    Missing stock and delivery rows are allowed for explicit missing-data scenarios.
    This adapter exposes no write operation and does not calculate policy eligibility.
    """
    if not fixture_dir.is_absolute():
        fixture_dir = PROJECT_ROOT / fixture_dir
    orders = _load(_OrdersFile, fixture_dir / "orders.json")
    inventory = _load(_InventoryFile, fixture_dir / "inventory.json")
    delivery = _load(_DeliveryFile, fixture_dir / "delivery_estimates.json")
    return FixtureRepositories(
        orders=FixtureOrderRepository(orders.orders),
        inventory=FixtureInventoryRepository(inventory.inventory, clock=clock),
        delivery=FixtureDeliveryRepository(delivery.rules, clock=clock),
        reference_time=orders.reference_time,
    )


def load_fixture_stock(
    fixture_dir: Path = PROJECT_ROOT / "data" / "fixtures",
) -> tuple[StockRecord, ...]:
    """Explicit seed for a new SQLite ledger; initialization never replenishes it."""
    if not fixture_dir.is_absolute():
        fixture_dir = PROJECT_ROOT / fixture_dir
    return _load(_InventoryFile, fixture_dir / "inventory.json").inventory


def _load[T: ContractModel](schema: type[T], path: Path) -> T:
    try:
        return schema.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValidationError):
        raise FixtureDataError(
            f"Cannot load synthetic fixture file {path.name}; check availability and format."
        ) from None


def _index_unique[T](records: Sequence[T], key: Callable[[T], Hashable]) -> dict[Hashable, T]:
    result: dict[Hashable, T] = {}
    for record in records:
        identity = key(record)
        if identity in result:
            raise FixtureDataError("Synthetic fixture records contain duplicate identifiers.")
        result[identity] = record
    return result
