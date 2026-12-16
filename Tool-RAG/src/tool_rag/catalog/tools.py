import json
from pathlib import Path
from typing import Optional

from langchain_core.tools import tool


FIXTURE_PATH = Path(__file__).resolve().parents[3] / "data" / "fixtures" / "orders.json"


def _load_order(order_id: str) -> tuple[Optional[dict], dict]:
    with FIXTURE_PATH.open("r", encoding="utf-8") as handle:
        orders = json.load(handle)
    order = orders.get(order_id)
    if order is None:
        return None, {
            "status": "unknown_order",
            "order_id": order_id,
            "message": "No record exists for this order.",
        }
    return order, {}


def _known(order_id: str) -> tuple[Optional[dict], Optional[dict]]:
    order, error = _load_order(order_id)
    return order, error if not order else None


@tool
def get_order_status(order_id: str) -> dict:
    """Get order status and fulfillment summary.
    Examples: Has my order been processed? What is my order status?
    """
    order, error = _known(order_id)
    if error:
        return error
    return {
        "status": "ok",
        "order_id": order_id,
        "order_status": order["status"],
        "fulfillment": order["fulfillment"],
    }


@tool
def track_shipment(order_id: str) -> dict:
    """Track shipment carrier and latest tracking event.
    Examples: Where is my package now? Has my parcel shipped? Track my delivery.
    """
    order, error = _known(order_id)
    if error:
        return error
    if not order["shipments"]:
        return {"status": "missing_record", "order_id": order_id, "message": "No shipment record is available."}
    shipment = order["shipments"][0]
    return {
        "status": "ok",
        "order_id": order_id,
        "carrier": shipment["carrier"],
        "tracking_number": shipment["tracking_number"],
        "latest_event": shipment["latest_event"],
        "event_at": shipment["event_at"],
    }


@tool
def get_delivery_estimate(order_id: str) -> dict:
    """Get estimated delivery window when available.
    Examples: What day is my package expected? When will it arrive? Delivery date?
    """
    order, error = _known(order_id)
    if error:
        return error
    if not order["shipments"]:
        return {"status": "unavailable", "order_id": order_id, "message": "A delivery date is not yet available."}
    return {
        "status": "ok",
        "order_id": order_id,
        "estimated_delivery": order["shipments"][0]["estimated_delivery"],
    }


@tool
def check_return_eligibility(order_id: str) -> dict:
    """Check whether items can be returned and the applicable deadline.
    Examples: Can I still return it? Am I eligible for a return? Return deadline?
    """
    order, error = _known(order_id)
    if error:
        return error
    return {"status": "ok", "order_id": order_id, **order["return_eligible"]}


@tool
def get_return_status(order_id: str) -> dict:
    """Get return IDs, item references, warehouse receipt status, and receipt date.
    Examples: Did the warehouse get my return? Was my return received? Return status?
    """
    order, error = _known(order_id)
    if error:
        return error
    if not order["returns"]:
        return {"status": "missing_record", "order_id": order_id, "message": "No return record exists."}
    return {"status": "ok", "order_id": order_id, "returns": order["returns"]}


@tool
def get_refund_status(order_id: str) -> dict:
    """Get refund state, linked return ID, amount, and estimated issue date.
    Examples: When will my refund be issued? Has the money gone back onto my card? Refund status?
    """
    order, error = _known(order_id)
    if error:
        return error
    if not order["refunds"]:
        return {"status": "missing_record", "order_id": order_id, "message": "No refund record exists."}
    refunds = order["refunds"]
    if len(refunds) > 1:
        return {
            "status": "ambiguous",
            "order_id": order_id,
            "message": "Multiple refunds exist. Identify the return ID or item.",
            "refunds": refunds,
        }
    return {"status": "ok", "order_id": order_id, "refund": refunds[0]}


@tool
def get_payment_status(order_id: str) -> dict:
    """Get payment authorization or capture status.
    Examples: Did my payment go through? Was I charged? Payment status?
    """
    order, error = _known(order_id)
    if error:
        return error
    return {"status": "ok", "order_id": order_id, "payment": order["payment"]}


@tool
def get_invoice_summary(order_id: str) -> dict:
    """Get invoice number, date, and total.
    Examples: What is my invoice number? Can I get my invoice? Invoice total?
    """
    order, error = _known(order_id)
    if error:
        return error
    if order["invoice"] is None:
        return {"status": "missing_record", "order_id": order_id, "message": "No invoice has been issued."}
    return {"status": "ok", "order_id": order_id, "invoice": order["invoice"]}


TOOL_CATALOG = [
    get_order_status,
    track_shipment,
    get_delivery_estimate,
    check_return_eligibility,
    get_return_status,
    get_refund_status,
    get_payment_status,
    get_invoice_summary,
]

TOOLS_BY_NAME = {tool_obj.name: tool_obj for tool_obj in TOOL_CATALOG}
