# Mock Order Support MCP

A working **FastAPI + MCP server with SSE responses**, called by a **LangChain
agent using DeepSeek**. Business records are fictional Python dictionaries.

- `mcp/` owns the MCP server, tool schemas, and mock records.
- `agent/` owns the LangChain client, DeepSeek settings, and sample question.

Each has its own dependencies and entry point. Both share the uv workspace lockfile
and communicate over the MCP endpoint.

```text
Question -> LangChain / DeepSeek -> MCP client -> FastAPI / MCP -> mock data
```

## Run locally

Install Python 3.12+ and [uv](https://docs.astral.sh/uv/), then:

```powershell
uv sync --locked
Copy-Item agent/.env.example agent/.env
```

Copy the example only when `agent/.env` is missing. Set `DEEPSEEK_API_KEY` there
or in your process environment. Configuration for the agent lives in `agent/`.

In the first terminal:

```powershell
uv run --package mock-order-mcp-server python -m order_mcp.server
```

In the second terminal:

```powershell
uv run --package mock-order-mcp-agent python -m agent.main
```

The sample asks why order 10482 is delayed. DeepSeek discovers and calls the MCP
tools, then explains the mock weather delay and estimated arrival of **2026-12-16**.
Change `SAMPLE_QUESTION` to try another question. [Agent entry point](agent/main.py)

The shorter commands `uv run python -m order_mcp.server` and `uv run python -m agent.main`
also work from the workspace root. Add `--isolated --no-dev` before `--package`
to run either component in its own environment with only runtime dependencies.

## Interfaces and tools

- Health: [http://127.0.0.1:8000/health](http://127.0.0.1:8000/health)
- MCP: `http://127.0.0.1:8000/mcp/` using **Streamable HTTP with SSE responses**.
- `get_order(order_id)`: customer, item summary, order status, and shipment reference.
- `get_shipment_status(order_id)`: tracking, shipment status, delay reason, and estimate.

Use an MCP client for /mcp/; it is not a plain browser page. MCP SSE responses and
model token streaming are separate features. This demo prints the completed answer.

| Mock order | Scenario |
| --- | --- |
| 10482 | Shipped, delayed by severe weather, estimate 2026-12-16 |
| 10483 | Delivered; no future estimate |
| 10484 | Processing; not yet shipped |

Unknown orders and malformed IDs produce tool errors. All dates are fixed demo
facts rather than current tracking information. Tools are read-only.

## Configuration

| Setting | Default | Required |
| --- | --- | --- |
| DEEPSEEK_API_KEY | None | Agent only |
| DEEPSEEK_MODEL | deepseek-chat | No |
| MCP_SERVER_URL | http://127.0.0.1:8000/mcp/ | No |

The agent connects directly to loopback addresses without an external proxy.
Remote MCP URLs and the DeepSeek connection retain their normal proxy behavior.

## Checks

```powershell
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
uv run pyright
```

**25 offline tests pass**, alongside Ruff and Pyright. A live DeepSeek run called
both MCP tools successfully; see [verification](docs/verification.md) and the
[sanitized live report](docs/live-smoke.json).

## Documentation

- [Plan](docs/PLAN.md)
- [Completed TODO](docs/todo.md)
- [Architecture](docs/architecture.md)
- [Actual project structure](docs/STRUCTURE.md)
- [MCP Registry feasibility](docs/registry.md)

The local agent connects using `MCP_SERVER_URL` in `agent/.env`. See the
[Registry notes](docs/registry.md) for future publishing requirements.
