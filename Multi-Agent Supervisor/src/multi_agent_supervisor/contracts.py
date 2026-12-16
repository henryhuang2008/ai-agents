import hashlib
import json
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Money(Contract):
    amount: Decimal = Field(ge=0)
    currency: str = Field(pattern=r"^[A-Z]{3}$")

    @field_validator("amount")
    @classmethod
    def amount_must_be_finite(cls, amount: Decimal) -> Decimal:
        if not amount.is_finite():
            raise ValueError("Money amount must be finite.")
        return amount


class CaseState(StrEnum):
    INVESTIGATING = "investigating"
    NEEDS_INFORMATION = "needs_information"
    AWAITING_REVIEW = "awaiting_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    COMPLETED = "completed"
    ESCALATED = "escalated"
    FAILED = "failed"


class RequiredInputStatus(StrEnum):
    PRESENT = "present"
    MISSING = "missing"
    CONFLICTING = "conflicting"


class CaseRequest(Contract):
    case_id: str = Field(min_length=1)
    order_id: str = Field(min_length=1)
    customer_id: str = Field(min_length=1)
    message: str = Field(min_length=1)
    reference_time: datetime
    requested_deadline: datetime

    @field_validator("reference_time", "requested_deadline")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Case timestamps must be timezone-aware.")
        return value


class SpecialistName(StrEnum):
    SUPPORT = "support"
    LOGISTICS = "logistics"
    PAYMENTS = "payments"


class SpecialistTask(Contract):
    task_id: str = Field(min_length=1)
    specialist: SpecialistName
    question: str = Field(min_length=1)
    relevant_facts: dict[str, str] = Field(default_factory=dict)
    authorized_record_ids: tuple[str, ...] = ()
    remaining_model_calls: int = Field(ge=0)


class EvidenceRef(Contract):
    source: str = Field(min_length=1)
    record_id: str = Field(min_length=1)
    detail: str = Field(min_length=1)


class SpecialistStatus(StrEnum):
    COMPLETE = "complete"
    NEEDS_INFORMATION = "needs_information"
    FAILED = "failed"


class SpecialistResult(Contract):
    task_id: str = Field(min_length=1)
    status: SpecialistStatus
    findings: tuple[str, ...] = ()
    evidence: tuple[EvidenceRef, ...] = ()
    uncertainties: tuple[str, ...] = ()
    missing_inputs: tuple[str, ...] = ()


class RemedyKind(StrEnum):
    REFUND = "refund"
    REPLACEMENT = "replacement"


class ProposalOutcome(StrEnum):
    REFUND = "refund"
    REPLACEMENT = "replacement"
    REQUEST_INFORMATION = "request_information"
    ESCALATE = "escalate"
    NO_ACTION = "no_action"


class ActionRequest(Contract):
    idempotency_key: str = Field(min_length=1)
    case_id: str = Field(min_length=1)
    order_id: str = Field(min_length=1)
    customer_id: str = Field(min_length=1)
    kind: RemedyKind
    amount: Money | None = None
    sku: str | None = None
    quantity: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def validate_remedy_details(self) -> Self:
        if self.kind == RemedyKind.REFUND:
            if self.amount is None or self.amount.amount <= 0:
                raise ValueError("A refund requires a positive amount.")
            if self.sku is not None or self.quantity is not None:
                raise ValueError("A refund cannot include replacement item details.")
        else:
            if self.sku is None or not self.sku.strip() or self.quantity is None:
                raise ValueError("A replacement requires a SKU and positive quantity.")
            if self.amount is not None:
                raise ValueError("A replacement cannot include a refund amount.")
        return self


class ResolutionProposal(Contract):
    proposal_version: str = Field(min_length=1)
    case_id: str = Field(min_length=1)
    order_id: str = Field(min_length=1)
    customer_id: str = Field(min_length=1)
    outcome: ProposalOutcome
    rationale: str = Field(min_length=1)
    evidence: tuple[EvidenceRef, ...] = ()
    action: ActionRequest | None = None

    @model_validator(mode="after")
    def validate_action_matches_outcome(self) -> Self:
        if self.outcome in (ProposalOutcome.REFUND, ProposalOutcome.REPLACEMENT):
            if self.action is None:
                raise ValueError("A remedy proposal requires an action.")
            expected_kind = (
                RemedyKind.REFUND
                if self.outcome == ProposalOutcome.REFUND
                else RemedyKind.REPLACEMENT
            )
            if self.action.kind != expected_kind:
                raise ValueError("The action kind must match the proposal outcome.")
            if (
                self.action.case_id != self.case_id
                or self.action.order_id != self.order_id
                or self.action.customer_id != self.customer_id
            ):
                raise ValueError("Proposal and action identifiers must match.")
        elif self.action is not None:
            raise ValueError("Non-remedy proposals cannot contain an action.")
        return self

    def fingerprint(self) -> str:
        payload = json.dumps(
            self.model_dump(mode="json"),
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class PolicyOutcome(StrEnum):
    ALLOW = "allow"
    REQUIRES_APPROVAL = "requires_approval"
    DENY = "deny"
    REQUEST_INFORMATION = "request_information"
    ESCALATE = "escalate"


class PolicyDecision(Contract):
    outcome: PolicyOutcome
    reason: str = Field(min_length=1)
    rule_ids: tuple[str, ...] = ()
    approval_required: bool = False
    proposal_version: str = Field(min_length=1)
    proposal_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")


class ApprovalDecision(StrEnum):
    APPROVED = "approved"
    REJECTED = "rejected"


class ApprovalRecord(Contract):
    reviewer_id: str = Field(min_length=1)
    proposal_version: str = Field(min_length=1)
    proposal_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    decision: ApprovalDecision
    recorded_at: datetime

    @field_validator("recorded_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Approval timestamp must be timezone-aware.")
        return value


class ActionReceipt(Contract):
    receipt_id: str
    action: ActionRequest
    executed_at: datetime

    @field_validator("executed_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Action receipt timestamp must be timezone-aware.")
        return value
