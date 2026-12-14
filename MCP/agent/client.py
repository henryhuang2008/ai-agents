"""A LangChain/DeepSeek client that discovers business tools exclusively through MCP."""

import asyncio
from typing import Any

import httpx
from langchain.agents import create_agent
from langchain_core.messages import AIMessage
from langchain_deepseek import ChatDeepSeek
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.sessions import StreamableHttpConnection
from langgraph.errors import GraphRecursionError

from agent.settings import Settings

SYSTEM_PROMPT = """You help users investigate fictional orders in a local demonstration.
Use get_order for order facts and get_shipment_status for shipping facts, delays,
and delivery estimates. For a delayed-order investigation, call both tools.
Use only facts from tool results. Explain missing records or unavailable facts;
never invent dates, tracking references, or reasons. All records are mock data.
If a tool returns an error, explain it rather than repeatedly calling it.
"""


class AgentError(RuntimeError):
    """A safe, user-facing failure while running the demonstration."""


def create_model(settings: Settings) -> ChatDeepSeek:
    return ChatDeepSeek(
        model=settings.deepseek_model,
        api_key=settings.require_api_key(),
        temperature=0,
        timeout=30,
        max_retries=1,
        max_tokens=512,
    )


def _local_http_client(
    headers: dict[str, str] | None = None,
    timeout: httpx.Timeout | None = None,
    auth: httpx.Auth | None = None,
) -> httpx.AsyncClient:
    # A local MCP server must not be routed through an external HTTP proxy.
    return httpx.AsyncClient(headers=headers, timeout=timeout, auth=auth, trust_env=False)


def _final_text(result: dict[str, Any]) -> str:
    messages = result.get("messages", [])
    if not messages or not isinstance(messages[-1], AIMessage):
        raise AgentError("The model did not return a final answer.")
    message = messages[-1]
    if message.tool_calls:
        raise AgentError("The model stopped before completing its tool calls.")
    content = message.content
    if isinstance(content, str):
        text = content
    else:
        text = "\n".join(
            block["text"]
            for block in content
            if isinstance(block, dict) and isinstance(block.get("text"), str)
        )
    if not text.strip():
        raise AgentError("The model returned an empty answer.")
    return text


async def answer_question(question: str, settings: Settings | None = None) -> str:
    if not question.strip():
        raise AgentError("Provide a non-empty question.")
    settings = settings or Settings()
    try:
        model = create_model(settings)
    except ValueError as exc:
        raise AgentError(str(exc)) from None

    connection = StreamableHttpConnection(
        transport="streamable_http",
        url=str(settings.mcp_server_url),
        timeout=10,
        sse_read_timeout=30,
    )
    if settings.mcp_server_url.host in {"127.0.0.1", "localhost", "[::1]"}:
        connection["httpx_client_factory"] = _local_http_client
    client = MultiServerMCPClient({"orders": connection})
    try:
        async with asyncio.timeout(15):
            tools = await client.get_tools()
    except Exception:
        raise AgentError(
            "Cannot load MCP tools. Start 'uv run python -m order_mcp.server' "
            "and check MCP_SERVER_URL."
        ) from None
    if not tools:
        raise AgentError("The MCP server did not expose any tools.")

    agent = create_agent(model=model, tools=tools, system_prompt=SYSTEM_PROMPT)
    try:
        async with asyncio.timeout(90):
            result = await agent.ainvoke(
                {"messages": [{"role": "user", "content": question}]},
                config={"recursion_limit": 12},
            )
    except GraphRecursionError:
        raise AgentError("The agent reached its step limit before completing the answer.") from None
    except TimeoutError:
        raise AgentError("The investigation exceeded its 90-second deadline.") from None
    except Exception:
        raise AgentError(
            "The investigation failed during a model or tool call. Check the API key, model, "
            "network connection, and MCP server."
        ) from None
    return _final_text(result)
