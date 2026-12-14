"""The two model operations; tests supply an offline implementation."""

from typing import Protocol

from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.tools import BaseTool

from routing_classification.core.schemas import Classification


class Model(Protocol):
    def classify(self, request: str) -> Classification: ...

    def respond(self, messages: list[BaseMessage], tool: BaseTool) -> AIMessage: ...
