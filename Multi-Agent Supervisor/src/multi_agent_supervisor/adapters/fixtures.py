from datetime import UTC, datetime, timedelta
from decimal import Decimal

from multi_agent_supervisor.adapters.retail import (
    DeliveryRecord,
    DeliveryStatus,
    InventoryRecord,
    OrderRecord,
    OrderStatus,
    PaymentRecord,
    PaymentStatus,
    SyntheticRetailStore,
)
from multi_agent_supervisor.contracts import CaseRequest, Money


def reference_case() -> CaseRequest:
    """Trusted synthetic identity and a missing-delivery request for the demo."""
    now = datetime.now(UTC)
    return CaseRequest(
        case_id="CASE-SYN-1001",
        order_id="ORD-SYN-1001",
        customer_id="CUST-SYN-1001",
        message=(
            "My order says delivered, but I have not received it. Can it arrive within two days?"
        ),
        reference_time=now,
        requested_deadline=now + timedelta(days=2),
    )


def reference_store() -> SyntheticRetailStore:
    now = datetime.now(UTC)
    return SyntheticRetailStore(
        orders=(
            OrderRecord(
                order_id="ORD-SYN-1001",
                customer_id="CUST-SYN-1001",
                status=OrderStatus.DELIVERED,
                sku="SKU-SYN-1001",
                quantity=1,
                total=Money(amount=Decimal("42.50"), currency="USD"),
            ),
            OrderRecord(
                order_id="ORD-SYN-1002",
                customer_id="CUST-SYN-1002",
                status=OrderStatus.DELIVERED,
                sku="SKU-SYN-1002",
                quantity=1,
                total=Money(amount=Decimal("18.00"), currency="USD"),
            ),
        ),
        deliveries=(
            DeliveryRecord(
                order_id="ORD-SYN-1001",
                status=DeliveryStatus.DELIVERED,
                carrier="Synthetic Parcel",
                last_event_at=now - timedelta(hours=5),
            ),
            DeliveryRecord(
                order_id="ORD-SYN-1002",
                status=DeliveryStatus.DELIVERED,
                carrier="Synthetic Parcel",
                last_event_at=now - timedelta(hours=3),
            ),
        ),
        inventory=(
            InventoryRecord(
                sku="SKU-SYN-1001",
                available_quantity=3,
                estimated_arrival=now + timedelta(days=1),
            ),
            InventoryRecord(sku="SKU-SYN-1002", available_quantity=0),
        ),
        payments=(
            PaymentRecord(
                order_id="ORD-SYN-1001",
                amount=Money(amount=Decimal("42.50"), currency="USD"),
                status=PaymentStatus.PAID,
            ),
            PaymentRecord(
                order_id="ORD-SYN-1002",
                amount=Money(amount=Decimal("18.00"), currency="USD"),
                status=PaymentStatus.REFUNDED,
                prior_remedy=True,
            ),
        ),
    )
