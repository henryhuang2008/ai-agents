from datetime import UTC, datetime
from hashlib import sha256
from zoneinfo import ZoneInfo

from react_support.config import PROJECT_ROOT
from react_support.services.clock import BusinessClock, FixedClock
from react_support.services.orders import CustomerContext
from react_support.services.repositories import load_fixture_repositories
from react_support.tools.registry import create_read_only_registry


def test_fixture_backed_support_read_workflow_does_not_modify_data() -> None:
    paths = tuple((PROJECT_ROOT / "data/fixtures").glob("*.json"))
    before = {path: sha256(path.read_bytes()).hexdigest() for path in paths}
    clock = BusinessClock(
        FixedClock(datetime(2026, 12, 7, 10, tzinfo=UTC)), ZoneInfo("Asia/Shanghai")
    )
    repositories = load_fixture_repositories(clock=clock)
    registry = create_read_only_registry(
        repositories, context=CustomerContext(customer_id="CUST-001")
    )
    assert {description.name for description in registry.describe()} == {
        "get_order",
        "check_inventory",
        "estimate_delivery",
    }
    order = registry.execute("get_order", {"order_id": "ORD-1001"})
    assert order.ok
    product_id = order.data["items"][0]["product_id"]
    stock = registry.execute("check_inventory", {"product_id": product_id})
    delivery = registry.execute(
        "estimate_delivery", {"product_id": product_id, "region": order.data["region"]}
    )
    assert stock.ok and stock.data["available_quantity"] > 0
    assert delivery.ok and delivery.data["is_estimate"] is True
    assert delivery.data["earliest_date"] == "2026-12-09"
    assert not registry.execute("create_replacement", {"order_id": "ORD-1001"}).ok
    assert not registry.execute("get_return_policy", {"order_id": "ORD-1001"}).ok
    assert repositories.inventory.get_inventory(product_id).available_quantity == 12
    assert before == {path: sha256(path.read_bytes()).hexdigest() for path in paths}
