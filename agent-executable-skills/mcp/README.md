# JSON-backed SSE MCP service

This folder contains the separate business-data MCP service described in the
[architecture plan](../docs/deep-agents-starter-plan.md) and
[staged checklist](../docs/todo.md). Stage 1 added its uv configuration and lockfile,
importable `business_data_mcp` package, environment template and SSE application
construction test. Stage 2A added typed schemas, a validated lookup repository and
23 demo bundles. The SSE entry point and four MCP tools are implemented and tested.
See [Stage 1 setup](../docs/stage-1-setup.md), the [SSE guide](../docs/stage-2b-sse.md) and the
[Stage 2A data guide](../docs/stage-2a-data.md) for implemented behavior.

## Responsibilities

Load validated evidence collections from `mcp/data/demo`, resolve business IDs and
return evidence through repository methods and MCP tools over HTTP+SSE.
Support invoice listing, invoice-review evidence,
supplier applications and purchase requests. Return explicit found, not-found and
ambiguous outcomes. Keep expected test answers out of the service data.

The configured LLM and Deep Agents run in the root application. Skill selection, policy checks
and explanations stay there; this service does not need an LLM key or model package.
Its JSON data is a snapshot and is reloaded when the service restarts.

## Layout

```text
mcp/
    pyproject.toml
    uv.lock
    .env.example
    src/business_data_mcp/
        __init__.py
        server.py
        config.py
        repository.py
        schemas.py
    data/demo/
        manifest.json
        invoices.json
        supplier_applications.json
        purchase_requests.json
    tests/
        test_environment.py
        test_repository.py
        test_server.py
```

Use `business_data_mcp` as the import package; leave the installed SDK's `mcp` import
unshadowed. Manage this folder as its own uv project with `mcp`, `pydantic` and test
dependencies. MCP is constrained to `>=1.20,<2` and locked at 1.30.0; SDK 2.x removed
the planned FastMCP import. The SDK's SSE app construction passed its environment test.

## Transport and operation

Use MCP HTTP+SSE with client transport `sse`, initially bound to `127.0.0.1:8000`.
The client connects at `http://127.0.0.1:8000/sse`; the SDK supplies the negotiated
message endpoint for client-to-server traffic. The root runner configures this
address through `MCP_SSE_URL` or `--mcp-url`.

These commands are implemented. The server validates its dataset before accepting connections.

| Step | From the repository root |
| --- | --- |
| Install the service environment | `uv sync --project mcp --locked` |
| Start the service in its own terminal | `uv --directory mcp run python -m business_data_mcp.server --host 127.0.0.1 --port 8000 --data-dir data/demo` |
| Run service checks | `uv --directory mcp run pytest` |

Once the service is running, start `main.py` from another terminal using the root uv
environment. Validate readiness through MCP initialization and tool discovery.
Closing the runner must close only its client session. The service operator controls
server shutdown and restart; integration tests manage only their own test server.

## Repository methods and MCP tools

These methods are implemented in `EvidenceRepository` and exposed through SSE.

- `list_invoices`: paginated identifiers scoped by company and optional supplier.
- `get_invoice_review_evidence`: invoice, PO, receipts and history by company/invoice,
  with optional supplier context to resolve duplicate invoice numbers.
- `get_supplier_application`: onboarding evidence by company/application ID.
- `get_purchase_request`: request and budget evidence by company/request ID.

Tools take business identifiers rather than arbitrary paths. Successful responses
include identity, `evidence_ref`, dataset version, default demo review date, retrieval
time and evidence. Detailed contracts and error handling live in the architecture plan.
