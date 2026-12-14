"""Validated evidence and lookup contracts; no business-policy decisions."""

import re
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Annotated, ClassVar, Generic, Literal, TypeVar

from pydantic import (
    BaseModel, BeforeValidator, ConfigDict, Field, StrictBool, StrictInt,
    StrictStr, StringConstraints, field_validator, model_validator,
)

Identifier = Annotated[StrictStr, StringConstraints(strip_whitespace=True, min_length=1)]
Money = Annotated[StrictStr, Field(pattern=r"^[0-9]+(?:\.[0-9]{1,2})?$")]
SignedMoney = Annotated[StrictStr, Field(pattern=r"^-?[0-9]+(?:\.[0-9]{1,2})?$")]
Count = Annotated[StrictInt, Field(ge=0)]
PositiveCount = Annotated[StrictInt, Field(gt=0)]


def _date(value):
    if type(value) is date:
        return value
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("Expected YYYY-MM-DD.")
    return date.fromisoformat(value)


def _utc_timestamp(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z", value
    ):
        raise ValueError("Expected a UTC timestamp ending in Z.")
    return datetime.fromisoformat(value)


ISODate = Annotated[date, BeforeValidator(_date)]
UTCTimestamp = Annotated[datetime, BeforeValidator(_utc_timestamp)]


def canonical_id(value: str) -> str:
    return value.strip().casefold()


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Manifest(Contract):
    schema_version: Literal["1.0"]
    dataset_version: Identifier
    default_review_on: ISODate


class InvoiceSources(Contract):
    invoice: Identifier
    purchase_order: Identifier
    receipts: Identifier
    prior_invoices: Identifier


class OnboardingSources(Contract):
    application: Identifier
    registry: Identifier
    tax_document: Identifier
    supplier_master: Identifier
    screening: Identifier
    bank_verification: Identifier


class PurchaseSources(Contract):
    request: Identifier
    supplier_master: Identifier
    budget: Identifier
    approval_matrix: Identifier


class InvoiceEvidence(Contract):
    invoice_id: Identifier
    supplier_id: Identifier
    po_id: Identifier
    item_id: Identifier
    currency: Identifier
    line_count: PositiveCount
    scope: Identifier
    quantity: PositiveCount
    unit_price: Money
    net_amount: Money
    po_unit_price: Money
    ordered_quantity: Count
    received_quantity: Count
    previously_invoiced_quantity: Count
    prior_invoice_ids: list[Identifier]
    history_complete: StrictBool
    retrieved_at: UTCTimestamp
    source_refs: InvoiceSources


class OnboardingEvidence(Contract):
    application_id: Identifier
    legal_name: Identifier
    registration_id: Identifier
    country: Identifier
    currency: Identifier
    supplier_type: Identifier
    request_type: Identifier
    review_on: ISODate
    registry_match: Literal["matched", "mismatch", "unknown"]
    tax_document_status: Literal["present", "missing"]
    duplicate_search_complete: StrictBool
    candidate_supplier_ids: list[Identifier]
    screening_status: Literal["clear", "review", "blocked", "unknown"]
    screening_checked_on: ISODate | None
    bank_verification: Literal["verified", "pending", "unknown"]
    source_refs: OnboardingSources

    @model_validator(mode="after")
    def known_screening_needs_date(self):
        if self.screening_status != "unknown" and self.screening_checked_on is None:
            raise ValueError("Known screening results require a check date.")
        return self


class PurchaseEvidence(Contract):
    request_id: Identifier
    requester_id: Identifier
    department_id: Identifier
    supplier_id: Identifier
    budget_period: Identifier
    country: Identifier
    currency: Identifier
    purchase_type: Identifier
    recurring: StrictBool
    business_justification: StrictStr
    requested_total: Money
    total_verified: StrictBool
    available_budget: SignedMoney
    supplier_status: Literal["active", "inactive", "blocked", "unknown"]
    budget_complete: StrictBool
    budget_includes_request: StrictBool
    budget_department_id: Identifier
    budget_snapshot_period: Identifier
    budget_as_of: ISODate
    review_on: ISODate
    urgency: Literal["normal", "urgent"]
    source_refs: PurchaseSources

    @field_validator("requested_total")
    @classmethod
    def positive_total(cls, value):
        if Decimal(value) <= 0:
            raise ValueError("Requested total must be positive.")
        return value


EvidenceT = TypeVar("EvidenceT", bound=Contract)


class Record(Contract, Generic[EvidenceT]):
    company_id: Identifier
    record_id: Identifier
    evidence_version: Identifier
    evidence: EvidenceT
    identity_field: ClassVar[str]

    @model_validator(mode="after")
    def identity_matches_evidence(self):
        if canonical_id(self.record_id) != canonical_id(getattr(self.evidence, self.identity_field)):
            raise ValueError("Record identity differs from evidence identity.")
        return self


class InvoiceRecord(Record[InvoiceEvidence]):
    record_type: Literal["invoice"]
    identity_field: ClassVar[str] = "invoice_id"


class OnboardingRecord(Record[OnboardingEvidence]):
    record_type: Literal["supplier_application"]
    identity_field: ClassVar[str] = "application_id"


class PurchaseRecord(Record[PurchaseEvidence]):
    record_type: Literal["purchase_request"]
    identity_field: ClassVar[str] = "request_id"


RecordT = TypeVar("RecordT", bound=Record)


class Collection(Contract, Generic[RecordT]):
    schema_version: Literal["1.0"]
    dataset_version: Identifier
    records: list[RecordT]


class RecordIdentity(Contract):
    company_id: Identifier
    record_type: Literal["invoice", "supplier_application", "purchase_request"]
    record_id: Identifier
    supplier_id: Identifier | None = None


class LookupMetadata(Contract):
    dataset_version: Identifier
    default_review_on: ISODate
    retrieved_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class Found(LookupMetadata):
    lookup_status: Literal["found"] = "found"
    identity: RecordIdentity
    evidence_ref: Identifier
    evidence_version: Identifier
    evidence: InvoiceEvidence | OnboardingEvidence | PurchaseEvidence


class NotFound(LookupMetadata):
    lookup_status: Literal["not_found"] = "not_found"
    requested_identity: RecordIdentity


class Ambiguous(LookupMetadata):
    lookup_status: Literal["ambiguous"] = "ambiguous"
    requested_identity: RecordIdentity
    candidates: list[RecordIdentity]


LookupResult = Found | NotFound | Ambiguous


class InvoicePage(LookupMetadata):
    company_id: Identifier
    supplier_id: Identifier | None
    items: list[RecordIdentity]
    offset: Count
    limit: PositiveCount
    total: Count
    next_offset: Count | None
    listing_scope: Literal["stored_invoice_records_only"] = "stored_invoice_records_only"
