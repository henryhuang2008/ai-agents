"""Fixed demonstration records; all names, tracking IDs, and dates are fictional."""

from datetime import date

from order_mcp.schemas import OrderResult, ShipmentResult

ORDERS: dict[str, OrderResult] = {
    "10482": OrderResult(
        order_id="10482",
        customer_name="Jane Chen",
        item_summary="1 mechanical keyboard",
        status="shipped",
        shipment_reference="MOCK-10482",
    ),
    "10483": OrderResult(
        order_id="10483",
        customer_name="Alex Lee",
        item_summary="1 USB-C hub",
        status="delivered",
        shipment_reference="MOCK-10483",
    ),
    "10484": OrderResult(
        order_id="10484",
        customer_name="Sam Wu",
        item_summary="1 monitor stand",
        status="processing",
        shipment_reference=None,
    ),
}

SHIPMENTS: dict[str, ShipmentResult] = {
    "MOCK-10482": ShipmentResult(
        order_id="10482",
        tracking_reference="MOCK-10482",
        status="delayed",
        delay_reason="Severe weather at the regional sorting center.",
        estimated_delivery=date(2026, 12, 16),
    ),
    "MOCK-10483": ShipmentResult(
        order_id="10483",
        tracking_reference="MOCK-10483",
        status="delivered",
        delay_reason=None,
        estimated_delivery=None,
    ),
}
