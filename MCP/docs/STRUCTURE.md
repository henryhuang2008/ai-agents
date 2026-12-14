# Project structure

Implemented and verified on 2026-12-13. This is the actual maintained source layout.

```text
MCP/
|-- README.md
|-- pyproject.toml              # uv workspace and shared development settings
|-- uv.lock                     # Shared dependency lockfile
|-- .gitignore
|-- mcp/
|   |-- pyproject.toml          # MCP server runtime dependencies
|   `-- order_mcp/
|       |-- __init__.py
|       |-- server.py           # Uvicorn launch, FastAPI app, health, and MCP lifecycle
|       |-- tools.py            # Read-only tool registration
|       |-- mock_data.py        # Fictional order and shipment records
|       `-- schemas.py          # Tool result schemas and order ID validation
|-- agent/
|   |-- __init__.py
|   |-- .env.example            # Template for agent/.env
|   |-- pyproject.toml          # Agent runtime dependencies
|   |-- client.py               # ChatDeepSeek, MCP discovery, and bounded execution
|   |-- settings.py             # DeepSeek credentials and MCP server URL
|   `-- main.py                 # Sample question and output
|-- tests/
|   |-- test_tools.py           # Facts, references, missing records, validation
|   |-- test_mcp.py             # Protocol discovery/invocation and SSE result/error checks
|   `-- test_agent.py           # Fake-model tool calls, failure paths, execution bounds
`-- docs/
    |-- PLAN.md                 # Scope, runtime behavior, completed milestones
    |-- todo.md                 # Verified implementation checklist
    |-- architecture.md         # Server/client and transport design
    |-- STRUCTURE.md            # This actual layout
    |-- registry.md             # Official Registry requirements; publication deferred
    |-- verification.md         # Checks and live-run evidence
    |-- live-smoke.json         # Sanitized live tool-call report; no credentials
    |-- implementation-plan.md  # Compatibility link to PLAN.md
    `-- project-structure.md    # Compatibility link to STRUCTURE.md
```

The local .venv, .uv-cache, pytest/Ruff caches, and Python bytecode are generated
and ignored. A user-created `agent/.env` file is also ignored. There is no database,
connector hierarchy, deployment stack, or write-operation persistence.

## Module boundaries

- `mcp/order_mcp/server.py` owns the FastAPI application and starts Uvicorn on port 8000.
- The `order_mcp` package owns tool registration, mock data, and schemas. The official SDK keeps the `mcp` import name.
- `agent/settings.py` loads `agent/.env` and requires a DeepSeek key when the agent runs.
- `agent/client.py` discovers and calls tools over MCP. The package can run against any compatible server URL.
- `agent/main.py` runs the sample question.

The two workspace members declare their runtime dependencies independently. The
root project brings both into one development environment for the test suite.

## Direct execution

1. `uv sync --locked`
2. `uv run --package mock-order-mcp-server python -m order_mcp.server` in one terminal.
3. `uv run --package mock-order-mcp-agent python -m agent.main` in another terminal with DEEPSEEK_API_KEY configured.

See [README](../README.md) for configuration and [verification.md](verification.md)
for checks.
