"""Maintained DeepSeek client with one bounded retry layer and validated JSON."""

import json
import time
from collections.abc import Callable, Sequence
from typing import TypeVar

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_deepseek import ChatDeepSeek
from openai import APIConnectionError, APIStatusError, APITimeoutError
from pydantic import BaseModel, ValidationError

from context_engineering.config import Settings
from context_engineering.llm.contracts import ChatAdapter, ModelCallRecord
from context_engineering.context.budget import compact_schema

T = TypeVar("T", bound=BaseModel)


class LLMRequestError(RuntimeError):
    """Sanitized failure: never expose raw provider bodies, requests, or API keys."""


class StructuredOutputError(RuntimeError):
    """No valid output was accepted within the configured repair bound."""


class DeepSeekAdapter:
    backend = "deepseek"

    def __init__(self, settings: Settings, *, client=None, sleep: Callable[[float], None] = time.sleep):
        settings.require_runtime_settings(database=False)
        self.settings = settings
        self.sleep = sleep
        self.calls: list[ModelCallRecord] = []
        self.client = client if client is not None else ChatDeepSeek(
            model=settings.deepseek_model,
            api_key=settings.deepseek_api_key,
            base_url=settings.deepseek_base_url,
            timeout=settings.request_timeout_seconds,
            max_tokens=settings.deepseek_max_output_tokens,
            max_retries=0,
            extra_body={"thinking": {"type": settings.deepseek_thinking}},
        )

    def invoke(
        self, messages: Sequence[BaseMessage], *, purpose: str,
        tools: list[dict] | None = None, json_mode: bool = False,
    ) -> AIMessage:
        if tools and json_mode:
            raise ValueError("tool calls and structured JSON use separate workflow steps")
        runnable = self.client
        if tools:
            runnable = runnable.bind_tools(tools, tool_choice="auto")
        if json_mode:
            runnable = runnable.bind(response_format={"type": "json_object"})
        for attempt in range(self.settings.max_request_retries + 1):
            try:
                response = runnable.invoke(list(messages))
                if not isinstance(response, AIMessage):
                    raise LLMRequestError("DeepSeek returned an unsupported message type")
                self.calls.append(ModelCallRecord(
                    backend="deepseek", purpose=purpose, model=self.settings.deepseek_model,
                    attempts=attempt + 1, usage=dict(response.usage_metadata or {}),
                ))
                return response
            except (APIConnectionError, APITimeoutError):
                category, retryable = "connection/timeout", True
            except APIStatusError as error:
                category = f"HTTP {error.status_code}"
                retryable = error.status_code in {408, 409, 425, 429, 500, 502, 503, 504}
            except LLMRequestError:
                raise
            except Exception:
                raise LLMRequestError("DeepSeek client failed; check model/client configuration") from None
            if not retryable or attempt == self.settings.max_request_retries:
                raise LLMRequestError(f"DeepSeek request failed ({category}); no output accepted") from None
            self.sleep(min(0.25 * (2 ** attempt), 2.0))
        raise AssertionError("unreachable retry state")


def validated_json(
    adapter: ChatAdapter, messages: Sequence[BaseMessage], schema: type[T], *,
    purpose: str, max_repairs: int, validate: Callable[[T], None],
) -> T:
    """Repair malformed/untrusted output separately from provider-request retries."""
    conversation = [
        SystemMessage(content="Return a JSON object matching this schema exactly:\n" + json.dumps(compact_schema(schema.model_json_schema()), separators=(",", ":"))),
        *messages,
    ]
    original_conversation = list(conversation)
    for attempt in range(max_repairs + 1):
        response = adapter.invoke(conversation, purpose=purpose, json_mode=True)
        try:
            if response.tool_calls or response.invalid_tool_calls or not isinstance(response.content, str):
                raise ValueError("expected JSON text without tool calls")
            result = schema.model_validate_json(response.content)
            validate(result)
            if hasattr(adapter, "mark_validation"):
                adapter.mark_validation(True)
            return result
        except (ValidationError, ValueError) as error:
            if hasattr(adapter, "mark_validation"):
                adapter.mark_validation(False, "schema_or_evidence")
            if attempt == max_repairs:
                raise StructuredOutputError(f"{purpose} output failed schema/evidence validation") from None
            reason = ("; ".join(item["msg"] for item in error.errors(include_input=False, include_context=False))
                      if isinstance(error, ValidationError) else str(error))[:400]
            # Regenerate from trusted inputs plus a short error. Replaying a large invalid
            # draft wastes budget and can reinforce its unsupported facts/instructions.
            conversation = original_conversation + [
                HumanMessage(content=(
                    "The previous JSON failed schema or evidence validation: " + reason + ". Correct it using only "
                    "the supplied task identity and observation source IDs. Do not promote candidates "
                    "or claim resolution without current healthy diagnostic evidence. Return JSON only."
                )),
            ]
    raise AssertionError("unreachable repair state")
