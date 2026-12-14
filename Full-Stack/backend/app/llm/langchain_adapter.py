import asyncio
from collections.abc import AsyncIterator, Sequence
from typing import Any

from langchain_core.callbacks import AsyncCallbackManagerForLLMRun, CallbackManagerForLLMRun
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    AIMessageChunk,
    BaseMessage,
    convert_to_openai_messages,
)
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult
from langchain_core.runnables import Runnable
from pydantic import ConfigDict, Field

from app.llm.gateway import LLMGateway
from app.llm.schemas import ModelRequest, ModelResponse


class GatewayChatModel(BaseChatModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)
    gateway: LLMGateway = Field(exclude=True, repr=False)

    @property
    def _llm_type(self) -> str:
        return "incident-llm-gateway"

    @property
    def _identifying_params(self) -> dict[str, Any]:
        return {"provider": self.gateway.profile.provider, "model": self.gateway.profile.model}

    def bind_tools(
        self, tools: Sequence[Any], *, tool_choice: str | None = None, **kwargs: Any
    ) -> Runnable[Any, AIMessage]:
        if tool_choice not in (None, "auto"):
            raise ValueError("Only automatic read-tool selection is supported")
        return self.bind(tools=list(tools), **kwargs)

    def request(self, messages: list[BaseMessage], **kwargs: Any) -> ModelRequest:
        converted = convert_to_openai_messages(messages, include_id=False)
        return ModelRequest(
            messages=converted,
            tools=kwargs.get("tools", []),
            json_output=kwargs.get("json_output", False),
            max_tokens=kwargs.get("max_tokens", 2000),
        )

    @staticmethod
    def result(response: ModelResponse) -> ChatResult:
        message = AIMessage(
            content=response.text,
            tool_calls=[
                {"id": call.id, "name": call.name, "args": call.arguments, "type": "tool_call"}
                for call in response.tool_calls
            ],
            response_metadata={
                "finish_reason": response.finish_reason,
                "usage": response.usage.model_dump(),
            },
        )
        if response.usage.input_tokens is not None and response.usage.output_tokens is not None:
            message.usage_metadata = {
                "input_tokens": response.usage.input_tokens,
                "output_tokens": response.usage.output_tokens,
                "total_tokens": response.usage.total_tokens
                or response.usage.input_tokens + response.usage.output_tokens,
            }
        return ChatResult(generations=[ChatGeneration(message=message)])

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        return self.result(asyncio.run(self.gateway.complete(self.request(messages, **kwargs))))

    async def _agenerate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: AsyncCallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        return self.result(await self.gateway.complete(self.request(messages, **kwargs)))

    async def _astream(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: AsyncCallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[ChatGenerationChunk]:
        async for event in self.gateway.stream(self.request(messages, **kwargs)):
            if event.kind == "text":
                chunk = AIMessageChunk(content=event.text)
            elif event.kind == "tool_delta":
                chunk = AIMessageChunk(
                    content="",
                    tool_call_chunks=[
                        {
                            "id": event.tool_id or None,
                            "name": event.name or None,
                            "args": event.arguments,
                            "index": event.index,
                            "type": "tool_call_chunk",
                        }
                    ],
                )
            else:
                chunk = AIMessageChunk(
                    content="",
                    response_metadata={
                        "finish_reason": event.response.finish_reason
                        if event.response
                        else "unknown",
                        "usage": event.response.usage.model_dump() if event.response else {},
                    },
                )
            yield ChatGenerationChunk(message=chunk)
