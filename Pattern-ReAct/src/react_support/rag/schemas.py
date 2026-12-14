"""Citable, verbatim policy evidence returned by retrieval."""

from datetime import date
from hashlib import sha256
from typing import Annotated, Literal, Self

from pydantic import Field, StringConstraints, field_validator, model_validator

from react_support.models.schemas import ContractModel, NonEmptyStr

VerbatimText = Annotated[str, StringConstraints(strip_whitespace=False, min_length=1)]
Checksum = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]


class ChunkingConfig(ContractModel):
    algorithm: Literal["section_recursive_v1"] = "section_recursive_v1"
    length_function: Literal["approx_tokens_v1"] = "approx_tokens_v1"
    chunk_size: int = Field(default=600, ge=8, le=2000)
    chunk_overlap: int = Field(default=100, ge=0)

    @model_validator(mode="after")
    def check_overlap(self) -> Self:
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("Chunk overlap must be smaller than chunk size.")
        return self


class PolicyMetadata(ContractModel):
    policy_id: NonEmptyStr
    version: NonEmptyStr
    title: NonEmptyStr
    regions: tuple[NonEmptyStr, ...] = Field(min_length=1)
    product_categories: tuple[NonEmptyStr, ...] = Field(min_length=1)
    date_basis: Literal["purchase_date", "delivery_date", "request_date"]
    effective_from: date
    effective_to: date | None = None
    overrides: tuple[NonEmptyStr, ...] = ()
    conflicts_with: tuple[NonEmptyStr, ...] = Field(default=(), exclude_if=lambda value: not value)
    related_sections: dict[str, tuple[NonEmptyStr, ...]] = Field(default_factory=dict)

    @property
    def document_key(self) -> str:
        return f"{self.policy_id}@{self.version}"

    @model_validator(mode="after")
    def check_metadata(self) -> Self:
        if any(marker in self.policy_id or marker in self.version for marker in ("@", "#")):
            raise ValueError("Policy identifiers and versions cannot contain @ or #.")
        if self.effective_to is not None and self.effective_to < self.effective_from:
            raise ValueError("Policy effective end must not precede its start.")
        for values in (self.regions, self.product_categories):
            if len(set(values)) != len(values) or "*" in values and len(values) != 1:
                raise ValueError("Policy scopes must be unique; wildcard scopes must stand alone.")
        if set(self.overrides) & set(self.conflicts_with):
            raise ValueError("A document cannot both override and conflict with the same policy.")
        return self


class PolicySection(ContractModel):
    section_id: NonEmptyStr
    heading: NonEmptyStr
    text: VerbatimText


class PolicyDocument(ContractModel):
    metadata: PolicyMetadata
    source_path: NonEmptyStr
    source_hash: Checksum
    sections: tuple[PolicySection, ...] = Field(min_length=1)


class PolicyChunk(ContractModel):
    chunk_id: NonEmptyStr
    metadata: PolicyMetadata
    source_path: NonEmptyStr
    section_id: NonEmptyStr
    heading: NonEmptyStr
    ordinal: int = Field(ge=0)
    text: VerbatimText

    @property
    def section_key(self) -> str:
        return f"{self.metadata.document_key}#{self.section_id}"

    @property
    def fingerprint(self) -> str:
        return sha256(self.model_dump_json().encode("utf-8")).hexdigest()


class PolicyCitation(ContractModel):
    citation_id: NonEmptyStr
    policy_id: NonEmptyStr
    version: NonEmptyStr
    title: NonEmptyStr
    section: NonEmptyStr
    source_path: NonEmptyStr
    text: VerbatimText
    effective_from: date
    effective_to: date | None = None

    @field_validator("text")
    @classmethod
    def require_evidence(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Policy evidence must contain text.")
        return value

    @model_validator(mode="after")
    def check_effective_dates(self) -> Self:
        if self.effective_to is not None and self.effective_to < self.effective_from:
            raise ValueError("Policy effective end must not precede its start.")
        return self


class PolicyRetrievalContext(ContractModel):
    order_id: NonEmptyStr
    item_id: NonEmptyStr
    product_id: NonEmptyStr
    product_name: NonEmptyStr
    category: NonEmptyStr
    region: NonEmptyStr
    purchased_on: date
    delivered_on: date | None = None
    requested_on: date
    business_timezone: NonEmptyStr


class PolicyConflict(ContractModel):
    documents: tuple[NonEmptyStr, NonEmptyStr]
    reason: Literal["overlapping_versions", "declared_conflict"]


class PolicyEvidence(ContractModel):
    status: Literal[
        "found", "no_applicable_policy", "insufficient_evidence", "conflicting_evidence"
    ]
    context: PolicyRetrievalContext
    citations: tuple[PolicyCitation, ...] = ()
    applicable_documents: tuple[NonEmptyStr, ...] = ()
    overrides: dict[str, tuple[NonEmptyStr, ...]] = Field(default_factory=dict)
    conflicts: tuple[PolicyConflict, ...] = ()
    unresolved_sections: tuple[NonEmptyStr, ...] = ()
    notes: tuple[NonEmptyStr, ...] = ()

    @model_validator(mode="after")
    def check_status(self) -> Self:
        if self.status == "found" and not self.citations:
            raise ValueError("Found policy evidence requires citations.")
        if self.status == "no_applicable_policy" and self.citations:
            raise ValueError("No-applicable-policy results must not contain citations.")
        if self.status == "conflicting_evidence" and not self.conflicts:
            raise ValueError("Conflicting evidence requires conflict details.")
        return self
