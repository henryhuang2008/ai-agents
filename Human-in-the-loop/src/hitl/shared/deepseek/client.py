from collections.abc import Sequence

from langchain_core.messages import BaseMessage, ToolMessage
from langchain_openai import ChatOpenAI

from hitl.app.config import Settings


class DeepSeekConfigurationError(RuntimeError):
    """Raised when a live DeepSeek client cannot be configured safely."""


class DeepSeekRequestBudget:
    """Bounds provider requests and proposed tool calls for one demonstration."""

    def __init__(self, max_requests: int, max_tool_calls: int) -> None:
        self.max_requests = max_requests
        self.max_tool_calls = max_tool_calls
        self.requests = 0
        self.tool_calls = 0

    def record_request(self) -> None:
        if self.requests >= self.max_requests:
            raise RuntimeError("DeepSeek request budget exceeded")
        self.requests += 1

    def record_tool_calls(self, count: int) -> None:
        if self.tool_calls + count > self.max_tool_calls:
            raise RuntimeError("DeepSeek tool-call budget exceeded")
        self.tool_calls += count


class DeepSeekClient:
    """Small provider wrapper used by Stage 1 validation and later workflow adapters."""

    def __init__(self, settings: Settings) -> None:
        if not settings.has_deepseek_credentials:
            raise DeepSeekConfigurationError("DEEPSEEK_API_KEY is required for DeepSeek requests")
        self._model = ChatOpenAI(
            api_key=settings.deepseek_api_key,
            base_url=settings.deepseek_base_url,
            model=settings.deepseek_model,
            timeout=settings.deepseek_timeout_seconds,
            max_retries=settings.deepseek_max_retries,
        )
        self.budget = DeepSeekRequestBudget(
            settings.deepseek_max_requests,
            settings.deepseek_max_tool_calls,
        )

    def invoke(self, messages: Sequence[BaseMessage]) -> BaseMessage:
        self.budget.record_request()
        return self._model.invoke(list(messages))

    def bind_tools(self, tools: list[object]) -> "BoundDeepSeekClient":
        return BoundDeepSeekClient(self, self._model.bind_tools(tools))


class BoundDeepSeekClient:
    def __init__(self, client: DeepSeekClient, model: object) -> None:
        self._client = client
        self._model = model

    def invoke(self, messages: Sequence[BaseMessage]) -> BaseMessage:
        self._client.budget.record_request()
        response = self._model.invoke(list(messages))
        tool_calls = getattr(response, "tool_calls", []) or []
        self._client.budget.record_tool_calls(len(tool_calls))
        return response


def append_tool_result(
    messages: Sequence[BaseMessage],
    tool_call_id: str,
    result: str,
) -> list[BaseMessage]:
    """Return messages with a provider-compatible tool result appended."""

    return [*messages, ToolMessage(content=result, tool_call_id=tool_call_id)]
