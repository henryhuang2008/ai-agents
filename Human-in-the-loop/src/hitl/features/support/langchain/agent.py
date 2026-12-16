from typing import Any, Protocol

from langchain_core.messages import HumanMessage
from langchain_core.tools import StructuredTool

from hitl.features.support.tools.orders import OrderLookupInput, lookup_order
from hitl.shared.deepseek.client import DeepSeekClient


class SupportAgent(Protocol):
    def propose_lookup(self, request: str) -> dict[str, Any]:
        """Return one exact order-lookup proposal."""

    def draft_reply(self, request: str, order: dict[str, Any]) -> str:
        """Draft a customer-facing reply from the approved lookup result."""


class DeepSeekSupportAgent:
    """Provider-backed proposal and response generation for the support workflow."""

    def __init__(self, client: DeepSeekClient) -> None:
        self.client = client

    def propose_lookup(self, request: str) -> dict[str, Any]:
        order_tool = StructuredTool.from_function(
            func=lookup_order,
            name="lookup_order",
            description="Look up one order by its exact order ID.",
            args_schema=OrderLookupInput,
        )
        response = self.client.bind_tools([order_tool]).invoke([HumanMessage(content=request)])
        if len(response.tool_calls) != 1 or response.tool_calls[0]["name"] != "lookup_order":
            raise RuntimeError("DeepSeek did not propose exactly one lookup_order call")
        return {
            "tool": "lookup_order",
            "arguments": response.tool_calls[0]["args"],
            "tool_call_id": response.tool_calls[0]["id"],
        }

    def draft_reply(self, request: str, order: dict[str, Any]) -> str:
        response = self.client.invoke(
            [
                HumanMessage(
                    content=(
                        f"Customer request: {request}\n"
                        f"Approved order lookup result: {order}\n"
                        "Draft a concise, helpful customer reply."
                    )
                )
            ]
        )
        if not isinstance(response.content, str) or not response.content.strip():
            raise RuntimeError("DeepSeek returned an empty support reply")
        return response.content.strip()
