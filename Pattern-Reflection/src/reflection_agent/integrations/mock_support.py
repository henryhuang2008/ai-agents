"""Read-only LangChain tools backed by fictional, date-independent records."""

from decimal import Decimal
from typing import Any

from langchain_core.tools import tool

from reflection_agent.core.schemas import (
    OptionKind,
    Order,
    OrderResult,
    Problem,
    SupportOption,
    SupportResult,
)

RETURN_DAYS = 30
WARRANTY_DAYS = 365
PROTECTION_DAYS = 730
REFUND_LIMIT = Decimal("500")
DETAIL_LABELS = {
    "delivery_age_within_30_days": "delivery within the 30-day return window",
    "delivery_age_within_365_days": "delivery within the 365-day warranty window",
    "delivery_age_within_730_days": "delivery within the 730-day protection window",
    "unopened_condition": "unopened item condition",
    "original_packaging": "original packaging",
    "proof_of_purchase": "proof of purchase",
    "recorded_mechanical_failure": "a recorded mechanical failure",
    "recorded_protection": "an active recorded protection plan",
    "recorded_damage": "recorded damage details",
}

MOCK_ORDERS = {
    "ORD1001": Order(
        order_id="ORD1001",
        product="Headphones",
        tracking="in_transit",
        protection="none",
        price=Decimal("120"),
    ),
    "ORD1002": Order(
        order_id="ORD1002",
        product="Headphones",
        delivery_age_days=45,
        condition="defective",
        damage_type="mechanical_failure",
        tracking="delivered",
        protection="plus",
        original_packaging=False,
        proof_of_purchase=True,
        price=Decimal("120"),
    ),
    "ORD1003": Order(
        order_id="ORD1003",
        product="Headphones",
        delivery_age_days=10,
        condition="unopened",
        tracking="delivered",
        protection="none",
        original_packaging=True,
        proof_of_purchase=True,
        price=Decimal("80"),
    ),
    "ORD1004": Order(
        order_id="ORD1004",
        product="Laptop",
        delivery_age_days=10,
        condition="unopened",
        tracking="delivered",
        protection="none",
        original_packaging=True,
        proof_of_purchase=True,
        price=Decimal("1200"),
    ),
}


@tool
def get_order(order_id: str) -> dict[str, Any]:
    """Look up a fictional order. Unknown IDs return found=false; no fallback."""
    order = MOCK_ORDERS.get(order_id.strip().upper())
    return OrderResult(found=order is not None, order=order).model_dump(mode="json")


def _option(kind: OptionKind, checks: dict[str, bool | None]) -> SupportOption:
    missing = [name for name, value in checks.items() if value is None]
    eligible = False if False in checks.values() else (None if missing else True)
    reason = (
        "Meets the recorded conditions; this permits a request/assessment, not approval."
        if eligible is True
        else "Does not meet the recorded conditions: "
        + ", ".join(DETAIL_LABELS[name] for name, value in checks.items() if value is False)
        if eligible is False
        else "Missing recorded details: " + ", ".join(DETAIL_LABELS[name] for name in missing)
    )
    return SupportOption(kind=kind, eligible=eligible, reason=reason, missing_fields=missing)


@tool
def check_support_options(
    order_id: str,
    reported_problem: Problem = "unknown",
) -> dict[str, Any]:
    """Calculate mock support options; customer reports never override recorded facts.

    Returns requests/assessments only, with a USD refund approval limit.
    No refunds, approvals, service dates or other external actions are performed.
    """
    normalized = order_id.strip().upper()
    order = MOCK_ORDERS.get(normalized)
    result = SupportResult(
        order_id=normalized,
        found=order is not None,
        reported_problem=reported_problem,
        refund_limit=REFUND_LIMIT,
    )
    if order is None:
        return result.model_dump(mode="json")
    age = order.delivery_age_days
    result.options = [
        _option(
            "return_request",
            {
                "delivery_age_within_30_days": None if age is None else age <= RETURN_DAYS,
                "unopened_condition": None
                if order.condition is None
                else order.condition == "unopened",
                "original_packaging": order.original_packaging,
                "proof_of_purchase": order.proof_of_purchase,
            },
        ),
        _option(
            "warranty_assessment",
            {
                "delivery_age_within_365_days": None if age is None else age <= WARRANTY_DAYS,
                "recorded_mechanical_failure": (
                    None if order.damage_type is None else order.damage_type == "mechanical_failure"
                ),
            },
        ),
        _option(
            "protection_assessment",
            {
                "delivery_age_within_730_days": None if age is None else age <= PROTECTION_DAYS,
                "recorded_protection": (
                    None if order.protection is None else order.protection in ("standard", "plus")
                ),
                "recorded_damage": None if order.damage_type is None else True,
            },
        ),
    ]
    return result.model_dump(mode="json")
