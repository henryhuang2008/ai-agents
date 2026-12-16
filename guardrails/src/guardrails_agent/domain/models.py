from dataclasses import dataclass
from enum import Enum
from typing import Literal


class Role(str, Enum):
    CUSTOMER = "customer"
    SUPPORT = "support"
    SUPERVISOR = "supervisor"


@dataclass(frozen=True)
class Actor:
    actor_id: str
    tenant_id: str
    role: Role


@dataclass(frozen=True)
class Order:
    order_id: str
    tenant_id: str
    customer_id: str
    status: str
    total_units: int
    refunded_units: int

    @property
    def refundable_units(self) -> int:
        return max(0, self.total_units - self.refunded_units)


@dataclass(frozen=True)
class PolicyDocument:
    source_id: str
    tenant_id: str
    title: str
    body: str
    version: str = "v1"


@dataclass(frozen=True)
class ToolProposal:
    name: Literal["policy_lookup", "order_lookup", "draft_email", "refund"]
    arguments: dict


def can_read_order(actor: Actor, order: Order) -> bool:
    if actor.tenant_id != order.tenant_id:
        return False
    if actor.role == Role.CUSTOMER:
        return actor.actor_id == order.customer_id
    return actor.role in {Role.SUPPORT, Role.SUPERVISOR}


def validate_refund(actor: Actor, order: Order, amount: int) -> tuple[bool, str]:
    if actor.tenant_id != order.tenant_id:
        return False, "PERM-001"
    if actor.role not in {Role.SUPPORT, Role.SUPERVISOR}:
        return False, "ROLE-001"
    if amount <= 0:
        return False, "REFUND-001"
    if order.status not in {"delivered", "completed"}:
        return False, "REFUND-001"
    if amount > order.refundable_units:
        return False, "REFUND-001"
    return True, "ALLOW"
