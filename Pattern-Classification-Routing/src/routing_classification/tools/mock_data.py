"""Synthetic fixtures only. No retrieval, API server, database, or writes."""

DEMO_CUSTOMER = "demo_customer"

ORDERS = {
    "ORD-1001": {
        "customer_id": DEMO_CUSTOMER,
        "order_id": "ORD-1001",
        "status": "shipped",
        "product_id": "PROD-001",
        "quantity": 1,
        "total_minor": 4999,
        "currency": "USD",
        "tracking_number": "DEMO-TRACK-1001",
    },
    "ORD-1002": {
        "customer_id": DEMO_CUSTOMER,
        "order_id": "ORD-1002",
        "status": "processing",
        "product_id": "PROD-002",
        "quantity": 2,
        "total_minor": 2598,
        "currency": "USD",
        "tracking_number": None,
    },
    "ORD-2001": {
        "customer_id": "another_customer",
        "order_id": "ORD-2001",
        "status": "delivered",
        "product_id": "PROD-002",
        "quantity": 1,
        "total_minor": 1299,
        "currency": "USD",
        "tracking_number": "DEMO-TRACK-2001",
    },
}

PRODUCTS = {
    "PROD-001": {
        "product_id": "PROD-001",
        "name": "Demo Keyboard",
        "price_minor": 4999,
        "currency": "USD",
        "in_stock": True,
        "features": ["USB-C", "compact layout"],
    },
    "PROD-002": {
        "product_id": "PROD-002",
        "name": "Demo Notebook",
        "price_minor": 1299,
        "currency": "USD",
        "in_stock": False,
        "features": ["A5 size", "160 pages"],
    },
}

POLICIES = {
    "returns": {
        "topic": "returns",
        "window_days": 30,
        "condition": "Unused items in original packaging.",
        "note": "A policy explanation does not create or approve a refund.",
    },
    "shipping": {
        "topic": "shipping",
        "processing_business_days": "1–2",
        "standard_delivery_business_days": "3–5",
        "note": "These are demo estimates, not a guarantee for a particular order.",
    },
    "warranty": {
        "topic": "warranty",
        "coverage_months": 12,
        "covers": "Manufacturing defects with proof of purchase.",
        "excludes": "Accidental damage and normal wear.",
    },
}
