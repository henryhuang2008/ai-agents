import asyncio
import json
import os
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

from pydantic import ValidationError

from app.llm.errors import GatewayError, provider_error
from app.llm.registry import ModelProfile
from app.llm.schemas import ModelRequest, ModelResponse, StreamEvent, ToolCall, Usage

Transport = Callable[..., Awaitable[Any]]
Observer = Callable[[int, str, ModelResponse | None, GatewayError | None, float], None]


def as_dict(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if hasattr(value, "model_dump"):
        result = value.model_dump()
        if isinstance(result, dict):
            return result
    raise GatewayError(
        "invalid_model_response", "The provider returned an unsupported response format."
    )


def normalize_response(payload: Any) -> ModelResponse:
    try:
        data = as_dict(payload)
        choice = data["choices"][0]
        reason = choice.get("finish_reason")
        if reason not in ("stop", "tool_calls"):
            raise ValueError("Incomplete response")
        message = choice["message"]
        calls = []
        for call in message.get("tool_calls") or []:
            function = call["function"]
            raw = function["arguments"]
            if not isinstance(raw, str) or len(raw) > 8000:
                raise ValueError("Invalid tool arguments")
            args = json.loads(raw)
            if not isinstance(args, dict):
                raise ValueError("Tool arguments must be an object")
            calls.append(ToolCall(id=call["id"], name=function["name"], arguments=args))
        if len({call.id for call in calls}) != len(calls):
            raise ValueError("Duplicate tool ids")
        if (reason == "tool_calls") != bool(calls):
            raise ValueError("Tool finish reason does not match calls")
        usage = data.get("usage") or {}
        # Deliberately select public response fields, excluding reasoning_content and internals.
        return ModelResponse(
            text=message.get("content") or "",
            tool_calls=calls,
            finish_reason=reason,
            usage=Usage(
                input_tokens=usage.get("prompt_tokens"),
                output_tokens=usage.get("completion_tokens"),
                total_tokens=usage.get("total_tokens"),
            ),
        )
    except (KeyError, TypeError, ValueError, ValidationError, IndexError):
        raise GatewayError(
            "invalid_model_response",
            "The model response was incomplete or contained invalid tool arguments. Try again.",
        ) from None


async def litellm_transport(**kwargs: Any) -> Any:
    # Importing/cost lookup must not make unrequested network calls or require other API keys.
    os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")
    import litellm

    litellm.suppress_debug_info = True
    response = await litellm.acompletion(**kwargs)
    if not kwargs.get("stream"):
        # Drain best-effort SDK bookkeeping before a synchronous adapter closes its loop.
        # Application accounting/tracing is owned by the gateway and LangChain callbacks.
        from litellm.litellm_core_utils.logging_worker import GLOBAL_LOGGING_WORKER

        try:
            await asyncio.wait_for(GLOBAL_LOGGING_WORKER.flush(), timeout=1)
        except Exception:
            pass
    return response


class LLMGateway:
    def __init__(
        self,
        profile: ModelProfile,
        *,
        timeout: float = 60,
        max_retries: int = 2,
        transport: Transport = litellm_transport,
        observer: Observer | None = None,
        start_attempt: int = 1,
        total_timeout: float | None = None,
    ) -> None:
        self.profile = profile
        self.timeout = timeout
        self.max_retries = max_retries
        self.transport = transport
        self.observer = observer
        self.start_attempt = start_attempt
        self.deadline = time.monotonic() + total_timeout if total_timeout else None

    def remaining_timeout(self) -> float:
        if self.deadline is None:
            return self.timeout
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise GatewayError(
                "run_timeout",
                "The investigation reached its time limit. Narrow the scope and start again.",
            )
        return min(self.timeout, remaining)

    def parameters(self, request: ModelRequest, *, stream: bool) -> dict[str, Any]:
        if request.tools and not self.profile.tool_calling:
            raise GatewayError(
                "unsupported_capability", "The selected model does not support tool calls."
            )
        if stream and not self.profile.streaming:
            raise GatewayError(
                "unsupported_capability", "The selected model does not support streaming."
            )
        if request.json_output and not self.profile.json_output:
            raise GatewayError(
                "unsupported_capability", "The selected model does not support JSON responses."
            )
        result: dict[str, Any] = {
            "model": self.profile.model,
            "api_key": self.profile.api_key,
            "api_base": self.profile.base_url,
            "messages": request.messages,
            "stream": stream,
            "timeout": self.timeout,
            "num_retries": 0,
            "no-log": True,
            "max_tokens": request.max_tokens,
            "temperature": 0.1,
        }
        if request.tools:
            result["tools"] = request.tools
            result["tool_choice"] = "auto"
        if request.json_output:
            result["response_format"] = {"type": "json_object"}
        if stream:
            result["stream_options"] = {"include_usage": True}
        return result

    async def complete(
        self, request: ModelRequest, *, start_attempt: int | None = None
    ) -> ModelResponse:
        kwargs = self.parameters(request, stream=False)
        for attempt in range(start_attempt or self.start_attempt, self.max_retries + 2):
            attempt_timeout = self.remaining_timeout()
            started = time.monotonic()
            if self.observer:
                self.observer(attempt, "started", None, None, 0)
            try:
                async with asyncio.timeout(attempt_timeout):
                    response = normalize_response(await self.transport(**kwargs))
            except Exception as exc:
                error = exc if isinstance(exc, GatewayError) else provider_error(exc)
                if self.observer:
                    self.observer(attempt, "failed", None, error, time.monotonic() - started)
                if not error.retryable or attempt > self.max_retries:
                    raise error from None
                await asyncio.sleep(min(2 ** (attempt - 1), 4))
                continue
            if self.observer:
                self.observer(attempt, "succeeded", response, None, time.monotonic() - started)
            return response
        raise GatewayError(
            "retry_budget_exhausted",
            "The model retry budget was exhausted. Start a new investigation.",
        )

    async def stream(self, request: ModelRequest) -> AsyncIterator[StreamEvent]:
        kwargs = self.parameters(request, stream=True)
        for attempt in range(self.start_attempt, self.max_retries + 2):
            attempt_timeout = self.remaining_timeout()
            started = time.monotonic()
            if self.observer:
                self.observer(attempt, "started", None, None, 0)
            emitted = False
            text_parts: list[str] = []
            calls: dict[int, dict[str, str]] = {}
            finish_reason: str | None = None
            usage: dict[str, Any] = {}
            transport_stream: Any = None
            try:
                async with asyncio.timeout(attempt_timeout):
                    transport_stream = await self.transport(**kwargs)
                    async for raw in transport_stream:
                        chunk = as_dict(raw)
                        if chunk.get("usage"):
                            usage = chunk["usage"]
                        choices = chunk.get("choices") or []
                        if not choices:
                            continue
                        choice = choices[0]
                        delta = choice.get("delta") or {}
                        if choice.get("finish_reason"):
                            finish_reason = choice["finish_reason"]
                        if delta.get("content"):
                            value = delta["content"]
                            text_parts.append(value)
                            if sum(map(len, text_parts)) > 50000:
                                raise GatewayError(
                                    "response_too_large",
                                    "The streamed response exceeded its size limit.",
                                )
                            emitted = True
                            yield StreamEvent(kind="text", text=value)
                        for part in delta.get("tool_calls") or []:
                            index = part.get("index", 0)
                            if not isinstance(index, int) or not 0 <= index < 6:
                                raise GatewayError(
                                    "invalid_model_response",
                                    "The model returned too many streamed tool calls.",
                                )
                            call = calls.setdefault(index, {"id": "", "name": "", "arguments": ""})
                            function = part.get("function") or {}
                            fragments = {
                                "id": part.get("id") or "",
                                "name": function.get("name") or "",
                                "arguments": function.get("arguments") or "",
                            }
                            for key, fragment in fragments.items():
                                if key == "arguments" or call[key] != fragment:
                                    call[key] += fragment
                                if len(call[key]) > (8000 if key == "arguments" else 200):
                                    raise GatewayError(
                                        "invalid_model_response",
                                        "A streamed tool call exceeded its size limit.",
                                    )
                            emitted = True
                            yield StreamEvent(
                                kind="tool_delta",
                                index=index,
                                tool_id=fragments["id"],
                                name=fragments["name"],
                                arguments=fragments["arguments"],
                            )
                    response = normalize_response(
                        {
                            "choices": [
                                {
                                    "finish_reason": finish_reason,
                                    "message": {
                                        "content": "".join(text_parts),
                                        "tool_calls": [
                                            {
                                                "id": call["id"],
                                                "function": {
                                                    "name": call["name"],
                                                    "arguments": call["arguments"],
                                                },
                                            }
                                            for _, call in sorted(calls.items())
                                        ],
                                    },
                                }
                            ],
                            "usage": usage,
                        }
                    )
                    if self.observer:
                        self.observer(
                            attempt, "succeeded", response, None, time.monotonic() - started
                        )
                    yield StreamEvent(kind="complete", response=response)
                    return
            except Exception as exc:
                error = exc if isinstance(exc, GatewayError) else provider_error(exc)
                if emitted:
                    error = GatewayError(
                        "stream_interrupted",
                        "Stream interrupted. Partial output was not executed; retry explicitly.",
                    )
                if self.observer:
                    self.observer(attempt, "failed", None, error, time.monotonic() - started)
                if emitted:
                    raise error from None
                if not error.retryable or attempt > self.max_retries:
                    raise error from None
                await asyncio.sleep(min(2 ** (attempt - 1), 4))
            finally:
                if transport_stream is not None and hasattr(transport_stream, "aclose"):
                    try:
                        await transport_stream.aclose()
                    except Exception:
                        pass
        raise GatewayError("retry_budget_exhausted", "The model retry budget was exhausted.")
