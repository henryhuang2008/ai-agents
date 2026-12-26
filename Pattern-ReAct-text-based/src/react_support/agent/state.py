"""Session and transaction contracts; trusted services perform authorization."""

from typing import Literal, Self

from pydantic import ConfigDict, Field, JsonValue, model_validator

from react_support.llm.schemas import ChatMessage, LLMError, TokenUsage
from react_support.models.business_models import DeliveryEstimate
from react_support.models.schemas import ContractModel, NonEmptyStr, Timestamp
from react_support.rag.schemas import PolicyCitation
from react_support.tools.schemas import ToolError, ToolResult


class PendingProposal(ContractModel):
    proposal_id: NonEmptyStr
    customer_id: NonEmptyStr
    order_id: NonEmptyStr
    item_id: NonEmptyStr
    product_id: NonEmptyStr
    operation: Literal["replacement"] = "replacement"
    quantity: int = Field(gt=0)
    policy_citations: tuple[PolicyCitation, ...] = Field(min_length=1)
    delivery_estimate: DeliveryEstimate
    created_at: Timestamp
    expires_at: Timestamp

    @model_validator(mode="after")
    def check_proposal(self) -> Self:
        if self.expires_at <= self.created_at:
            raise ValueError("Proposal expiry must be after creation.")
        if self.delivery_estimate.product_id != self.product_id:
            raise ValueError("Proposal and delivery estimate must refer to the same product.")
        return self


class Confirmation(ContractModel):
    confirmation_id: NonEmptyStr
    proposal_id: NonEmptyStr
    customer_id: NonEmptyStr
    confirmed_at: Timestamp
    expires_at: Timestamp
    consumed_at: Timestamp | None = None

    @model_validator(mode="after")
    def check_timestamps(self) -> Self:
        if self.expires_at <= self.confirmed_at:
            raise ValueError("Confirmation expiry must be after confirmation.")
        if self.consumed_at is not None:
            if not self.confirmed_at <= self.consumed_at < self.expires_at:
                raise ValueError("Consumption must occur within the confirmation's lifetime.")
        return self


class Replacement(ContractModel):
    replacement_id: NonEmptyStr
    proposal_id: NonEmptyStr
    confirmation_id: NonEmptyStr
    idempotency_key: NonEmptyStr
    customer_id: NonEmptyStr
    order_id: NonEmptyStr
    item_id: NonEmptyStr
    product_id: NonEmptyStr
    quantity: int = Field(gt=0)
    status: Literal["created", "processing", "shipped"] = "created"
    simulated: Literal[True] = True
    created_at: Timestamp
    delivery_estimate: DeliveryEstimate

    @model_validator(mode="after")
    def check_product(self) -> Self:
        if self.product_id != self.delivery_estimate.product_id:
            raise ValueError("Replacement and delivery estimate must refer to the same product.")
        return self


class ToolTrace(ContractModel):
    model_config = ConfigDict(str_strip_whitespace=False)

    tool_name: NonEmptyStr
    arguments: dict[str, JsonValue]
    observation: ToolResult[JsonValue]
    duration_ms: float | None = Field(default=None, ge=0, allow_inf_nan=False)


class ModelTrace(ContractModel):
    provider: NonEmptyStr | None = None
    model: NonEmptyStr | None = None
    duration_ms: float = Field(ge=0, allow_inf_nan=False)
    usage: TokenUsage | None = None
    error: LLMError | None = None
    protocol_error: NonEmptyStr | None = None


class SessionResponse(ContractModel):
    answer: NonEmptyStr
    error: ToolError | None = None
    citations: tuple[PolicyCitation, ...] = ()
    tool_trace: tuple[ToolTrace, ...] = ()
    model_trace: tuple[ModelTrace, ...] = ()
    pending_proposal: PendingProposal | None = None
    replacement: Replacement | None = None
    status: Literal[
        "answered",
        "clarification",
        "insufficient_evidence",
        "tool_failure",
        "model_failure",
        "format_error",
        "step_limit",
        "context_limit",
        "timeout",
        "busy",
    ] = "answered"
    tool_steps: int = Field(default=0, ge=0)
    repairs: int = Field(default=0, ge=0)


class SessionState(ContractModel):
    session_id: NonEmptyStr
    customer_id: NonEmptyStr
    messages: tuple[ChatMessage, ...] = ()
    evidence: tuple[PolicyCitation, ...] = ()
    pending_proposal: PendingProposal | None = None

    @model_validator(mode="after")
    def check_customer(self) -> Self:
        if self.pending_proposal is not None:
            if self.pending_proposal.customer_id != self.customer_id:
                raise ValueError("Pending proposal must belong to the session customer.")
        return self
