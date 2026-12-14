# Simplified project plan

Updated: 2026-12-13. Status: implemented and verified for the local demonstration.
This plan supersedes the earlier enterprise integration scope.

## Goal

Demonstrate that a LangChain agent using DeepSeek can discover and call mock tools
on an MCP server hosted by FastAPI, then answer a user's order-support question.

Example: "Why is order 10482 delayed, and when should it arrive?"

## Scope

The complete local demo has two processes:

1. A FastAPI server hosts the official MCP Python SDK and two read-only tools.
2. A direct Python script runs the LangChain/DeepSeek agent and connects to that server.

The MCP server lives in `mcp/` and the client lives in `agent/`. Each uv workspace
member owns its runtime dependencies and both share the project lockfile.

Business data lives in fixed Python dictionaries. There is no database, enterprise
connector, ticket creation, persistence layer, or multi-agent workflow in this plan.
Read-only tools make durable write idempotency unnecessary for this demo.

## Dependencies

| Dependency | Purpose |
| --- | --- |
| Python 3.12+ and uv | Runtime, virtual environment, dependencies, lockfile |
| FastAPI and Uvicorn | HTTP application and local server process |
| Official MCP Python SDK | FastMCP tool registration and Streamable HTTP/SSE |
| LangChain | Agent loop and tool calling |
| langchain-deepseek | ChatDeepSeek model integration |
| langchain-mcp-adapters | Discover MCP tools and expose them to LangChain |
| Pydantic and pydantic-settings | Small schemas and environment configuration |
| HTTPX | MCP HTTP client configuration, including direct loopback connections |
| pytest, pytest-asyncio, Ruff, and Pyright | Focused async checks, formatting, and type checking |

ChatDeepSeek provides the LangChain integration with DeepSeek's OpenAI-compatible
API. Do not build a separate model abstraction or a second standalone API client.
The generated uv.lock records compatible versions; dependency changes are managed with uv.

## Transport

Use **MCP Streamable HTTP with SSE responses** at `http://127.0.0.1:8000/mcp/`.
Configure the MCP SDK to return SSE streams and use the adapter's Streamable HTTP
transport setting; an SSE response does not mean the adapter uses legacy SSE mode.

This retains the transport selected in the earlier discussion. Separate legacy
`/sse` and message endpoints are not part of this plan. Validate the exact SDK and
adapter settings against their pinned versions.

MCP SSE streaming and streaming DeepSeek answer tokens are independent features.
Token-by-token model output is not a requirement.

## Mock tools

| Tool | Input | Output |
| --- | --- | --- |
| `get_order` | `order_id` | Order ID, customer name, item summary, order status, shipment reference |
| `get_shipment_status` | `order_id` | Tracking reference, shipment status, delay reason, estimated delivery |

Both tools accept an order ID to keep the example easy to use. The shipment tool
resolves the shipment from the same mock order records.

Use typed inputs/outputs, concise tool descriptions, and consistent order ID
validation. Unknown orders return a clear tool error. Sample records cover a
delayed order, a delivered order, and an order with no shipment yet.

## Agent workflow

1. Read configuration and fail clearly if the DeepSeek API key is missing.
2. Connect to the configured MCP URL and discover tools.
3. Create the LangChain agent using ChatDeepSeek and those tools.
4. Submit the sample question from the direct Python entry script.
5. Let the model choose and call the relevant tools.
6. Print the final answer, based only on the returned mock records.

The model has a 30-second request timeout, one retry, and a 512-token output limit.
The agent has a 90-second execution deadline and a 12-step recursion limit. MCP
discovery has a 15-second deadline, with 10-second HTTP and 30-second SSE read
timeouts. Loopback MCP connections bypass external proxies; remote connections
retain normal proxy behavior. The agent imports no server tool functions.

## Configuration and local use

| Setting | Purpose |
| --- | --- |
| `DEEPSEEK_API_KEY` | Required by the agent. Load it from `agent/.env` or the process environment. |
| `DEEPSEEK_MODEL` | Configurable model, initially deepseek-chat; verify current tool support |
| `MCP_SERVER_URL` | Default http://127.0.0.1:8000/mcp/ |

Keep secrets out of source control. The server runs locally without a DeepSeek key.

Local commands:

- `uv sync --locked` to install both workspace members.
- `uv run --package mock-order-mcp-server python -m order_mcp.server` in the first terminal.
- `uv run --package mock-order-mcp-agent python -m agent.main` in the second terminal.
- `uv run pytest` and `uv run ruff check .` for verification.

Use direct Python scripts, without a separate CLI framework or installed command.

## Milestones

| Stage | Deliverable | Completion condition |
| --- | --- | --- |
| 1 | uv project and small configuration module | Complete: locked install and settings verified |
| 2 | FastAPI/MCP server, mock records, two tools | Complete: discovery, invocation, and SSE verified |
| 3 | LangChain/DeepSeek agent script | Complete: live DeepSeek called both MCP tools |
| 4 | Focused verification and usage docs | Complete: 25 tests, lint, formatting, types, and live run pass |
| Optional 5 | MCP Registry feasibility | Complete: requirements documented and publication deferred |

Detailed tasks are in [todo.md](todo.md).

## MCP Registry approach

Interpret "MCP Registry" as the official server catalog. It stores server metadata
for discovery; it does not implement, host, or execute our tools.

For this demo, FastMCP registers the tool functions, MCP `tools/list` discovers
them, and the agent connects directly using `MCP_SERVER_URL`. Those are separate
from publishing the server to a public registry.

Official Registry requirements have been checked. A remote listing requires a
publicly accessible endpoint and verified publisher namespace; a package listing
requires suitable published distribution. This local demonstration uses neither.
Publication is deferred. The local agent connects using `MCP_SERVER_URL`. See
[registry.md](registry.md) for publishing requirements.

Reference: [official MCP Registry](https://registry.modelcontextprotocol.io/) and
[Registry documentation repository](https://github.com/modelcontextprotocol/registry).
The official publishing quickstart was successfully checked during implementation.
Verification evidence is recorded in [verification.md](verification.md).

## Definition of done

A developer can install with uv, start the server, run the agent, and see DeepSeek
call the two mock MCP tools to explain a delayed order. Unknown orders and
unavailable servers produce clear failures. Required checks do not incur model costs.
