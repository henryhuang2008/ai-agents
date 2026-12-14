# Verification

Verified on 2026-12-13 using Python 3.13.7. The project declares Python 3.12+
compatibility; the actual test run used 3.13.7.

## Automated checks

| Check | Result |
| --- | --- |
| Locked uv environment installation | Passed |
| pytest | 25 passed |
| Ruff lint | Passed |
| Ruff formatting | Passed |
| Pyright | 0 errors, 0 warnings |

Commands:

```powershell
uv sync --locked
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
uv run pyright
```

Offline tests use TestClient and a fake tool-calling model; they do not call
DeepSeek or external business services.

Covered behaviors include matching mock facts, shipment references, unknown IDs,
malformed IDs, delivered/unshipped orders, MCP initialization and discovery,
SSE content types, structured tool results, MCP tool errors, fake-model tool
execution, missing credentials, empty tool catalogs, connection/model failures,
and the agent's step limit.

## Workspace separation

The server loaded in a server-only environment without LangChain. The agent
loaded in an agent-only environment without FastAPI. A real loopback smoke test
used the isolated agent with a fake model and confirmed that both MCP tool calls
returned the expected records over SSE.

## Live example

The original root `main.py` entry point ran against the loopback FastAPI/MCP server
using the environment credential and deepseek-chat. The current entry point is
`uv run python -m agent.main`.

A temporary local trace collector confirmed these tool calls through the MCP adapter:

1. get_order
2. get_shipment_status

The final answer reported order 10482's weather delay at the regional sorting
center and estimated delivery on 2026-12-16, matching the mock records.

The [sanitized report](live-smoke.json) stores the verification time, model, question,
transport, and tool names. Credentials and full model traces were not saved.

During verification the execution sandbox could not expose a reachable localhost
server; running the server/client with network access resolved that environment
constraint. Loopback MCP traffic also bypasses external proxies in the client.
No public endpoint was created. The temporary verification server was stopped.

## Registry

The official Registry repository and publishing quickstart were checked.
See [registry.md](registry.md) for publication requirements.
