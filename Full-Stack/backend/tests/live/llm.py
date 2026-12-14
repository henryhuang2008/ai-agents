"""Opt-in, bounded live provider protocol checks; never prints credentials or raw responses."""

import asyncio
import json

from langchain_core.messages import HumanMessage

from app.core.config import get_settings
from app.llm.errors import GatewayError
from app.llm.gateway import LLMGateway
from app.llm.langchain_adapter import GatewayChatModel
from app.llm.registry import resolve_model
from app.llm.schemas import ModelRequest


async def checks() -> None:
    settings = get_settings()
    gateway = LLMGateway(resolve_model(settings), timeout=45, max_retries=0)
    model = GatewayChatModel(gateway=gateway)
    response = await model.ainvoke(
        [HumanMessage(content='Return only JSON: {"ok": true}.')], json_output=True, max_tokens=64
    )
    assert json.loads(str(response.content)) == {"ok": True}
    print("PASS: live DeepSeek JSON response through the LangChain gateway adapter", flush=True)
    schema = {
        "type": "function",
        "function": {
            "name": "report_probe",
            "description": "Report that the protocol check is ready.",
            "parameters": {
                "type": "object",
                "properties": {"marker": {"type": "string", "enum": ["ready"]}},
                "required": ["marker"],
                "additionalProperties": False,
            },
        },
    }
    request = ModelRequest(
        messages=[
            {
                "role": "user",
                "content": "Call report_probe with marker ready. Do not respond with text.",
            }
        ],
        tools=[schema],
        max_tokens=128,
    )
    final = None
    async for event in gateway.stream(request):
        if event.kind == "complete":
            final = event.response
    assert final and len(final.tool_calls) == 1
    assert final.tool_calls[0].name == "report_probe"
    assert final.tool_calls[0].arguments == {"marker": "ready"}
    print("PASS: live streamed tool-call assembly; no tool was executed", flush=True)
    print(
        json.dumps(
            {
                "status": "passed",
                "provider": "deepseek",
                "model_requests": 2,
                "stream_usage": final.usage.model_dump(),
            }
        ),
        flush=True,
    )


def main() -> None:
    try:
        asyncio.run(checks())
    except GatewayError as error:
        print(json.dumps({"status": "failed", "code": error.code, "message": str(error)}))
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
