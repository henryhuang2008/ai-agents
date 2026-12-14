"""Small contracts shared by the tools, model and graph."""

from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Problem = Literal["mechanical_failure", "accidental_damage", "unknown"]
OptionKind = Literal["return_request", "warranty_assessment", "protection_assessment"]
Route = Literal["direct", "rules", "clarify", "reflect", "human_review"]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True, allow_inf_nan=False)


class Request(Contract):
    """Customer claims only; verified order facts cannot be supplied here."""

    intent: Literal[
        "tracking",
        "return",
        "warranty",
        "protection",
        "recommendation",
        "delivery_dispute",
        "unknown",
    ]
    order_id: Text | None = None
    refund_requested: bool = False
    requested_refund: Decimal | None = Field(default=None, ge=0, decimal_places=2)
    exception_requested: bool = False
    reported_problem: Problem = "unknown"
    urgency: Text | None = None


class Order(Contract):
    model_config = ConfigDict(frozen=True, extra="forbid")

    order_id: Text
    product: Text
    delivery_age_days: int | None = Field(default=None, ge=0)
    condition: Literal["unopened", "opened", "defective"] | None = None
    damage_type: Literal["mechanical_failure", "accidental_damage"] | None = None
    tracking: Literal["in_transit", "delivered", "delayed"]
    protection: Literal["none", "standard", "plus"] | None = None
    original_packaging: bool | None = None
    proof_of_purchase: bool | None = None
    price: Decimal = Field(ge=0)


class OrderResult(Contract):
    source: Literal["mock_tool"] = "mock_tool"
    found: bool
    order: Order | None = None

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if self.found != (self.order is not None):
            raise ValueError("found must match the presence of an order")
        return self


class SupportOption(Contract):
    kind: OptionKind
    eligible: bool | None
    reason: Text
    missing_fields: list[str] = Field(default_factory=list)


class SupportResult(Contract):
    source: Literal["mock_tool"] = "mock_tool"
    order_id: Text
    found: bool
    reported_problem: Problem
    options: list[SupportOption] = Field(default_factory=list)
    refund_limit: Decimal = Field(default=Decimal("500"), ge=0)


class Decision(Contract):
    route: Route
    reason: Text
    answer: Text | None = None


class Draft(Contract):
    answer: Text
    covered_options: list[OptionKind]
    next_step: Literal[
        "return_request",
        "warranty_assessment",
        "protection_assessment",
        "tracking",
        "explain_options",
    ]


class Issue(Contract):
    problem: Text
    required_change: Text


class Review(Contract):
    passed: bool
    issues: list[Issue]

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if self.passed != (not self.issues):
            raise ValueError("A passing review has no issues; a failed review needs issues")
        return self


class Result(Contract):
    status: Literal["answered", "clarification_needed", "human_review", "technical_failure"]
    route: Route | None = None
    reason: Text
    answer: Text | None = None
    revisions: int = Field(default=0, ge=0, le=2)
    reviews: int = Field(default=0, ge=0, le=3)
    tool_calls: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if (self.status == "answered") != (self.answer is not None):
            raise ValueError("Only an answered result exposes an answer")
        return self
