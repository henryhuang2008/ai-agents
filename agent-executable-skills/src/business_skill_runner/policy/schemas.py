"""Input evidence and result schemas for the versioned policy checks."""

import re
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StrictBool, StrictInt, StrictStr, StringConstraints, create_model

Text = Annotated[StrictStr, StringConstraints(strip_whitespace=True, min_length=1)]
Money = Annotated[StrictStr, Field(pattern=r"^[0-9]+(?:\.[0-9]{1,2})?$")]
SignedMoney = Annotated[StrictStr, Field(pattern=r"^-?[0-9]+(?:\.[0-9]{1,2})?$")]
Count = Annotated[StrictInt, Field(ge=0)]
PositiveCount = Annotated[StrictInt, Field(gt=0)]


def _date(value):
    if type(value) is date:
        return value
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("Expected ISO date.")
    return date.fromisoformat(value)


ISODate = Annotated[date, BeforeValidator(_date)]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _fields(names, kind):
    return {name: (kind, ...) for name in names.split()}


def _sources(name, names):
    return create_model(name, __base__=Contract, **_fields(names, Text))


InvoiceInput = create_model("InvoiceInput", __base__=Contract, **{
    **_fields("invoice_id supplier_id po_id item_id currency scope retrieved_at", Text),
    **_fields("quantity line_count", PositiveCount),
    **_fields("ordered_quantity received_quantity previously_invoiced_quantity", Count),
    **_fields("unit_price net_amount po_unit_price", Money),
    "history_complete": (StrictBool, ...), "prior_invoice_ids": (list[Text], ...),
    "source_refs": (_sources("InvoiceSources", "invoice purchase_order receipts prior_invoices"), ...),
})
OnboardingInput = create_model("OnboardingInput", __base__=Contract, **{
    **_fields("application_id legal_name registration_id country currency supplier_type request_type", Text),
    "review_on": (ISODate, ...),
    "registry_match": (Literal["matched", "mismatch", "unknown"], ...),
    "tax_document_status": (Literal["present", "missing"], ...),
    "duplicate_search_complete": (StrictBool, ...), "candidate_supplier_ids": (list[Text], ...),
    "screening_status": (Literal["clear", "review", "blocked", "unknown"], ...),
    "screening_checked_on": (ISODate | None, ...),
    "bank_verification": (Literal["verified", "pending", "unknown"], ...),
    "source_refs": (_sources("OnboardingSources", "application registry tax_document supplier_master screening bank_verification"), ...),
})
PurchaseInput = create_model("PurchaseInput", __base__=Contract, **{
    **_fields("request_id requester_id department_id supplier_id budget_period country currency purchase_type budget_department_id budget_snapshot_period", Text),
    **_fields("recurring total_verified budget_complete budget_includes_request", StrictBool),
    **_fields("budget_as_of review_on", ISODate),
    "business_justification": (StrictStr, ...), "requested_total": (Money, ...),
    "available_budget": (SignedMoney, ...),
    "supplier_status": (Literal["active", "inactive", "blocked", "unknown"], ...),
    "urgency": (Literal["normal", "urgent"], ...),
    "source_refs": (_sources("PurchaseSources", "request supplier_master budget approval_matrix"), ...),
})


class Finding(Contract):
    code: Text
    detail: Text


class ReviewResult(Contract):
    policy_version: Text
    status: Literal["hold", "needs_info", "ready_for_review"]
    findings: list[Finding]
    next_owner: Text
    source_refs: dict[str, str]


class InvoiceResult(ReviewResult):
    invoice_id: Text


class OnboardingResult(ReviewResult):
    application_id: Text


class PurchaseResult(ReviewResult):
    request_id: Text
    required_approver_role: Text | None
