from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ToolCall(BaseModel):
    id: str = Field(min_length=1, max_length=200)
    name: str = Field(min_length=1, max_length=100)
    arguments: dict[str, Any]


class Usage(BaseModel):
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    total_tokens: int | None = Field(default=None, ge=0)


class ModelResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(default="", max_length=50000)
    tool_calls: list[ToolCall] = Field(default_factory=list, max_length=6)
    finish_reason: str
    usage: Usage = Field(default_factory=Usage)


class StreamEvent(BaseModel):
    kind: Literal["text", "tool_delta", "complete"]
    text: str = ""
    index: int | None = None
    tool_id: str = ""
    name: str = ""
    arguments: str = ""
    response: ModelResponse | None = None


class ModelRequest(BaseModel):
    messages: list[dict[str, Any]]
    tools: list[dict[str, Any]] = Field(default_factory=list)
    json_output: bool = False
    max_tokens: int = Field(default=2000, ge=64, le=4000)
