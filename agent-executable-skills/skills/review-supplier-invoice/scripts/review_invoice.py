"""Offline sample-policy checker. No third-party dependencies or external writes."""

import json
import re
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path


def review(data):
    result = {
        "policy_version": "AP-001/1.0",
        "invoice_id": data.get("invoice_id") if isinstance(data, dict) else None,
        "status": "needs_info",
        "findings": [],
        "next_owner": "ap_analyst",
        "source_refs": data.get("source_refs", {}) if isinstance(data, dict) else {},
    }

    def finding(code, detail):
        result["findings"].append({"code": code, "detail": detail})

    if not isinstance(data, dict):
        finding("INVALID_INPUT", "Input must be a JSON object.")
        return result

    errors = []
    for key in ("invoice_id", "supplier_id", "po_id", "item_id"):
        if not isinstance(data.get(key), str) or not data[key].strip():
            errors.append(key)
    for key in ("quantity", "ordered_quantity", "received_quantity", "previously_invoiced_quantity"):
        value = data.get(key)
        if type(value) is not int or value < (1 if key == "quantity" else 0):
            errors.append(key)
    for key in ("unit_price", "po_unit_price", "net_amount"):
        value = data.get(key)
        if not isinstance(value, str) or not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", value):
            errors.append(key)
    prior = data.get("prior_invoice_ids")
    if not isinstance(prior, list) or any(not isinstance(x, str) or not x.strip() for x in prior):
        errors.append("prior_invoice_ids")
    refs = data.get("source_refs")
    if not isinstance(refs, dict) or any(
        not isinstance(refs.get(key), str) or not refs[key].strip()
        for key in ("invoice", "purchase_order", "receipts", "prior_invoices")
    ):
        errors.append("source_refs")
    try:
        stamp = data["retrieved_at"]
        if not isinstance(stamp, str) or not stamp.endswith("Z"):
            raise ValueError
        datetime.fromisoformat(stamp)
    except (KeyError, TypeError, ValueError):
        errors.append("retrieved_at")
    if errors:
        finding("INVALID_INPUT", "Missing or invalid fields: " + ", ".join(errors))
        return result
    if data.get("history_complete") is not True:
        finding("INCOMPLETE_HISTORY", "Complete supplier invoice and PO receipt history is required.")
        return result
    if (data.get("currency") != "USD" or type(data.get("line_count")) is not int
            or data["line_count"] != 1
            or data.get("scope") != "single-line-goods-net-no-adjustments"):
        finding("UNSUPPORTED_SCOPE", "Use AP review for cases outside single-line USD goods without adjustments.")
        return result

    quantity = data["quantity"]
    price = Decimal(data["unit_price"])
    po_price = Decimal(data["po_unit_price"])
    net = Decimal(data["net_amount"])
    # Precision scales with input size; never round a money comparison implicitly.
    from decimal import localcontext
    with localcontext() as context:
        context.prec = max(28, len(str(quantity)) + len(data["unit_price"]) + 4)
        expected = quantity * price
    if data["invoice_id"].strip().casefold() in {x.strip().casefold() for x in prior}:
        finding("DUPLICATE", "Invoice ID already appears in supplier-scoped prior invoices.")
    if net != expected:
        finding("AMOUNT_MISMATCH", f"Net amount {net} differs from quantity times unit price {expected}.")
    if price != po_price:
        finding("PRICE_MISMATCH", f"Invoice unit price {price} differs from PO unit price {po_price}.")
    cumulative = quantity + data["previously_invoiced_quantity"]
    if cumulative > data["ordered_quantity"]:
        finding("PO_EXCEEDED", f"Cumulative invoiced quantity {cumulative} exceeds ordered quantity {data['ordered_quantity']}.")
    if cumulative > data["received_quantity"]:
        finding("RECEIPT_SHORTFALL", f"Cumulative invoiced quantity {cumulative} exceeds received quantity {data['received_quantity']}.")

    codes = {item["code"] for item in result["findings"]}
    result["status"] = "hold" if codes else "ready_for_review"
    if codes & {"DUPLICATE", "AMOUNT_MISMATCH"}:
        result["next_owner"] = "ap_analyst"
    elif codes & {"PRICE_MISMATCH", "PO_EXCEEDED"}:
        result["next_owner"] = "purchasing"
    elif codes:
        result["next_owner"] = "receiving"
    else:
        result["next_owner"] = "ap_approver"
    return result


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python review_invoice.py <input.json>")
    try:
        payload = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        sys.exit(f"Cannot read input: {error}")
    print(json.dumps(review(payload), indent=2))
