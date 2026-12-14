# Simplified implementation TODO

Status: implemented and verified on 2026-12-13. This checklist replaces the earlier enterprise stages.

Read [PLAN.md](PLAN.md), [architecture.md](architecture.md), and
[STRUCTURE.md](STRUCTURE.md) together. Stages 1–4 are complete. Optional Registry
feasibility is complete with publication explicitly deferred; no server was published.

## Stage overview

| Stage | Goal | Depends on |
| --- | --- | --- |
| 1 | uv project and configuration | Simplified plan agreed |
| 2 | FastAPI/MCP with SSE and mock tools | Stage 1 |
| 3 | LangChain/DeepSeek tool-calling client | Stage 2 |
| 4 | Focused verification and usage documentation | Stage 3 |
| Optional 5 | Evaluate official MCP Registry listing | Working local demo |

## Stage 1 — Minimal project setup

Goal: prepare only the dependencies and configuration the demo needs.

- [x] Create the direct-script project layout described in STRUCTURE.md.
- [x] Add FastAPI, Uvicorn, MCP, LangChain, langchain-deepseek,
  langchain-mcp-adapters, Pydantic, and settings dependencies with uv.
- [x] Add pytest, pytest-asyncio, Ruff, and Pyright as development dependencies.
- [x] Generate uv.lock with compatible versions; verify installation from the lockfile.
- [x] Add agent/.env.example and ignore agent/.env, the virtual environment, and caches.
- [x] Load DEEPSEEK_API_KEY, DEEPSEEK_MODEL, and MCP_SERVER_URL through settings.
- [x] Keep server configuration usable without a DeepSeek API key.

Deliverables: project configuration, generated lockfile, settings module, and
environment example.

Completion criteria: uv installs the project and configuration errors are clear.
No database, provider account, or model call is required.

## Stage 2 — FastAPI/MCP server and mock tools

Goal: expose two useful read-only tools over the agreed SSE transport.

- [x] Add fixed records for a delayed order, delivered order, and unshipped order.
- [x] Define compact schemas for order and shipment results.
- [x] Create one FastMCP server and register get_order(order_id).
- [x] Register get_shipment_status(order_id), resolving the shipment from mock data.
- [x] Validate order IDs and return clear errors for unknown records.
- [x] Host the MCP SDK's Streamable HTTP app at /mcp/ inside FastAPI.
- [x] Configure SSE responses and compose the MCP/FastAPI lifecycle correctly.
- [x] Add GET /health and make mcp/order_mcp/server.py executable as a Python module.
- [x] Verify initialization, tools/list, and both tools/call operations using an MCP client.

Deliverables: runnable local server, two tools, typed results, and mock records.

Completion criteria: the server starts without model credentials and a protocol
client discovers and calls both tools using Streamable HTTP with SSE responses.
An unshipped order and an unknown order have distinct documented results.

## Stage 3 — LangChain and DeepSeek client

Goal: make DeepSeek choose MCP tools and answer a sample question.

- [x] Configure ChatDeepSeek with an API key and a selectable model.
- [x] Connect langchain-mcp-adapters to MCP_SERVER_URL using Streamable HTTP transport.
- [x] Load tool schemas and descriptions from the server instead of importing tool functions.
- [x] Build the LangChain agent with ChatDeepSeek and the discovered tools.
- [x] Add a short instruction to answer from tool results and report missing information.
- [x] Bound model timeouts/retries and the agent's execution steps.
- [x] Add agent/main.py with a delayed-order sample question and final-answer output.
- [x] Return clear errors for a missing key, unreachable server, or failed model call.

Deliverables: a small agent module and direct Python client script.

Completion criteria: running the agent against the local server makes real MCP tool
calls and returns the mock delay reason and estimated delivery. The server and
agent run in separate local processes.

## Stage 4 — Focused checks and developer instructions

Goal: verify the tool-calling demo and make it easy to reproduce.

- [x] Check successful mock lookups, input validation, unknown orders, and unshipped orders.
- [x] Check MCP discovery, typed results, and SSE invocation through the mounted endpoint.
- [x] Check the client/model boundary and failure paths with a fake model.
- [x] Run one opt-in live DeepSeek example and confirm actual tool use.
- [x] Run Ruff and type checks on the implemented files.
- [x] Run the relevant pytest suite; keep routine checks independent of paid model calls.
- [x] Document uv workspace setup and the separate server and agent commands.
- [x] Sync README and STRUCTURE.md with the actual implementation and check task status.

Deliverables: a few meaningful tests, a working live example, and accurate usage docs.

Completion criteria: a fresh environment can reproduce the demo. Offline checks
pass, the live example returns grounded tool results, and no enterprise services
or database are required.

## Optional Stage 5 — MCP Registry feasibility

Goal: determine whether publishing this demonstration adds value without changing
the local runtime architecture.

- [x] Verify current official Registry documentation and server metadata requirements.
- [x] Decide whether to distribute an installable package or an accessible remote endpoint.
- [x] Document the required namespace ownership, metadata, and distribution prerequisites.
- [x] Keep direct MCP_SERVER_URL configuration working without Registry availability.

Deliverable: a feasibility note covering future publication.

Completion criteria: the chosen listing approach and prerequisites are clear, or
publication is explicitly deferred. Publishing, hosting, and automatic Registry
discovery are not required to finish Stages 1–4.

Reference: [official Registry](https://registry.modelcontextprotocol.io/) and
[documentation repository](https://github.com/modelcontextprotocol/registry).
Official sources were checked successfully during implementation. Requirements and
the decision to defer publication are recorded in [registry.md](registry.md).

## Demo completion checklist

- [x] FastAPI serves the MCP endpoint with SSE responses.
- [x] Both tools use only mock business records.
- [x] LangChain/DeepSeek discovers and calls tools through MCP.
- [x] The delayed-order example returns the expected mock facts.
- [x] Errors are understandable and execution is bounded.
- [x] uv setup and the two direct Python scripts are documented.

## Verification record

- 25 offline tests passed, including MCP SSE negotiation, typed tool results, tool
  errors, fake-model tool calling, and agent step limits.
- Ruff lint and formatting checks passed; Pyright reported zero errors or warnings.
- Locked uv installation passed.
- A live deepseek-chat run through main.py called get_order and get_shipment_status.
- See [verification.md](verification.md) and [live-smoke.json](live-smoke.json).
