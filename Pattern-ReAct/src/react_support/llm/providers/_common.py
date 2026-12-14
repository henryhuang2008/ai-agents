"""Normal LangChain text invocation and shared response normalization."""

from collections.abc import Sequence
from typing import Protocol

from langchain_core.messages import AIMessage

from react_support.config import ChatProvider
from react_support.llm.errors import invalid_response
from react_support.llm.schemas import ChatMessage, ChatResult, TokenUsage


class TextClient(Protocol):
    def invoke(self, input: list[dict[str, str]]) -> AIMessage: ...


class LangChainTextAdapter:
    def __init__(self, *, provider: ChatProvider, model: str, client: TextClient) -> None:
        self.provider = provider
        self.model = model
        self._client = client

    def generate(self, messages: Sequence[ChatMessage]) -> ChatResult:
        response = self._client.invoke(
            [{"role": message.role, "content": message.content} for message in messages]
        )
        if not isinstance(response, AIMessage):
            raise invalid_response("The selected LLM returned an unsupported response format.")
        if (
            response.tool_calls
            or response.invalid_tool_calls
            or response.additional_kwargs.get("tool_calls")
            or response.additional_kwargs.get("function_call")
            or response.additional_kwargs.get("executed_tools")
            or response.response_metadata.get("finish_reason") in {"tool_calls", "function_call"}
        ):
            raise invalid_response(
                "Native or provider-executed tools are not allowed in this agent."
            )
        metadata = response.response_metadata
        if metadata.get("finish_reason") in {"length", "max_tokens", "content_filter"}:
            raise invalid_response("The selected LLM returned an incomplete or filtered response.")
        text = _text_content(response.content)
        if not text.strip():
            raise invalid_response("The selected LLM returned no usable text.")
        model = metadata.get("model_name") or metadata.get("model")
        if not isinstance(model, str) or not model.strip():
            model = self.model
        request_id = metadata.get("request_id") or metadata.get("_request_id")
        if not isinstance(request_id, str) or not request_id.strip():
            request_id = None
        return ChatResult(
            text=text,
            provider=self.provider,
            model=model,
            usage=_usage(response),
            request_id=request_id,
        )


def _text_content(content: str | list[str | dict]) -> str:
    if isinstance(content, str):
        return content
    text: list[str] = []
    for block in content:
        if isinstance(block, str):
            text.append(block)
        elif isinstance(block, dict) and block.get("type") == "text":
            if not isinstance(block.get("text"), str):
                raise invalid_response("The selected LLM returned an invalid text block.")
            text.append(block["text"])
        elif isinstance(block, dict) and block.get("type") in {"reasoning", "thinking"}:
            # Do not expose model reasoning metadata in the customer-facing result.
            continue
        else:
            raise invalid_response("The selected LLM returned a non-text response block.")
    return "".join(text)


def _usage(response: AIMessage) -> TokenUsage | None:
    metadata = response.response_metadata
    sources = [response.usage_metadata, metadata.get("token_usage"), metadata.get("usage")]
    counts: dict[str, int | None] = {}
    for normalized, aliases in {
        "input_tokens": ("input_tokens", "prompt_tokens"),
        "output_tokens": ("output_tokens", "completion_tokens"),
        "total_tokens": ("total_tokens",),
    }.items():
        counts[normalized] = None
        for source in sources:
            if not isinstance(source, dict):
                continue
            for alias in aliases:
                count = source.get(alias)
                if isinstance(count, int) and not isinstance(count, bool) and count >= 0:
                    counts[normalized] = count
                    break
            if counts[normalized] is not None:
                break
    if all(count is None for count in counts.values()):
        return None
    return TokenUsage(**counts)
