"""Small, strict contracts for classifier decisions, tool traces, and results."""

from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

Intent = Literal["order_status", "product_info", "support_policy"]
PolicyCode = Literal["prohibited_action", "policy_override"]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, hide_input_in_errors=True)


class Task(Contract):
    intent: Intent
    query: str = Field(min_length=1, max_length=10000)


class Classification(Contract):
    is_safe: StrictBool
    policy_violation: PolicyCode | None
    outcome: Literal["ready", "blocked", "needs_clarification", "unsupported"]
    tasks: list[Task] = Field(max_length=10)
    message: str | None

    @model_validator(mode="after")
    def validate_decision(self) -> Self:
        if self.is_safe and self.policy_violation is not None:
            raise ValueError("Safe decisions cannot contain a violation.")
        if not self.is_safe:
            if self.policy_violation is None or self.outcome != "blocked" or self.tasks:
                raise ValueError("Unsafe decisions must block the entire request with no tasks.")
        elif self.outcome == "blocked":
            raise ValueError("Safe decisions cannot block.")
        if self.outcome == "ready":
            if not self.tasks or self.message is not None:
                raise ValueError("Ready decisions require tasks and no message.")
        elif self.tasks or not self.message or not self.message.strip():
            raise ValueError("Terminal decisions require no tasks and a message.")
        return self


class ToolExecution(Contract):
    name: str
    arguments: dict[str, Any]
    result: dict[str, Any]


class AgentResult(Contract):
    intent: Intent
    agent: str
    tools: list[ToolExecution]
    answer: str = Field(min_length=1)


class ErrorDetail(Contract):
    code: str
    message: str


class WorkflowResult(Contract):
    status: Literal["completed", "blocked", "needs_clarification", "unsupported", "failed"]
    classification: Classification | None = None
    results: list[AgentResult] = Field(default_factory=list)
    error: ErrorDetail | None = None
