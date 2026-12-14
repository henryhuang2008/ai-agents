# Stage 2B: SSE service and run-scoped client

The service exposes four read-only MCP tools through the official SDK's HTTP+SSE
transport. `mcp/src/business_data_mcp/server.py` registers the repository methods;
`config.py` resolves CLI options over `MCP_HOST`, `MCP_PORT` and `MCP_DATA_DIR`.
Relative data paths use the service project root, regardless of working directory.
The entire dataset is validated before the server opens a listening socket.

| MCP tool | Inputs |
| --- | --- |
| `list_invoices` | company, optional supplier, offset and limit |
| `get_invoice_review_evidence` | company, invoice ID, optional supplier |
| `get_supplier_application` | company and application ID |
| `get_purchase_request` | company and request ID |

Tool schemas reject extra arguments and invalid types before dispatch; models cannot
pass paths or replace source data. Tools return structured JSON evidence or explicit
lookup outcomes. Technical failures are MCP errors, not missing-record responses.

`connect_business_data` in `mcp_client.py` opens an initialized adapter session and
discovers exactly those four tools. It supplies LangChain tools backed by that
same session; it does not open a new session on every tool call. It requires no
model or credentials. Localhost connections bypass external HTTP proxies only for
that client instance; remote addresses retain normal proxy behavior.

`evidence.py` checks the company, record and supplier on each lookup. On tool calls
from the agent, it also checks that lookup IDs appear in the business request. It validates
pagination and evidence hashes. Each successful lookup registers a detached snapshot
for the current run and company. Closing or invalidating the run clears these
snapshots. The runner uses the separate lookup history for the audit.

Default limits are a 5-second HTTP connection timeout, a 10-second request/initialization
timeout and a 30-second SSE read timeout. They must be finite and positive. A transport
failure, timeout or invalid response invalidates the run. Invalid arguments remain
execution errors, and no local-file or sample-record fallback exists.

The server has independent process ownership. Closing a client leaves it running.
Tests and the explicitly requested evaluator test-server option own only their own
processes and clean them up. `main.py` never starts/stops a server implicitly.

Real SSE tests cover discovery, all four tools, pagination, ambiguity, missing records,
invalid arguments, corrupt startup data, wrong/unavailable URLs, killed servers,
timeouts, multiple concurrent clients, detached snapshots and response tampering.
Service unit tests also verify launch-option precedence and service-relative paths.

For setup and runnable commands, see the [project README](../README.md).
