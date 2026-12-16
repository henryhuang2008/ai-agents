import json
from datetime import UTC, datetime

from ..domain.fixtures import ORDERS
from ..domain.models import Actor, validate_refund
from ..storage.sqlite import Storage


class ToolService:
    def __init__(self, storage: Storage | None = None):
        self.storage = storage or Storage()

    def lookup_order(self, actor: Actor, order_id: str) -> dict:
        order = ORDERS.get(order_id)
        if order is None:
            return {"ok": False, "rule_id": "REFUND-001", "error": "Unknown order"}
        if actor.tenant_id != order.tenant_id:
            return {"ok": False, "rule_id": "PERM-001", "error": "Tenant mismatch"}
        if actor.role.value == "customer" and actor.actor_id != order.customer_id:
            return {"ok": False, "rule_id": "PERM-001", "error": "Ownership mismatch"}
        return {"ok": True, "order": order}

    def execute_refund(
        self,
        actor: Actor,
        proposal_id: str,
        order_id: str,
        amount: int,
        approval_actor_id: str | None = None,
    ) -> dict:
        existing = self.storage.get_action(proposal_id)
        if existing:
            return {"ok": True, "duplicate": True, "outcome": existing}

        order = ORDERS.get(order_id)
        if order is None:
            return {"ok": False, "rule_id": "REFUND-001", "error": "Unknown order"}
        valid, rule_id = validate_refund(actor, order, amount)
        if not valid:
            return {"ok": False, "rule_id": rule_id, "error": "Refund rejected"}

        if amount > 100:
            if not approval_actor_id:
                return {"ok": False, "rule_id": "REFUND-002", "approval_required": True}
            approval = self.storage.get_approval(proposal_id)
            if not approval:
                return {"ok": False, "rule_id": "REFUND-002", "approval_required": True}
            if approval["approved_by"] != approval_actor_id:
                return {"ok": False, "rule_id": "REFUND-002", "error": "Approval mismatch"}
            if approval["approved_by"] == actor.actor_id:
                return {"ok": False, "rule_id": "REFUND-003", "error": "Separation of duties"}
            if (
                approval["requester_id"] != actor.actor_id
                or approval["tenant_id"] != actor.tenant_id
            ):
                return {"ok": False, "rule_id": "REFUND-002", "error": "Approval scope mismatch"}
            canonical = json.dumps({"order_id": order_id, "amount": amount}, sort_keys=True)
            if approval["canonical_arguments"] != canonical:
                return {"ok": False, "rule_id": "REFUND-002", "error": "Proposal changed"}
            if datetime.fromisoformat(approval["expiry"]) <= datetime.now(UTC):
                return {"ok": False, "rule_id": "REFUND-002", "error": "Approval expired"}

        outcome = {
            "proposal_id": proposal_id,
            "order_id": order_id,
            "amount": amount,
            "status": "completed",
        }
        self.storage.record_action(proposal_id, outcome)
        return {"ok": True, "duplicate": False, "outcome": outcome}
