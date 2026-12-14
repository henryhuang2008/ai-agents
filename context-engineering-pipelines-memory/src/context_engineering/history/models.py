"""Append-only history events, independent of compacted graph messages."""

from typing import Literal

from pydantic import AwareDatetime, Field, JsonValue, PositiveInt, model_validator

from context_engineering.contracts import Contract, Identifier, TaskIdentity, new_id, utc_now


class HistoryEvent(Contract):
    event_id: Identifier = Field(default_factory=lambda: new_id("evt"))
    identity: TaskIdentity
    run_id: Identifier
    sequence: PositiveInt
    kind: Literal["user", "assistant", "tool_call", "tool_result", "task_transition"]
    occurred_at: AwareDatetime = Field(default_factory=utc_now)
    content: str = ""
    data: dict[str, JsonValue] = Field(default_factory=dict)
    tool_call_id: Identifier | None = None
    operation_id: Identifier | None = None

    @model_validator(mode="after")
    def validate_tool_identity(self) -> "HistoryEvent":
        if self.kind in {"tool_call", "tool_result"}:
            if self.tool_call_id is None or self.operation_id is None:
                raise ValueError("tool events require tool_call_id and operation_id")
        elif self.tool_call_id is not None or self.operation_id is not None:
            raise ValueError("tool identifiers belong only to tool events")
        return self
