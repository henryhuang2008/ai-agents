# Simplified architecture

Status: implemented and verified. See [PLAN.md](PLAN.md) for scope,
[todo.md](todo.md) for completed tasks, and [verification.md](verification.md) for evidence.

## Components

```mermaid
flowchart LR
    User[Sample question] --> Agent[LangChain agent]
    Agent <--> Model[DeepSeek API]
    Agent <--> Client[LangChain MCP adapter]
    Client <-->|Streamable HTTP with SSE| Server[FastAPI + MCP SDK]
    Server --> Tools[Two registered tools]
    Tools --> Data[Python mock dictionaries]
```

The `mcp/` server and `agent/` client are separate uv workspace members with their
own runtime dependencies. They run as two local Python processes and communicate
over MCP. The agent calls DeepSeek. The server reads local mock records.

## Server

FastAPI hosts one health route and the official MCP SDK's FastMCP application.

| Interface | Purpose |
| --- | --- |
| `GET /health` | Confirm the local server process is running |
| `/mcp/` | MCP initialization, tool discovery, and invocation with SSE responses |

Create one FastMCP instance and register both tools on it. Mount its Streamable
HTTP ASGI application under FastAPI and manage the SDK lifecycle during server
startup/shutdown. Keep tool logic in a single small module.

SSE is a response format within Streamable HTTP here. Select the corresponding
Streamable HTTP transport in the LangChain adapter, not its legacy SSE transport.
Use the protocol SDK for messages and negotiation rather than hand-written SSE.

## Tools and mock data

| Tool | Behavior |
| --- | --- |
| `get_order(order_id)` | Return a matching order from fixed mock records |
| `get_shipment_status(order_id)` | Resolve and return the order's shipment information |

Use compact Pydantic schemas and dictionary lookups. Keep records consistent across
both tools. An order that has not shipped returns a documented not-shipped status;
an unknown order is a tool error. There are no write tools or persistent mutations.

## Agent

The agent module creates ChatDeepSeek, loads tools using langchain-mcp-adapters,
and invokes the LangChain agent with a sample question.

- Connect using the configured server URL.
- Load available tool names, descriptions, and schemas through MCP.
- Let DeepSeek select tools and consume their results.
- Limit model retries, request duration, and agent steps.
- Produce a final answer with the order status, delay reason, and delivery estimate
  when supplied by the tools.

The direct script entry point is small. LangChain supplies its internal agent
runtime; there is no custom routing graph, REST agent API, or provider adapter layer.
The model uses a 30-second timeout, one retry, and a 512-token output limit. The
agent limits execution to 90 seconds and 12 steps. Local MCP HTTP clients bypass
external proxies without changing the model client's proxy behavior.

## Errors and verification

Input validation and missing-order errors become clear MCP tool errors. An unavailable
server becomes a connection error in the agent. Missing credentials fail before
model invocation. Model failures remain distinguishable from tool failures.

All business tools are read-only, so calls have no ticket/payment side effects.
Use only bounded model/connection retries; a custom reliability subsystem is unnecessary.

Verification covers dictionary lookups and errors, protocol discovery/invocation,
SSE response content types, and a fake-model agent loop. The opt-in live DeepSeek
example called both tools and returned the expected mock facts.

## Registry

FastMCP tool registration and MCP tool discovery are sufficient for this application.
The official MCP Registry is an optional server metadata catalog, outside the runtime
request path. Registry lookup or publication is not required on application startup.

The server binds to loopback for the local demo. Registry requirements are checked
and publication is deferred; see [registry.md](registry.md). A future listing needs
a distribution target that remote users can actually access.
