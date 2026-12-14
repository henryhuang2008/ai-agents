"""Scripted model responses, with call/message capture and no network."""

from collections import deque

from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.tools import BaseTool

from routing_classification.core.schemas import Classification


def ready(*intents: str) -> dict:
    queries = {
        "order_status": "Where is order ORD-1001?",
        "product_info": "What are the details of PROD-001?",
        "support_policy": "What is your returns policy?",
    }
    return {
        "is_safe": True,
        "policy_violation": None,
        "outcome": "ready",
        "tasks": [{"intent": intent, "query": queries[intent]} for intent in intents],
        "message": None,
    }


def call(name: str, arguments: dict, call_id: str = "call_1") -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": name, "args": arguments, "id": call_id}])


class ScriptedModel:
    def __init__(self, classification: dict, *responses: AIMessage | Exception) -> None:
        self.classification = classification
        self.responses = deque(responses)
        self.classify_calls: list[str] = []
        self.agent_calls: list[tuple[list[BaseMessage], str]] = []

    def classify(self, request: str) -> Classification:
        self.classify_calls.append(request)
        return Classification.model_validate(self.classification)

    def respond(self, messages: list[BaseMessage], tool: BaseTool) -> AIMessage:
        self.agent_calls.append((list(messages), tool.name))
        if not self.responses:
            raise AssertionError("Unexpected agent model call.")
        result = self.responses.popleft()
        if isinstance(result, Exception):
            raise result
        return result
