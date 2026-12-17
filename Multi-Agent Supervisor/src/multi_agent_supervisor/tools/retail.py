"""Bind record lookups to trusted case identity rather than model-supplied IDs."""

from dataclasses import dataclass, field
from typing import Any

from langchain.tools import tool
from langchain_core.tools import BaseTool

from multi_agent_supervisor.adapters.retail import RetailDataAdapter
from multi_agent_supervisor.agents.runtime import InvestigationError
from multi_agent_supervisor.contracts import CaseRequest, Contract, EvidenceRef, SpecialistName

REQUIRED_SOURCES: dict[SpecialistName, set[str]] = {
    SpecialistName.SUPPORT: {"orders"},
    SpecialistName.LOGISTICS: {"delivery", "inventory"},
    SpecialistName.PAYMENTS: {"payments"},
}


@dataclass
class EvidenceCatalog:
    records: dict[tuple[str, str], EvidenceRef] = field(default_factory=dict)

    def record(self, source: str, record_id: str, value: Contract) -> dict[str, Any]:
        reference = EvidenceRef(
            source=source,
            record_id=record_id,
            detail="Read-only lookup for the authorized case.",
        )
        self.records[(source, record_id)] = reference
        return {"record": value.model_dump(mode="json"), "evidence": reference.model_dump()}

    def validate(self, references: tuple[EvidenceRef, ...]) -> tuple[EvidenceRef, ...]:
        validated = []
        for reference in references:
            canonical = self.records.get((reference.source, reference.record_id))
            if canonical is None:
                raise InvestigationError("An agent cited evidence it did not retrieve.")
            validated.append(canonical)
        return tuple(validated)


def retail_tools(
    specialist: SpecialistName,
    case: CaseRequest,
    store: RetailDataAdapter,
    catalog: EvidenceCatalog,
) -> list[BaseTool]:
    @tool
    def lookup_order() -> dict[str, Any]:
        """Read the authorized order and its customer, SKU, quantity, total, and status."""
        record = store.get_order(case.customer_id, case.order_id)
        return catalog.record("orders", record.order_id, record)

    @tool
    def lookup_delivery() -> dict[str, Any]:
        """Read carrier tracking evidence for the authorized order."""
        record = store.get_delivery(case.customer_id, case.order_id)
        return catalog.record("delivery", record.order_id, record)

    @tool
    def lookup_inventory() -> dict[str, Any]:
        """Read replacement stock and estimated arrival at the customer's destination.

        estimated_arrival is the replacement's customer-delivery ETA, not an inbound
        warehouse replenishment date. The synthetic adapter defines this estimate.
        """
        order = store.get_order(case.customer_id, case.order_id)
        record = store.get_inventory(case.customer_id, case.order_id, order.sku)
        return catalog.record("inventory", record.sku, record)

    @tool
    def lookup_payment() -> dict[str, Any]:
        """Read the authorized payment, including previous refunds or remedies."""
        record = store.get_payment(case.customer_id, case.order_id)
        return catalog.record("payments", record.order_id, record)

    return {
        SpecialistName.SUPPORT: [lookup_order],
        SpecialistName.LOGISTICS: [lookup_delivery, lookup_inventory],
        SpecialistName.PAYMENTS: [lookup_payment],
    }[specialist]
