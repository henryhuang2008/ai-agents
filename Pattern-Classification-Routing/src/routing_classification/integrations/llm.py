"""Provider-neutral LLM operations using a configurable LangChain chat model."""

import json
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_core.tools import BaseTool
from langchain_deepseek import ChatDeepSeek

from routing_classification.classification import INSTRUCTIONS, parse_classification
from routing_classification.core.config import Settings
from routing_classification.core.errors import WorkflowError
from routing_classification.core.schemas import Classification


def create_chat_model(settings: Settings) -> BaseChatModel:
    """Default provider adapter; callers may instead inject another LangChain chat model."""
    key = settings.llm_api_key
    if key is None or not key.get_secret_value().strip():
        raise WorkflowError("missing_api_key", "Set LLM_API_KEY in the environment or .env.")
    return ChatDeepSeek(
        model=settings.llm_model,
        api_key=key,
        base_url=str(settings.llm_base_url),
        temperature=0,
        max_tokens=2048,
        timeout=settings.llm_timeout_seconds,
        max_retries=0,
    )


class LLMClient:
    def __init__(self, settings: Settings, *, chat_model: BaseChatModel | None = None) -> None:
        self.settings = settings
        self.model_calls = 0
        self._client: Any = chat_model

    def _model(self) -> Any:
        if self._client is None:
            self._client = create_chat_model(self.settings)
        return self._client

    def classify(self, request: str) -> Classification:
        try:
            prompt = INSTRUCTIONS.replace("{max_tasks}", str(self.settings.max_tasks))
            prompt += "\nOutput schema:\n" + json.dumps(Classification.model_json_schema())
            messages = [
                SystemMessage(content=prompt),
                HumanMessage(content=json.dumps({"request": request}, ensure_ascii=False)),
            ]
            runnable = self._model().bind(response_format={"type": "json_object"})
            self.model_calls += 1
            reply = runnable.invoke(messages)
            if (
                not isinstance(reply, AIMessage)
                or not isinstance(reply.content, str)
                or reply.tool_calls
                or reply.invalid_tool_calls
                or reply.additional_kwargs.get("refusal")
                or reply.response_metadata.get("finish_reason") not in (None, "stop")
            ):
                raise WorkflowError(
                    "invalid_classification", "The LLM returned an invalid classification."
                )
            try:
                return parse_classification(reply.content)
            except ValueError:
                raise WorkflowError(
                    "invalid_classification", "The LLM returned an invalid classification."
                ) from None
        except WorkflowError:
            raise
        except Exception:
            raise WorkflowError(
                "model_failure", "LLM classification failed; check model configuration."
            ) from None

    def respond(self, messages: list[BaseMessage], tool: BaseTool) -> AIMessage:
        try:
            runnable = self._model().bind_tools([tool])
            self.model_calls += 1
            reply = runnable.invoke(messages)
            if not isinstance(reply, AIMessage):
                raise ValueError("Expected an assistant message.")
            return reply
        except WorkflowError:
            raise
        except Exception:
            raise WorkflowError(
                "model_failure", "LLM agent call failed; check model configuration."
            ) from None
