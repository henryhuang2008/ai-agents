"""Opt-in live compatibility check using synthetic data, never business records."""

import argparse
import json
import secrets

from langchain_core.messages import HumanMessage, ToolMessage
from langchain_core.tools import tool

from business_skill_runner.agent.model import create_chat_model
from business_skill_runner.config import ConfigurationError, load_settings


def verify(model_name: str | None = None, provider: str | None = None) -> dict:
    settings = load_settings()
    if model_name is not None:
        settings = settings.model_copy(update={"llm_model": model_name})
    if provider is not None:
        settings = settings.model_copy(update={"llm_provider": provider})
    model = create_chat_model(settings)
    quantity = secrets.randbelow(9000) + 1000

    @tool
    def lookup_demo_quantity(record_id: str) -> int:
        """Retrieve the synthetic quantity for record STAGE1-DEMO."""
        if record_id != "STAGE1-DEMO":
            raise ValueError("Unknown synthetic record.")
        return quantity

    @tool
    def double_demo_quantity(quantity: int) -> int:
        """Double the quantity previously returned by lookup_demo_quantity."""
        return quantity * 2

    tools = [lookup_demo_quantity, double_demo_quantity]
    bound = model.bind_tools(tools)
    messages = [HumanMessage(content=(
        "For synthetic record STAGE1-DEMO, first call lookup_demo_quantity. "
        "After reading its result, call double_demo_quantity with that exact quantity. "
        "Then reply with the resulting integer only. Do not guess the quantity or call tools in parallel."
    ))]
    for index, expected_tool in enumerate(tools):
        response = bound.invoke(messages)
        if len(response.tool_calls) != 1 or response.tool_calls[0]["name"] != expected_tool.name:
            raise RuntimeError("Model did not follow the required sequential tool calls.")
        call = response.tool_calls[0]
        if index == 1 and call["args"].get("quantity") != quantity:
            raise RuntimeError("Model did not use the first tool's returned evidence.")
        result = expected_tool.invoke(call["args"])
        messages.extend([response, ToolMessage(content=json.dumps(result), tool_call_id=call["id"])])
    final = bound.invoke(messages)
    if final.tool_calls or final.text.strip() != str(quantity * 2):
        raise RuntimeError("Final answer did not match the tools' computed result.")
    return {
        "status": "passed",
        "provider": settings.llm_provider,
        "model": settings.llm_model,
        "api_calls": 3,
        "tool_sequence": [item.name for item in tools],
        "evidence_continuation": True,
        "business_data_sent": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", help="Override LLM_PROVIDER for this verification run.")
    parser.add_argument("--model", help="Override LLM_MODEL for this verification run.")
    arguments = parser.parse_args()
    try:
        print(json.dumps(verify(arguments.model, arguments.provider), indent=2))
    except ConfigurationError as error:
        print(str(error))
        return 1
    except Exception as error:
        # Avoid printing SDK request headers, credentials, or full provider responses.
        print(f"LLM verification failed ({type(error).__name__}); no credentials or response bodies were logged.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
