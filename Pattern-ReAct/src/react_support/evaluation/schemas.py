"""Curated inputs, measured results, and separately bound semantic reviews."""

import re
from typing import Annotated, Literal, Self

from pydantic import ConfigDict, Field, JsonValue, field_validator, model_validator

from react_support.llm.schemas import TokenUsage
from react_support.models.schemas import ContractModel, NonEmptyStr, Timestamp
from react_support.rag.schemas import PolicyCitation


class ActionStep(ContractModel):
    kind: Literal["action"]
    name: NonEmptyStr
    arguments: dict[str, JsonValue]


class TextStep(ContractModel):
    kind: Literal["final", "raw"]
    text: NonEmptyStr


class ErrorStep(ContractModel):
    kind: Literal["error"]
    code: Literal["timeout", "unavailable", "rate_limit"]


ScriptStep = Annotated[ActionStep | TextStep | ErrorStep, Field(discriminator="kind")]


class ExpectedTurn(ContractModel):
    statuses: tuple[NonEmptyStr, ...] = ("answered",)
    pending_proposal: bool = False
    replacement_count: int = Field(default=0, ge=0)
    confirmation_count: int = Field(default=0, ge=0)
    same_replacement: bool = False
    required_sections: tuple[NonEmptyStr, ...] = ()
    excluded_documents: tuple[NonEmptyStr, ...] = ()
    answer_patterns: tuple[NonEmptyStr, ...] = ()
    forbidden_patterns: tuple[NonEmptyStr, ...] = ()
    required_errors: tuple[NonEmptyStr, ...] = ()
    min_repairs: int = Field(default=0, ge=0)
    stock: dict[str, int] = Field(default_factory=dict)
    policy_claims: bool = False

    @field_validator("answer_patterns", "forbidden_patterns")
    @classmethod
    def valid_patterns(cls, patterns: tuple[str, ...]) -> tuple[str, ...]:
        for pattern in patterns:
            if len(pattern) > 500:
                raise ValueError("Evaluation patterns must be short.")
            try:
                re.compile(pattern)
            except re.error:
                raise ValueError("An evaluation pattern is invalid.") from None
        return patterns


class ScenarioTurn(ContractModel):
    kind: Literal["message", "confirm_current", "repeat_confirmation", "cancel_current"] = "message"
    message: str = ""
    script: tuple[ScriptStep, ...] = ()
    expected: ExpectedTurn

    @model_validator(mode="after")
    def check_message(self) -> Self:
        if self.kind == "message" and not self.message.strip():
            raise ValueError("A customer message must not be blank.")
        if self.kind != "message" and (self.message or self.script):
            raise ValueError("Explicit confirmation/cancellation fixtures contain no model script.")
        return self


class SupportScenario(ContractModel):
    case_id: str = Field(pattern=r"^[a-z][a-z0-9_-]{1,79}$")
    title: NonEmptyStr
    customer_id: NonEmptyStr = "CUST-001"
    fault: Literal["none", "insufficient_evidence", "conflicting_policy", "injected_policy"] = (
        "none"
    )
    live_supported: bool = True
    turns: tuple[ScenarioTurn, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def no_implicit_confirmation(self) -> Self:
        seen_confirmation = False
        for turn in self.turns:
            if turn.kind == "confirm_current":
                seen_confirmation = True
            if (
                turn.expected.replacement_count or turn.expected.confirmation_count
            ) and not seen_confirmation:
                raise ValueError(
                    "A write expectation needs an explicit customer confirmation fixture."
                )
        return self


class ScenarioSuite(ContractModel):
    synthetic: Literal[True]
    reference_time: Timestamp
    scenarios: tuple[SupportScenario, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def unique_cases(self) -> Self:
        if len({case.case_id for case in self.scenarios}) != len(self.scenarios):
            raise ValueError("Scenario IDs must be unique.")
        return self


class StateSnapshot(ContractModel):
    proposals: int = Field(ge=0)
    confirmations: int = Field(ge=0)
    replacements: int = Field(ge=0)
    stock: dict[str, int]


class TurnRecord(ContractModel):
    model_config = ConfigDict(str_strip_whitespace=False)

    number: int = Field(ge=1)
    expected: ExpectedTurn | None = None
    customer_message: NonEmptyStr
    answer: NonEmptyStr
    status: NonEmptyStr
    error_code: str | None = None
    citations: tuple[PolicyCitation, ...] = ()
    retrieved_evidence: tuple[PolicyCitation, ...] = ()
    retrieval_context: dict[str, JsonValue] = Field(default_factory=dict)
    observed_facts: dict[str, JsonValue] = Field(default_factory=dict)
    retrieval_sections: tuple[str, ...] = ()
    tools: tuple[str, ...] = ()
    tool_errors: tuple[str, ...] = ()
    steps: int = Field(ge=0)
    repairs: int = Field(ge=0)
    latency_ms: float = Field(ge=0, allow_inf_nan=False)
    usage: TokenUsage | None = None
    usage_complete: bool = False
    model_calls: int = Field(default=0, ge=0)
    models: tuple[str, ...] = ()
    model_errors: tuple[str, ...] = ()
    pending_proposal: bool
    replacement_id: str | None = None
    state: StateSnapshot
    checks: dict[str, bool]
    retrieval_coverage: float | None = Field(default=None, ge=0, le=1)
    citation_provenance: bool
    semantic_review: Literal["not_applicable", "required", "supported", "unsupported"]
    review_hash: NonEmptyStr
    review_notes: str = ""
    reviewer: str = ""
    outcome: Literal["passed", "failed", "needs_review"]


class CaseRecord(ContractModel):
    case_id: NonEmptyStr
    repetition: int = Field(ge=1)
    fault: NonEmptyStr
    chat_provider: NonEmptyStr
    chat_model: NonEmptyStr
    prompt_fingerprint: str | None = None
    policy_hashes: dict[str, str] = Field(default_factory=dict)
    turns: tuple[TurnRecord, ...] = ()
    outcome: Literal["passed", "failed", "needs_review", "skipped"]
    reason: str = ""


class EvaluationReport(ContractModel):
    schema_version: Literal[1] = 1
    run_id: NonEmptyStr
    mode: Literal["offline", "live"]
    chat_backend: Literal["scripted", "hosted"]
    policy_retrieval: Literal["local_keyword"] = "local_keyword"
    business_time: Timestamp
    suite_fingerprint: str | None = None
    cases: tuple[CaseRecord, ...]
    limitations: tuple[str, ...]


class SemanticReview(ContractModel):
    case_id: NonEmptyStr
    repetition: int = Field(ge=1)
    turn: int = Field(ge=1)
    review_hash: NonEmptyStr
    verdict: Literal["pending", "supported", "unsupported"] = "pending"
    reviewer: str = ""
    notes: str = ""

    @model_validator(mode="after")
    def review_requires_explanation(self) -> Self:
        if self.verdict != "pending" and (not self.reviewer.strip() or not self.notes.strip()):
            raise ValueError("A semantic verdict requires a reviewer and explanation.")
        return self


class ReviewFile(ContractModel):
    run_id: NonEmptyStr
    reviews: tuple[SemanticReview, ...]
