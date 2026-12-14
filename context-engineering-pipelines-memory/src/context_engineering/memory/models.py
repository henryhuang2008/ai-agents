"""All three long-term memory categories, without embedding or RAG dependencies."""

from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, JsonValue, PositiveInt, model_validator

from context_engineering.contracts import (
    Contract, Identifier, NonEmpty, Scope, SourceReference, TaskIdentity, new_id, utc_now,
)

MemoryType = Literal["episodic", "semantic", "procedural"]
VerificationStatus = Literal["candidate", "user_stated", "verified", "rejected"]


class MemoryBase(Contract):
    memory_id: Identifier = Field(default_factory=lambda: new_id("mem"))
    scope: Scope
    content: NonEmpty
    sources: list[SourceReference] = Field(min_length=1)
    verification_status: VerificationStatus = "candidate"
    created_at: AwareDatetime = Field(default_factory=utc_now)
    updated_at: AwareDatetime = Field(default_factory=utc_now)
    verified_at: AwareDatetime | None = None
    observed_at: AwareDatetime | None = None
    expires_at: AwareDatetime | None = None
    superseded_at: AwareDatetime | None = None
    version: PositiveInt = 1
    supersedes_id: Identifier | None = None
    service: NonEmpty | None = None
    symptom: NonEmpty | None = None
    error_code: NonEmpty | None = None
    tags: list[NonEmpty] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_lifecycle(self) -> "MemoryBase":
        if self.updated_at < self.created_at:
            raise ValueError("updated_at cannot precede created_at")
        if self.expires_at is not None and self.expires_at <= self.created_at:
            raise ValueError("expires_at must follow created_at")
        if self.verification_status == "verified" and self.verified_at is None:
            raise ValueError("verified memories require verified_at and source evidence")
        if self.verified_at is not None and self.verified_at > self.updated_at:
            raise ValueError("verified_at cannot follow updated_at")
        if self.superseded_at is not None and self.superseded_at < self.created_at:
            raise ValueError("superseded_at cannot precede created_at")
        if self.supersedes_id == self.memory_id:
            raise ValueError("a memory cannot supersede itself")
        return self


class EpisodicMemory(MemoryBase):
    memory_type: Literal["episodic"] = "episodic"
    situation: NonEmpty
    actions: list[NonEmpty] = Field(min_length=1)
    outcome: NonEmpty


class SemanticMemory(MemoryBase):
    memory_type: Literal["semantic"] = "semantic"
    fact_key: NonEmpty
    value: JsonValue


class ProceduralMemory(MemoryBase):
    memory_type: Literal["procedural"] = "procedural"
    applicability: NonEmpty
    steps: list[NonEmpty] = Field(min_length=1)


MemoryRecord = Annotated[
    EpisodicMemory | SemanticMemory | ProceduralMemory, Field(discriminator="memory_type")
]


class MemoryExtraction(Contract):
    """Untrusted model output: promotion and source checks are application policy."""

    schema_version: Literal["memory_extraction.v1"] = "memory_extraction.v1"
    identity: TaskIdentity
    candidates: list[MemoryRecord] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_candidates(self) -> "MemoryExtraction":
        for candidate in self.candidates:
            if (candidate.scope.owner_id != self.identity.owner_id
                    or candidate.scope.project_id != self.identity.project_id):
                raise ValueError("candidate scope must match the task")
            if candidate.verification_status != "candidate" or candidate.verified_at is not None:
                raise ValueError("model extraction cannot promote or verify its own candidates")
        return self


class MemoryQuery(Contract):
    scope: Scope
    memory_types: list[MemoryType] = Field(
        default_factory=lambda: ["episodic", "semantic", "procedural"], min_length=1,
    )
    eligible_statuses: list[Literal["user_stated", "verified"]] = Field(
        default_factory=lambda: ["user_stated", "verified"], min_length=1,
    )
    service: NonEmpty | None = None
    fact_key: NonEmpty | None = None
    symptom: NonEmpty | None = None
    error_code: NonEmpty | None = None
    keywords: list[NonEmpty] = Field(default_factory=list)
    tags: list[NonEmpty] = Field(default_factory=list)
    limit: Annotated[int, Field(ge=1, le=20)] = 5

    @model_validator(mode="after")
    def require_selector(self) -> "MemoryQuery":
        if not any([self.service, self.fact_key, self.symptom, self.error_code, self.keywords, self.tags]):
            raise ValueError("memory lookup requires a structured selector, tag, or keyword")
        return self


class EvidenceFinding(Contract):
    statement: NonEmpty
    sources: list[SourceReference] = Field(min_length=1)


class IncidentReport(Contract):
    schema_version: Literal["incident_report.v1"] = "incident_report.v1"
    identity: TaskIdentity
    summary: NonEmpty
    outcome: Literal["resolved", "unresolved", "inconclusive"]
    findings: list[EvidenceFinding] = Field(default_factory=list)
    hypotheses: list[NonEmpty] = Field(default_factory=list)
    recommended_actions: list[NonEmpty] = Field(default_factory=list)

    @model_validator(mode="after")
    def require_resolution_evidence(self) -> "IncidentReport":
        if self.outcome == "resolved" and not self.findings:
            raise ValueError("resolved reports require evidence-linked findings")
        return self
