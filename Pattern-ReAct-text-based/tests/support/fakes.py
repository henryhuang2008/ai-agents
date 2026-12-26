"""Deterministic doubles without credentials, provider calls, or real delays."""

from collections import deque
from collections.abc import Sequence

from langchain_core.messages import AIMessage

from react_support.llm.schemas import ChatMessage, ChatResult


class FakeGateway:
    """Implements ChatGateway directly for future agent-loop tests."""

    def __init__(self, responses: Sequence[ChatResult | Exception]) -> None:
        self._responses = deque(responses)
        self.calls: list[tuple[ChatMessage, ...]] = []

    def generate(self, messages: Sequence[ChatMessage]) -> ChatResult:
        self.calls.append(tuple(messages))
        if not self._responses:
            raise AssertionError("Fake gateway script exhausted.")
        response = self._responses.popleft()
        if isinstance(response, Exception):
            raise response
        return response


class ScriptedClient:
    """A fake LangChain client that captures only ordinary chat messages."""

    def __init__(self, responses: Sequence[AIMessage | Exception]) -> None:
        self._responses = deque(responses)
        self.calls: list[list[dict[str, str]]] = []

    def invoke(self, input: list[dict[str, str]]) -> AIMessage:
        self.calls.append([dict(message) for message in input])
        if not self._responses:
            raise AssertionError("Fake client script exhausted.")
        response = self._responses.popleft()
        if isinstance(response, Exception):
            raise response
        return response


