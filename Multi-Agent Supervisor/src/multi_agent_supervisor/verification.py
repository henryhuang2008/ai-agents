"""Live capability checks for the configured LangChain DeepSeek model."""

from langchain.agents import create_agent
from langchain.tools import tool
from langchain_core.messages import AIMessage, ToolMessage
from pydantic import BaseModel, Field

from multi_agent_supervisor.llm import create_chat_model
from multi_agent_supervisor.settings import Settings


class SmokeResult(BaseModel):
    status: str
    value: int = Field(ge=0)


@tool
def add_numbers(first: int, second: int) -> int:
    """Add two integers and return their sum."""
    return first + second


def run_live_checks(settings: Settings | None = None) -> None:
    """Verify provider capabilities; this function makes live model requests."""
    resolved_settings = settings if settings is not None else Settings()
    model = create_chat_model(resolved_settings)

    print("[1/3] Checking a basic DeepSeek response...", flush=True)
    response = model.invoke("Reply with the single word ready.")
    if not response.content:
        raise RuntimeError("The live smoke request returned an empty response.")
    print("[1/3] Basic response passed.", flush=True)

    print("[2/3] Checking a LangChain tool round trip...", flush=True)
    agent = create_agent(model, tools=[add_numbers])
    tool_run = agent.invoke(
        {
            "messages": [
                {
                    "role": "user",
                    "content": (
                        "Call add_numbers with first=19 and second=23, then report its result."
                    ),
                }
            ]
        },
        config={"recursion_limit": 8},
    )
    messages = tool_run["messages"]
    tool_index = next(
        (
            index
            for index, message in enumerate(messages)
            if isinstance(message, ToolMessage) and message.name == "add_numbers"
        ),
        None,
    )
    if tool_index is None or str(messages[tool_index].content).strip() != "42":
        raise RuntimeError("The model did not complete the required tool round trip.")
    if not any(
        isinstance(message, AIMessage) and index > tool_index and bool(message.content)
        for index, message in enumerate(messages)
    ):
        raise RuntimeError("The model did not respond after receiving the tool result.")
    print("[2/3] Tool round trip passed: add_numbers returned 42.", flush=True)

    print("[3/3] Checking structured output...", flush=True)
    structured = model.with_structured_output(SmokeResult).invoke(
        "Return a SmokeResult with status 'ok' and value 7."
    )
    if (
        not isinstance(structured, SmokeResult)
        or structured.status != "ok"
        or structured.value != 7
    ):
        raise RuntimeError("The structured-output check returned an unexpected result.")
    print("[3/3] Structured output passed.", flush=True)

    print(
        f"Live DeepSeek checks passed for alias {resolved_settings.model_alias!r}: "
        "basic response, tool round trip, structured output."
    )
