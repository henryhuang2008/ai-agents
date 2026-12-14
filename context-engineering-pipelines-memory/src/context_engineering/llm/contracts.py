"""Non-secret model configuration that can be pinned to a task."""

from typing import Literal, Protocol, Sequence

from langchain_core.messages import AIMessage, BaseMessage
from pydantic import Field, JsonValue, PositiveInt

from context_engineering.contracts import Contract, NonEmpty


class ModelConfiguration(Contract):
    provider: Literal["deepseek"] = "deepseek"
    model: NonEmpty
    base_url: NonEmpty
    thinking: Literal["disabled", "enabled"]
    max_output_tokens: PositiveInt


class ModelCallRecord(Contract):
    backend: Literal["deepseek", "fixture"]
    purpose: Literal["investigation", "report", "extraction", "summary"]
    model: NonEmpty
    attempts: PositiveInt
    usage: dict[str, JsonValue] = Field(default_factory=dict)


class ChatAdapter(Protocol):
    backend: Literal["deepseek", "fixture"]
    calls: list[ModelCallRecord]

    def invoke(
        self, messages: Sequence[BaseMessage], *, purpose: str,
        tools: list[dict] | None = None, json_mode: bool = False,
    ) -> AIMessage: ...
