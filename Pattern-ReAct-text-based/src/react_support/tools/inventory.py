"""Read-only stock checks and explicitly estimated delivery dates."""

from react_support.models.business_models import DeliveryEstimate, Inventory
from react_support.services.errors import ServiceError
from react_support.services.repositories import DeliveryRepository, InventoryRepository
from react_support.tools._common import observe
from react_support.tools.schemas import ToolResult


class InventoryTools:
    def __init__(self, inventory: InventoryRepository, delivery: DeliveryRepository) -> None:
        self._inventory = inventory
        self._delivery = delivery

    def check_inventory(self, product_id: str) -> ToolResult[Inventory]:
        return observe(lambda: self._require_inventory(product_id))

    def estimate_delivery(self, product_id: str, region: str) -> ToolResult[DeliveryEstimate]:
        return observe(lambda: self._estimate(product_id, region.strip().upper()))

    def _require_inventory(self, product_id: str) -> Inventory:
        inventory = self._inventory.get_inventory(product_id)
        if inventory is None:
            raise ServiceError(
                "not_found", "Inventory information is unavailable for this product."
            )
        return inventory

    def _estimate(self, product_id: str, region: str) -> DeliveryEstimate:
        inventory = self._require_inventory(product_id)
        if inventory.available_quantity == 0:
            raise ServiceError("out_of_stock", "No replacement stock is currently available.")
        estimate = self._delivery.get_estimate(product_id, region)
        if estimate is None:
            raise ServiceError(
                "delivery_unavailable",
                "No delivery estimate is available for this product and region.",
            )
        return estimate
