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


def main() -> None:
    settings = Settings()
    model = create_chat_model(settings)

    response = model.invoke("Reply with the single word ready.")
    if not response.content:
        raise RuntimeError("The live smoke request returned an empty response.")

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
        }
    )
    messages = tool_run["messages"]
    tool_index = next(
        (
            index
            for index, message in enumerate(messages)
            if isinstance(message, ToolMessage)
        ),
        None,
    )
    if tool_index is None or str(messages[tool_index].content).strip() != "42":
        raise RuntimeError("The model did not complete the required tool round trip.")
    if not any(
        isinstance(message, AIMessage)
        and index > tool_index
        and bool(message.content)
        for index, message in enumerate(messages)
    ):
        raise RuntimeError("The model did not respond after receiving the tool result.")

    structured = model.with_structured_output(SmokeResult).invoke(
        "Return a SmokeResult with status 'ok' and value 7."
    )
    if not isinstance(structured, SmokeResult) or structured.value != 7:
        raise RuntimeError("The structured-output check returned an unexpected result.")

    print(
        f"Live DeepSeek checks passed for alias {settings.model_alias!r}: "
        "basic response, tool round trip, structured output."
    )


if __name__ == "__main__":
    main()
