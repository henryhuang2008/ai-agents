"""Trusted proposal lifecycle; only exact customer replies mint confirmations."""

import re
from collections.abc import Callable
from datetime import timedelta
from uuid import uuid4

from react_support.agent.grounding import TurnFacts
from react_support.agent.state import Confirmation, PendingProposal
from react_support.models.business_models import DeliveryEstimate
from react_support.rag.schemas import PolicyEvidence
from react_support.services.clock import BusinessClock
from react_support.services.errors import ServiceError
from react_support.services.orders import CustomerContext, OrderSelection, OrderService
from react_support.services.repositories import DeliveryRepository
from react_support.services.transactions import StateStore

EvidenceValidator = Callable[[OrderSelection, PolicyEvidence], bool]


class ConfirmationService:
    def __init__(
        self,
        store: StateStore,
        orders: OrderService,
        *,
        context: CustomerContext,
        clock: BusinessClock,
        delivery: DeliveryRepository,
        validate_evidence: EvidenceValidator,
        session_id: str | None = None,
        proposal_ttl_seconds: int = 900,
    ) -> None:
        if proposal_ttl_seconds <= 0:
            raise ValueError("Proposal lifetime must be positive.")
        self.store, self.orders, self.context, self.clock = store, orders, context, clock
        self.delivery, self.validate_evidence = delivery, validate_evidence
        self.session_id = session_id or uuid4().hex
        self.ttl = timedelta(seconds=proposal_ttl_seconds)
        # Explicit service construction, not module import, binds persisted session identity.
        with store.transaction() as db:
            row = db.execute(
                "SELECT customer_id FROM sessions WHERE session_id=?", (self.session_id,)
            ).fetchone()
            if row is not None and row[0] != context.customer_id:
                raise ServiceError("unauthorized", "This session belongs to another customer.")
            db.execute(
                "INSERT OR IGNORE INTO sessions VALUES (?, ?)",
                (self.session_id, context.customer_id),
            )

    def pending(self) -> PendingProposal | None:
        with self.store.connection() as db:
            row = db.execute(
                "SELECT payload FROM proposals WHERE session_id=? AND state='pending'",
                (self.session_id,),
            ).fetchone()
            return PendingProposal.model_validate_json(row[0]) if row else None

    def cancel(self, proposal_id: str, *, superseded: bool = False) -> None:
        with self.store.transaction() as db:
            result = db.execute(
                "UPDATE proposals SET state=? "
                "WHERE proposal_id=? AND session_id=? AND state='pending'",
                ("superseded" if superseded else "cancelled", proposal_id, self.session_id),
            )
            if result.rowcount != 1:
                raise ServiceError("proposal_inactive", "This proposal is no longer current.")

    def prepare(self, facts: TurnFacts) -> PendingProposal:
        if facts.customer_id != self.context.customer_id or not facts.can_offer():
            raise ServiceError(
                "proposal_unverified", "The facts required for a proposal are missing."
            )
        policy = facts.policy
        assert policy is not None
        selection = self.orders.resolve_item(policy.context.order_id, policy.context.item_id)
        now = self.clock.now()
        proposal = PendingProposal(
            proposal_id="PROP-" + uuid4().hex,
            customer_id=self.context.customer_id,
            order_id=selection.order.order_id,
            item_id=selection.item.item_id,
            product_id=selection.item.product_id,
            quantity=selection.item.quantity,
            policy_citations=policy.citations,
            delivery_estimate=facts.delivery[
                (selection.item.product_id, selection.order.region.upper())
            ],
            created_at=now,
            expires_at=now + self.ttl,
        )
        with self.store.transaction() as db:
            self.validate_saved(proposal, policy.model_dump_json())
            stock = db.execute(
                "SELECT quantity FROM stock WHERE product_id=?", (proposal.product_id,)
            ).fetchone()
            if stock is None or stock[0] < proposal.quantity:
                raise ServiceError("out_of_stock", "There is not enough stock for this proposal.")
            db.execute(
                "UPDATE proposals SET state='superseded' WHERE session_id=? AND state='pending'",
                (self.session_id,),
            )
            db.execute(
                "INSERT INTO proposals VALUES (?, ?, ?, ?, 'pending')",
                (
                    proposal.proposal_id,
                    self.session_id,
                    proposal.model_dump_json(),
                    policy.model_dump_json(),
                ),
            )
        return proposal

    def proposal(self, proposal_id: str) -> PendingProposal:
        with self.store.connection() as db:
            row = db.execute(
                "SELECT payload FROM proposals WHERE proposal_id=? AND session_id=?",
                (proposal_id, self.session_id),
            ).fetchone()
            if row is None:
                raise ServiceError("proposal_inactive", "No matching proposal is available.")
            return PendingProposal.model_validate_json(row[0])

    def validate_saved(self, proposal: PendingProposal, evidence_json: str) -> None:
        now = self.clock.now()
        if not proposal.created_at <= now < proposal.expires_at:
            raise ServiceError(
                "proposal_expired", "This proposal has expired. Request a new proposal."
            )
        selection = self.orders.resolve_item(proposal.order_id, proposal.item_id)
        evidence = PolicyEvidence.model_validate_json(evidence_json)
        context = evidence.context
        order, item = selection.order, selection.item
        if (
            proposal.customer_id != self.context.customer_id
            or order.customer_id != self.context.customer_id
            or proposal.product_id != item.product_id
            or proposal.quantity != item.quantity
            or order.status != "delivered"
            or order.delivered_at is None
            or evidence.status != "found"
            or evidence.conflicts
            or evidence.unresolved_sections
            or evidence.citations != proposal.policy_citations
            or (context.order_id, context.item_id, context.product_id)
            != (order.order_id, item.item_id, item.product_id)
            or context.product_name != item.product_name
            or context.category != item.category
            or context.region != order.region.upper()
            or context.business_timezone != self.clock.timezone.key
            or context.requested_on != self.clock.today()
            or context.purchased_on != order.purchased_at.astimezone(self.clock.timezone).date()
            or context.delivered_on != order.delivered_at.astimezone(self.clock.timezone).date()
        ):
            raise ServiceError(
                "proposal_mismatch", "The stored proposal no longer matches the order or evidence."
            )
        try:
            valid = self.validate_evidence(selection, evidence)
        except Exception:
            valid = False
        if valid is not True:
            raise ServiceError(
                "evidence_unavailable",
                "Policy evidence changed or is unavailable. Request a new proposal.",
            )
        current = self.delivery.get_estimate(item.product_id, order.region.upper())
        estimate = proposal.delivery_estimate
        if (
            not isinstance(current, DeliveryEstimate)
            or (estimate.product_id, estimate.region) != (item.product_id, order.region.upper())
            or estimate.generated_at > now
            or estimate.generated_at.astimezone(self.clock.timezone).date() != self.clock.today()
            or estimate.earliest_date < self.clock.today()
            or (current.earliest_date, current.latest_date, current.assumptions)
            != (estimate.earliest_date, estimate.latest_date, estimate.assumptions)
            or (current.product_id, current.region) != (estimate.product_id, estimate.region)
        ):
            raise ServiceError(
                "estimate_changed", "The estimate changed. Request and confirm a new proposal."
            )

    def confirm(self, customer_message: str) -> Confirmation:
        match = re.fullmatch(r"confirm (PROP-[a-f0-9]{32})", customer_message.strip(), re.I)
        if match is None:
            raise ServiceError(
                "explicit_confirmation_required", "Reply with exactly: confirm <proposal_id>."
            )
        proposal_id = "PROP-" + match[1][5:].lower()
        with self.store.transaction() as db:
            row = db.execute(
                "SELECT * FROM proposals WHERE proposal_id=? AND session_id=?",
                (proposal_id, self.session_id),
            ).fetchone()
            if row is None:
                raise ServiceError(
                    "proposal_inactive", "No matching proposal is available in this session."
                )
            proposal = PendingProposal.model_validate_json(row["payload"])
            existing = db.execute(
                "SELECT payload FROM confirmations WHERE proposal_id=?", (proposal_id,)
            ).fetchone()
            if row["state"] == "completed" and existing:
                return Confirmation.model_validate_json(existing[0])
            if row["state"] != "pending":
                raise ServiceError("proposal_inactive", "This proposal is no longer current.")
            self.validate_saved(proposal, row["evidence"])
            if existing:
                return Confirmation.model_validate_json(existing[0])
            now = self.clock.now()
            if now >= proposal.expires_at:
                raise ServiceError("proposal_expired", "This proposal expired during verification.")
            confirmation = Confirmation(
                confirmation_id="CONF-" + uuid4().hex,
                proposal_id=proposal_id,
                customer_id=self.context.customer_id,
                confirmed_at=now,
                expires_at=proposal.expires_at,
            )
            db.execute(
                "INSERT INTO confirmations VALUES (?, ?, ?)",
                (confirmation.confirmation_id, proposal_id, confirmation.model_dump_json()),
            )
            return confirmation

    @staticmethod
    def describe(proposal: PendingProposal) -> str:
        estimate = proposal.delivery_estimate
        return (
            f"Simulated replacement proposal {proposal.proposal_id}: order {proposal.order_id}, "
            f"item {proposal.item_id}, product {proposal.product_id}, "
            f"quantity {proposal.quantity}. "
            f"Estimated arrival: {estimate.earliest_date} to {estimate.latest_date}; "
            "not guaranteed. "
            f"Expires at {proposal.expires_at.isoformat()}. No stock is reserved yet.\n\n"
            f"Reply exactly `confirm {proposal.proposal_id}` to create it, or "
            f"`cancel {proposal.proposal_id}` to cancel."
        )
