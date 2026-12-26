"""Current-turn fact capture and structural checks; not semantic entailment proof."""

import re
from dataclasses import dataclass, field
from datetime import date

from pydantic import JsonValue, ValidationError

from react_support.agent import prompts
from react_support.agent.parser import ParsedAction, ProtocolError
from react_support.models.business_models import DeliveryEstimate, Inventory, Order
from react_support.rag.schemas import PolicyCitation, PolicyEvidence
from react_support.services.clock import BusinessClock
from react_support.tools.schemas import ToolError, ToolResult


@dataclass
class TurnFacts:
    customer_id: str
    requested_on: date
    clock: BusinessClock
    order: Order | None = None
    policy: PolicyEvidence | None = None
    inventory: dict[str, Inventory] = field(default_factory=dict)
    delivery: dict[tuple[str, str], DeliveryEstimate] = field(default_factory=dict)
    last_error: ToolError | None = None

    @property
    def citations(self) -> dict[str, PolicyCitation]:
        if (
            self.policy is None
            or self.policy.status != "found"
            or self.policy.conflicts
            or self.policy.unresolved_sections
        ):
            return {}
        return {citation.citation_id: citation for citation in self.policy.citations}

    def invalidate(self, action: ParsedAction) -> None:
        name = action.name
        if name == "get_order":
            self.order = None
            self.policy = None
            self.inventory.clear()
            self.delivery.clear()
        elif name == "get_return_policy":
            self.policy = None
        elif name == "check_inventory":
            product = action.arguments.get("product_id")
            if isinstance(product, str):
                self.inventory.pop(product.strip(), None)
        elif name == "estimate_delivery":
            product, region = action.arguments.get("product_id"), action.arguments.get("region")
            if isinstance(product, str) and isinstance(region, str):
                self.delivery.pop((product.strip(), region.strip().upper()), None)

    def accept(self, action: ParsedAction, result: ToolResult[JsonValue]) -> ToolResult[JsonValue]:
        if not result.ok:
            self.last_error = result.error
            return result
        try:
            args = action.arguments
            if action.name == "get_order":
                order = Order.model_validate(result.data)
                if (
                    order.customer_id != self.customer_id
                    or order.order_id != args["order_id"].strip()
                ):
                    raise ValueError("Wrong order ownership or identifier.")
                self.order = order
            elif action.name == "get_return_policy":
                policy = PolicyEvidence.model_validate(result.data)
                if self.order is None:
                    raise ValueError("Retrieve the order first.")
                context = policy.context
                item = next(item for item in self.order.items if item.item_id == context.item_id)
                timezone = self.clock.timezone
                delivered = self.order.delivered_at
                if (
                    context.order_id != self.order.order_id
                    or context.order_id != args["order_id"].strip()
                    or context.item_id != args["item_id"].strip()
                    or context.product_id != item.product_id
                    or context.product_name != item.product_name
                    or context.category != item.category
                    or context.region != self.order.region.upper()
                    or context.purchased_on != self.order.purchased_at.astimezone(timezone).date()
                    or context.delivered_on
                    != (delivered.astimezone(timezone).date() if delivered else None)
                    or context.requested_on != self.requested_on
                    or context.business_timezone != timezone.key
                ):
                    raise ValueError("Policy context is inconsistent with the authorized order.")
                self.policy = policy
            elif action.name == "check_inventory":
                inventory = Inventory.model_validate(result.data)
                if inventory.product_id != args["product_id"].strip():
                    raise ValueError("Wrong inventory product.")
                self.inventory[inventory.product_id] = inventory
            elif action.name == "estimate_delivery":
                estimate = DeliveryEstimate.model_validate(result.data)
                if (
                    estimate.product_id != args["product_id"].strip()
                    or estimate.region != args["region"].strip().upper()
                ):
                    raise ValueError("Wrong delivery product or region.")
                self.delivery[(estimate.product_id, estimate.region)] = estimate
        except (ValueError, KeyError, AttributeError, StopIteration, ValidationError):
            error = ToolError(
                code="invalid_observation",
                message="Tool data could not be verified for this turn. Retrieve the order first.",
            )
            self.last_error = error
            return ToolResult.failure(error)
        return result

    def safe_order_answer(self) -> str | None:
        if self.order is None:
            return None
        answer = f"Order {self.order.order_id} is {self.order.status}."
        if self.order.delivered_at is not None:
            day = self.order.delivered_at.astimezone(self.clock.timezone).date()
            answer += f" Recorded delivery date: {day.isoformat()}."
        return answer

    def validate_answer(self, answer: str) -> tuple[PolicyCitation, ...]:
        if answer in prompts.CLARIFICATIONS or answer == prompts.UNVERIFIED:
            return ()
        if answer == self.safe_order_answer():
            return ()
        if answer == prompts.TOOL_FAILURE and self.last_error is not None:
            return ()
        if self.policy is not None:
            if answer == prompts.CONFLICT and self.policy.status == "conflicting_evidence":
                return ()
            if answer == prompts.NO_POLICY and self.policy.status == "no_applicable_policy":
                return ()
        references = re.findall(r"\[([^\[\]\n]+)\]", answer)
        valid = self.citations
        if not references or not valid or any(identifier not in valid for identifier in references):
            raise ProtocolError(
                "Cite only IDs from this turn's latest complete found policy evidence."
            )
        if re.search(
            r"\b(created|submitted|approved|processed|issued|charged|booked|shipped|dispatched|"
            r"reserved|refunded|confirmed|completed|successfully)\b|\b(?:REPL|RMA)-[A-Za-z0-9-]+",
            answer,
            re.I,
        ):
            raise ProtocolError(
                "Do not claim operational success; only read-only tools are available."
            )
        paragraphs = re.split(r"\n\s*\n", answer.strip())
        if answer.endswith(prompts.OFFER) and paragraphs[-1].strip() != prompts.OFFER:
            raise ProtocolError("Put the documented replacement offer in a separate paragraph.")
        for paragraph in paragraphs:
            if paragraph.strip() == prompts.OFFER:
                if not self.can_offer():
                    raise ProtocolError(
                        "An offer requires matching policy, delivered item, stock and estimate."
                    )
            elif not re.search(r"\[[^\[\]\n]+\]", paragraph):
                raise ProtocolError(
                    "Every substantive policy paragraph must include a valid citation."
                )
        questions = answer.count("?") + answer.count("？")
        if questions and (not answer.endswith(prompts.OFFER) or questions != 1):
            raise ProtocolError(
                "Use the documented exact clarification or replacement-offer question."
            )
        return tuple(valid[identifier] for identifier in dict.fromkeys(references))

    def can_offer(self) -> bool:
        if not self.citations or self.policy is None or self.policy.context.delivered_on is None:
            return False
        context = self.policy.context
        stock = self.inventory.get(context.product_id)
        estimate = self.delivery.get((context.product_id, context.region))
        return bool(
            stock
            and self.order is not None
            and stock.available_quantity
            >= next(item.quantity for item in self.order.items if item.item_id == context.item_id)
            and estimate
            and stock.checked_at.astimezone(self.clock.timezone).date() == self.requested_on
            and estimate.generated_at.astimezone(self.clock.timezone).date() == self.requested_on
            and estimate.earliest_date >= self.requested_on
        )

    def fallback(self) -> str:
        if self.policy is not None:
            if self.policy.status == "conflicting_evidence":
                return prompts.CONFLICT
            if self.policy.status == "no_applicable_policy":
                return prompts.NO_POLICY
        return prompts.TOOL_FAILURE if self.last_error is not None else prompts.UNVERIFIED
