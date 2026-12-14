"""Open a LangChain MCP session and call its business data tools over SSE."""

import asyncio
import json
import math
from contextlib import asynccontextmanager
from datetime import timedelta
from uuid import uuid4

import httpx
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.tools import load_mcp_tools
from pydantic import AnyHttpUrl, TypeAdapter

from business_skill_runner.evidence import TOOL_NAMES, EvidenceError, EvidenceRegistry


class MCPClientError(RuntimeError):
    """A protocol, argument, tool or evidence-integrity failure; never a policy decision."""


class MCPConnectionError(MCPClientError):
    """The configured SSE service is unavailable or its session could not be initialized/closed."""


class BusinessDataConnection:
    def __init__(self, company_id: str, request_timeout: float):
        self._evidence = EvidenceRegistry(company_id)
        self.run_id = str(uuid4())
        self.request_timeout = request_timeout
        self._active = True
        self.tools = ()
        self.request_text: str | None = None

    @property
    def company_id(self) -> str:
        return self._evidence.company_id

    @property
    def events(self) -> list[dict]:
        return self._evidence.events

    def _require_active(self):
        if not self._active:
            raise MCPClientError("MCP run/session is closed or failed.")

    def _close(self):
        self._active = False
        self._evidence.clear_snapshots()

    def resolve_evidence(self, evidence_ref: str) -> dict:
        self._require_active()
        try:
            return self._evidence.resolve(evidence_ref)
        except EvidenceError as error:
            raise MCPClientError(str(error)) from None

    async def _intercept(self, request, handler):
        self._require_active()
        try:
            self._evidence.validate_request(request.name, request.args, self.request_text)
        except EvidenceError as error:
            raise MCPClientError(str(error)) from None
        try:
            async with asyncio.timeout(self.request_timeout):
                result = await handler(request)
        except Exception:
            self._close()
            raise MCPClientError("MCP tool request failed or timed out; the run is no longer usable.") from None
        self._require_active()
        if result.isError:
            raise MCPClientError("MCP business tool reported an execution/argument error.")
        try:
            self._evidence.record_response(request.name, request.args, result.structuredContent)
        except Exception:
            self._close()
            raise MCPClientError("Invalid or inconsistent MCP evidence response; the run is no longer usable.") from None
        return result

    async def call(self, name: str, arguments: dict) -> dict:
        self._require_active()
        tool = next((item for item in self.tools if item.name == name), None)
        if tool is None:
            raise MCPClientError("Unknown business evidence tool.")
        message = await tool.ainvoke({"type": "tool_call", "id": str(uuid4()), "name": name, "args": arguments})
        return json.loads(json.dumps(message.artifact["structured_content"]))


@asynccontextmanager
async def connect_business_data(
    url: str, company_id: str, *, request_timeout: float = 10,
    connect_timeout: float = 5, sse_read_timeout: float = 30,
):
    try:
        endpoint = TypeAdapter(AnyHttpUrl).validate_python(url)
    except ValueError:
        raise MCPConnectionError("Configure a valid HTTP(S) SSE URL.") from None
    if any(type(value) not in (int, float) or not math.isfinite(value) or value <= 0
           for value in (request_timeout, connect_timeout, sse_read_timeout)):
        raise ValueError("MCP timeouts must be positive and finite.")
    connection = BusinessDataConnection(company_id, request_timeout)
    config = {
        "transport": "sse", "url": str(endpoint), "timeout": connect_timeout,
        "sse_read_timeout": sse_read_timeout,
        "session_kwargs": {"read_timeout_seconds": timedelta(seconds=request_timeout)},
    }
    if endpoint.host.strip("[]") in {"127.0.0.1", "localhost", "::1"}:
        # Localhost transport must not depend on a machine's external HTTP proxy.
        config["httpx_client_factory"] = lambda **kwargs: httpx.AsyncClient(trust_env=False, **kwargs)
    client = MultiServerMCPClient({"business_data": config}, handle_tool_errors=False)
    body_error = None
    try:
        async with client.session("business_data") as session:
            tools = await load_mcp_tools(
                session, server_name="business_data", tool_interceptors=[connection._intercept],
                handle_tool_errors=False,
            )
            if {item.name for item in tools} != TOOL_NAMES:
                raise MCPClientError("MCP service did not expose exactly the four expected business tools.")
            connection.tools = tuple(tools)
            try:
                yield connection
            except BaseException as error:
                body_error = error
                raise
    except Exception:
        if body_error is not None:
            raise body_error from None
        safe_endpoint = f"{endpoint.scheme}://{endpoint.host}:{endpoint.port or (443 if endpoint.scheme == 'https' else 80)}{endpoint.path or '/'}"
        raise MCPConnectionError(f"SSE MCP session failed at {safe_endpoint}; check the URL and start the separate mcp/ service.") from None
    finally:
        connection._close()
