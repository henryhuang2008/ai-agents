from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError

from react_support.services.clock import BusinessClock, FixedClock
from react_support.services.errors import ServiceError
from react_support.services.orders import CustomerContext, OrderService
from react_support.services.repositories import FixtureRepositories, load_fixture_repositories
from react_support.tools.inventory import InventoryTools
from react_support.tools.orders import OrderTools
from react_support.tools.registry import ToolRegistry, create_read_only_registry


@pytest.fixture
def repositories(instant: datetime) -> FixtureRepositories:
    return load_fixture_repositories(
        clock=BusinessClock(FixedClock(instant), ZoneInfo("Asia/Shanghai"))
    )


@pytest.fixture
def registry(repositories: FixtureRepositories) -> ToolRegistry:
    return create_read_only_registry(repositories, context=CustomerContext(customer_id="CUST-001"))


def test_authorized_order_returns_typed_data_and_item_ids(
    repositories: FixtureRepositories,
) -> None:
    tools = OrderTools(
        OrderService(repositories.orders, context=CustomerContext(customer_id="CUST-001"))
    )
    result = tools.get_order("ORD-1001")
    assert result.ok
    assert result.data.order_id == "ORD-1001"
    assert result.data.customer_id == "CUST-001"
    assert result.data.items[0].item_id == "ITEM-1001-1"
    assert result.data.delivered_at.date() == date(2026, 12, 6)
    assert result.model_dump(mode="json")["data"]["items"][0]["product_id"] == "HP-001"


def test_unauthorized_order_never_returns_other_customer_data(registry: ToolRegistry) -> None:
    result = registry.execute("get_order", {"order_id": "ORD-1004"})
    assert not result.ok
    assert result.data is None
    assert result.error.code == "unauthorized"
    assert "CUST-002" not in result.model_dump_json()
    assert "ITEM-1004-1" not in result.model_dump_json()


def test_registry_identity_cannot_be_overridden_by_model(registry: ToolRegistry) -> None:
    result = registry.execute("get_order", {"order_id": "ORD-1004", "customer_id": "CUST-002"})
    assert not result.ok
    assert result.error.code == "invalid_arguments"
    assert result.data is None


def test_separate_customer_registries_do_not_share_identity(
    repositories: FixtureRepositories,
) -> None:
    first = create_read_only_registry(repositories, context=CustomerContext(customer_id="CUST-001"))
    second = create_read_only_registry(
        repositories, context=CustomerContext(customer_id="CUST-002")
    )
    assert not first.execute("get_order", {"order_id": "ORD-1004"}).ok
    assert second.execute("get_order", {"order_id": "ORD-1004"}).ok
    assert not second.execute("get_order", {"order_id": "ORD-1001"}).ok
    assert first.execute("get_order", {"order_id": "ORD-1001"}).ok


def test_unknown_order_has_explicit_missing_status(registry: ToolRegistry) -> None:
    result = registry.execute("get_order", {"order_id": "ORD-MISSING"})
    assert not result.ok
    assert result.error.code == "not_found"


def test_old_orders_remain_readable_without_hardcoded_eligibility(registry: ToolRegistry) -> None:
    result = registry.execute("get_order", {"order_id": "ORD-1002"})
    assert result.ok
    assert result.data["purchased_at"].startswith("2026-10-01")
    assert "eligible" not in result.data


def test_multi_item_order_and_resolution(repositories: FixtureRepositories) -> None:
    service = OrderService(repositories.orders, context=CustomerContext(customer_id="CUST-001"))
    order = service.get_order("ORD-1003")
    assert len(order.items) == 2
    with pytest.raises(ServiceError) as failure:
        service.resolve_item("ORD-1003")
    assert failure.value.error.code == "item_required"
    selected = service.resolve_item("ORD-1003", "ITEM-1003-2")
    assert selected.item.product_id == "USB-001"
    assert selected.item.quantity == 2
    assert selected.order.order_id == "ORD-1003"
    assert service.resolve_item("ORD-1001").item.item_id == "ITEM-1001-1"


@pytest.mark.parametrize(
    ("order_id", "item_id", "code"),
    [
        ("ORD-1001", "ITEM-MISSING", "item_not_found"),
        ("ORD-MISSING", None, "not_found"),
        ("ORD-1004", "ITEM-1004-1", "unauthorized"),
        ("ORD-1004", "ITEM-MISSING", "unauthorized"),
    ],
)
def test_item_resolution_checks_ownership_before_item_existence(
    order_id: str, item_id: str | None, code: str, repositories: FixtureRepositories
) -> None:
    service = OrderService(repositories.orders, context=CustomerContext(customer_id="CUST-001"))
    with pytest.raises(ServiceError) as failure:
        service.resolve_item(order_id, item_id)
    assert failure.value.error.code == code


def test_inventory_distinguishes_zero_stock_from_missing_data(
    registry: ToolRegistry, instant: datetime
) -> None:
    available = registry.execute("check_inventory", {"product_id": "HP-001"})
    empty = registry.execute("check_inventory", {"product_id": "USB-001"})
    unknown = registry.execute("check_inventory", {"product_id": "MIC-404"})
    assert available.ok and available.data["available_quantity"] == 12
    assert datetime.fromisoformat(available.data["checked_at"]) == instant
    assert empty.ok and empty.data["available_quantity"] == 0
    assert not unknown.ok and unknown.error.code == "not_found"


def test_delivery_is_a_labeled_estimate_with_region_and_business_date(
    registry: ToolRegistry,
) -> None:
    result = registry.execute("estimate_delivery", {"product_id": "HP-001", "region": " cn "})
    assert result.ok
    assert result.data["region"] == "CN"
    assert result.data["is_estimate"] is True
    assert result.data["earliest_date"] == "2026-12-09"
    assert result.data["latest_date"] == "2026-12-11"
    assert any("not guaranteed" in assumption for assumption in result.data["assumptions"])
    regional = registry.execute("estimate_delivery", {"product_id": "HP-001", "region": "SG"})
    assert regional.ok
    assert regional.data["earliest_date"] == "2026-12-10"
    assert regional.data["latest_date"] == "2026-12-13"


@pytest.mark.parametrize(
    ("product_id", "region", "code"),
    [
        ("USB-001", "CN", "out_of_stock"),
        ("MIC-404", "CN", "not_found"),
        ("HP-001", "UNSUPPORTED", "delivery_unavailable"),
    ],
)
def test_delivery_failures_never_invent_dates(
    product_id: str, region: str, code: str, registry: ToolRegistry
) -> None:
    result = registry.execute("estimate_delivery", {"product_id": product_id, "region": region})
    assert not result.ok
    assert result.data is None
    assert result.error.code == code


def test_delivery_uses_local_day_across_utc_midnight() -> None:
    clock = BusinessClock(
        FixedClock(datetime(2026, 12, 7, 17, tzinfo=UTC)), ZoneInfo("Asia/Shanghai")
    )
    repositories = load_fixture_repositories(clock=clock)
    tools = InventoryTools(repositories.inventory, repositories.delivery)
    result = tools.estimate_delivery("HP-001", "CN")
    assert result.ok
    assert result.data.earliest_date == date(2026, 12, 10)
    assert result.data.latest_date == date(2026, 12, 12)
    assert result.data.generated_at == datetime(2026, 12, 7, 17, tzinfo=UTC)


def test_read_only_stock_cannot_be_changed_through_returned_contract(
    repositories: FixtureRepositories,
) -> None:
    inventory = repositories.inventory.get_inventory("HP-001")
    with pytest.raises(ValidationError):
        inventory.available_quantity = 999
    assert repositories.inventory.get_inventory("HP-001").available_quantity == 12


@pytest.mark.parametrize(
    ("error", "code", "retryable"),
    [
        (TimeoutError("private-error-body"), "timeout", True),
        (RuntimeError("private-error-body"), "internal_error", False),
    ],
)
def test_unexpected_repository_failures_are_safe(
    error: Exception, code: str, retryable: bool, repositories: FixtureRepositories
) -> None:
    class BrokenInventory:
        def get_inventory(self, product_id: str) -> None:
            raise error

    tools = InventoryTools(BrokenInventory(), repositories.delivery)
    result = tools.check_inventory("HP-001")
    assert not result.ok
    assert result.error.code == code
    assert result.error.retryable is retryable
    assert "private-error-body" not in result.model_dump_json()
