"""Run the three Stage 1 DeepSeek checks against the mock order tool.

This command requires DEEPSEEK_API_KEY. It never sends credentials or the full
fixture set to the provider, and it performs at most three requests and one
tool call.
"""

import json

from langchain_core.messages import HumanMessage
from langchain_core.tools import StructuredTool

from hitl.app.config import get_settings
from hitl.features.support.tools.orders import OrderLookupInput, lookup_order
from hitl.shared.deepseek.client import DeepSeekClient, append_tool_result


def main() -> None:
    settings = get_settings()
    client = DeepSeekClient(settings)

    plain = client.invoke(
        [HumanMessage(content="Reply briefly that the support system is ready.")]
    )
    print("Plain response:", plain.content)

    order_tool = StructuredTool.from_function(
        func=lookup_order,
        name="lookup_order",
        description="Look up one order by its exact order ID.",
        args_schema=OrderLookupInput,
    )
    bound_client = client.bind_tools([order_tool])
    messages = [
        HumanMessage(
            content=(
                "Check order ORDER-123 and prepare a customer reply. "
                "Use the lookup_order tool exactly once before drafting."
            )
        )
    ]
    proposal = bound_client.invoke(messages)
    if len(proposal.tool_calls) != 1:
        raise RuntimeError("Expected exactly one structured order-lookup tool call")
    tool_call = proposal.tool_calls[0]
    if tool_call["name"] != "lookup_order":
        raise RuntimeError(f"Unexpected tool proposed: {tool_call['name']}")
    print("Tool proposal:", json.dumps(tool_call["args"], sort_keys=True))

    order = lookup_order(**tool_call["args"])
    result_messages = [*messages, proposal]
    result_messages = append_tool_result(
        result_messages,
        tool_call["id"],
        order.model_dump_json(),
    )
    final = client.invoke(result_messages)
    print("Response after mock tool result:", final.content)


if __name__ == "__main__":
    main()
