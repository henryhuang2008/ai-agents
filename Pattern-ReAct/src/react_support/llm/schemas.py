"""Text generation contracts; these do not contain native tool-call payloads."""

from typing import Literal

from pydantic import Field

from react_support.config import ChatProvider
from react_support.models.schemas import ContractModel, NonEmptyStr


class ChatMessage(ContractModel):
    role: Literal["system", "user", "assistant"]
    content: NonEmptyStr


class TokenUsage(ContractModel):
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    total_tokens: int | None = Field(default=None, ge=0)


class ChatResult(ContractModel):
    text: NonEmptyStr
    provider: ChatProvider
    model: NonEmptyStr
    usage: TokenUsage | None = None
    request_id: NonEmptyStr | None = None
    duration_ms: float | None = Field(default=None, ge=0, allow_inf_nan=False)


class LLMError(ContractModel):
    code: Literal[
        "authentication",
        "rate_limit",
        "timeout",
        "invalid_model",
        "invalid_request",
        "unavailable",
        "invalid_response",
        "configuration",
    ]
    message: NonEmptyStr
    retryable: bool = False
