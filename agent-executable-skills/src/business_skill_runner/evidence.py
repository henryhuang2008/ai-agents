"""Validate MCP business data and track evidence accepted during one run."""

import hashlib
import json
from datetime import date
from typing import Annotated, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    StrictInt,
    StrictStr,
    StringConstraints,
    TypeAdapter,
)

Identifier = Annotated[StrictStr, StringConstraints(strip_whitespace=True, min_length=1)]
METHODS = {
    "get_invoice_review_evidence": ("invoice", "invoice_id"),
    "get_supplier_application": ("supplier_application", "application_id"),
    "get_purchase_request": ("purchase_request", "request_id"),
}
TOOL_NAMES = frozenset({"list_invoices", *METHODS})


class EvidenceError(ValueError):
    """A business tool request or response violates the run's evidence contract."""


class WireModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Identity(WireModel):
    company_id: Identifier
    record_type: Literal["invoice", "supplier_application", "purchase_request"]
    record_id: Identifier
    supplier_id: Identifier | None = None


class Metadata(WireModel):
    dataset_version: Identifier
    default_review_on: date
    retrieved_at: AwareDatetime


class Found(Metadata):
    lookup_status: Literal["found"]
    identity: Identity
    evidence_ref: Annotated[StrictStr, Field(pattern=r"^evidence:sha256:[0-9a-f]{64}$")]
    evidence_version: Identifier
    evidence: dict[str, JsonValue]


class NotFound(Metadata):
    lookup_status: Literal["not_found"]
    requested_identity: Identity


class Ambiguous(Metadata):
    lookup_status: Literal["ambiguous"]
    requested_identity: Identity
    candidates: Annotated[list[Identity], Field(min_length=2)]


class Page(Metadata):
    company_id: Identifier
    supplier_id: Identifier | None
    items: list[Identity]
    offset: Annotated[StrictInt, Field(ge=0)]
    limit: Annotated[StrictInt, Field(ge=1, le=100)]
    total: Annotated[StrictInt, Field(ge=0)]
    next_offset: Annotated[StrictInt, Field(ge=0)] | None
    listing_scope: Literal["stored_invoice_records_only"]


LOOKUP = TypeAdapter(Annotated[Found | NotFound | Ambiguous, Field(discriminator="lookup_status")])


def _same(first, second):
    return isinstance(first, str) and isinstance(second, str) and first.strip().casefold() == second.strip().casefold()


class EvidenceRegistry:
    def __init__(self, company_id: str):
        self.company_id = TypeAdapter(Identifier).validate_python(company_id)
        self.events: list[dict] = []
        self._snapshots: dict[str, str] = {}

    def validate_request(self, name, args, request_text):
        if name not in TOOL_NAMES or not _same(args.get("company_id"), self.company_id):
            raise EvidenceError("Unknown tool or company outside this run's scope.")
        if request_text is not None and name in METHODS:
            _, id_field = METHODS[name]
            normalized_request = request_text.casefold()
            identifiers = (args.get(id_field), args.get("supplier_id"))
            if any(
                not isinstance(value, str) or not value.strip() or value.strip().casefold() not in normalized_request
                for value in identifiers
                if value is not None
            ):
                raise EvidenceError("Record/supplier IDs must be mentioned in the business request; ask for clarification.")

    def record_response(self, name, args, payload):
        if not isinstance(payload, dict):
            raise EvidenceError("MCP business tools must return a structured object.")
        if name == "list_invoices":
            self._validate_page(args, payload)
        else:
            self._accept_lookup(name, args, payload)
        event = {"tool": name, "arguments": args, "response": payload}
        self.events.append(json.loads(json.dumps(event)))

    def resolve(self, evidence_ref: str) -> dict:
        if evidence_ref not in self._snapshots:
            raise EvidenceError("Evidence reference was not retrieved successfully in this run/company.")
        return json.loads(self._snapshots[evidence_ref])

    def clear_snapshots(self):
        """Invalidate references while retaining lookup events for the audit."""
        self._snapshots.clear()

    def _validate_page(self, args, payload):
        page = Page.model_validate(payload)
        if (
            not _same(page.company_id, self.company_id)
            or page.offset != args.get("offset", 0)
            or page.limit != args.get("limit", 20)
        ):
            raise EvidenceError("MCP page identity or pagination differs from the request.")
        supplier_id = args.get("supplier_id")
        if page.supplier_id != supplier_id and not _same(page.supplier_id, supplier_id):
            raise EvidenceError("MCP page supplier differs from the request.")
        for item in page.items:
            self._check_identity(item, "invoice", supplier=supplier_id)
        expected_count = min(page.limit, max(page.total - page.offset, 0))
        expected_next = page.offset + page.limit if page.offset + page.limit < page.total else None
        if len(page.items) != expected_count or page.next_offset != expected_next:
            raise EvidenceError("Inconsistent MCP pagination result.")

    def _accept_lookup(self, name, args, payload):
        result = LOOKUP.validate_python(payload)
        record_type, id_field = METHODS[name]
        identity = result.identity if isinstance(result, Found) else result.requested_identity
        self._check_identity(identity, record_type, args[id_field], args.get("supplier_id"))
        if isinstance(result, Ambiguous):
            if record_type != "invoice" or args.get("supplier_id") is not None:
                raise EvidenceError("Unexpected ambiguous lookup result.")
            for item in result.candidates:
                self._check_identity(item, record_type, args[id_field])
                if item.supplier_id is None:
                    raise EvidenceError("Ambiguous invoice candidate lacks a supplier.")
            if len({item.supplier_id.casefold() for item in result.candidates}) != len(result.candidates):
                raise EvidenceError("Duplicate ambiguity candidates.")
        if isinstance(result, Found):
            if not _same(result.evidence.get(id_field), identity.record_id):
                raise EvidenceError("Evidence identity differs from the retrieved record.")
            if identity.supplier_id is not None and not _same(result.evidence.get("supplier_id"), identity.supplier_id):
                raise EvidenceError("Evidence supplier differs from retrieved identity.")
            record = {
                "record_type": record_type, "company_id": identity.company_id,
                "record_id": identity.record_id, "evidence_version": result.evidence_version,
                "evidence": result.evidence,
            }
            snapshot = {"dataset_version": result.dataset_version, "record": record}
            digest = hashlib.sha256(json.dumps(snapshot, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
            if result.evidence_ref != f"evidence:sha256:{digest}":
                raise EvidenceError("MCP evidence reference does not match the returned snapshot.")
            self._snapshots[result.evidence_ref] = json.dumps(payload)

    def _check_identity(self, identity, record_type, record_id=None, supplier=None):
        if not _same(identity.company_id, self.company_id) or identity.record_type != record_type:
            raise EvidenceError("MCP returned a different company or record type.")
        if record_id is not None and not _same(identity.record_id, record_id):
            raise EvidenceError("MCP returned a different record ID.")
        if supplier is not None and not _same(identity.supplier_id, supplier):
            raise EvidenceError("MCP returned a different supplier.")
