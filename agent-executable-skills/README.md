# Business skills with Deep Agents and SSE MCP

A local, provider-neutral Python starter that translates three sample business
processes into reusable skills, evidence lookups and deterministic review tools:

- Supplier invoice matching against purchase orders, receipts and prior invoices.
- Supplier-onboarding evidence and exception review.
- Purchase-request budget and approval-role review.

The MCP service reads synthetic JSON snapshots. Rules produce recommendations and
human handoffs; no invoice posting, supplier creation, purchase approval or payment
is implemented. The project scope ends at Stage 5; production integration is excluded.

## Setup

Requires Python 3.12 and uv. From the project directory:

```powershell
uv sync --locked
uv sync --project mcp --locked
```

The root runner and `mcp/` service have independent packages, environments and lockfiles.
MCP SDK 1.30.0 is locked for its FastMCP/SSE interface.

## Start the service

In the first terminal:

```powershell
uv --directory mcp run --locked python -m business_data_mcp.server --host 127.0.0.1 --port 8000 --data-dir data/demo
```

It loads the dataset before accepting connections and serves SSE at
`http://127.0.0.1:8000/sse`, with the SDK-managed message endpoint. It needs no LLM
configuration. Relative data paths resolve from the `mcp/` project directory.

## Run the agent

Install the selected provider's LangChain integration and set process environment
variables using the root `.env.example` as a reference:

| Setting | Purpose |
| --- | --- |
| `LLM_PROVIDER` | Explicit LangChain provider identifier |
| `LLM_MODEL` | Explicit model identifier |
| `LLM_API_KEY` | Optional credentials; local providers may not need a key |
| `LLM_BASE_URL` | Optional endpoint override |
| `LLM_OPTIONS` | Optional JSON object of provider-supported timeout, retry, temperature or token options |

No provider/model is selected by default. `.env` files are not loaded automatically.
Keep real credentials outside Git. See [setup details](docs/stage-1-setup.md).

The optional `deepseek` extra retains the integration used for verification. When
selecting it explicitly, use `uv sync --locked --extra deepseek` and include
`--extra deepseek` on subsequent uv run commands. Other models need their installed
integration and tool-calling verification; no provider switch requires editing skills.

With the MCP service running, execute the default request in a second terminal:

```powershell
uv run --locked python main.py
```

Edit `REQUEST` at the top of [main.py](main.py) to try another review. The examples
use `COMPANY_ID = "DEMO-CO"`.

| Example request | Expected finding |
| --- | --- |
| Review invoice INV-1042 for supplier SUP-018 under the sample policy. | Receipt shortfall |
| Review invoice INV-2005 for supplier SUP-018 under the sample policy. | Configured checks pass |
| Review supplier application APP-2002 and identify the next owner. | Missing document |
| Review purchase request PR-3002. Check budget and approval routing. | Over budget |

Unknown IDs produce a lookup issue. Include the supplier when reviewing
`INV-1042` because that ID appears under two suppliers in `DEMO-CO`.

The default review date is **2026-12-09**, from the demo manifest. Set `REVIEW_ON`
to use another date. Set `MCP_URL` to override `MCP_SSE_URL` or the local default
shown above.

The agent discovers skill metadata, reads the selected instructions/policy, retrieves
evidence through MCP, calls its checker and copies the authoritative result. Its
file backend contains only the three skills' runtime Markdown. Shell, write and
delegation tools are absent. Changed policy results or unregistered evidence refs
are rejected. Unclear/unsupported requests carry no fabricated review result.

To add a capability, register its input/output contract, checker and lookup binding,
then add its skill folder to the definitions used by the approved file view. Deep
Agents handles metadata discovery and progressive loading for that view. When
business rules change, update the policy version, checker and tests together;
changing Markdown alone does not change deterministic Python rules.

## Outputs and errors

Each successful run prints JSON and saves a detailed audit under ignored `runs/`.
Set `OUTPUT = "runs/custom.json"` in `main.py` to choose a different file inside that directory.
Audits include evidence, versions, hashes, tool calls, model usage and Git revision
when available. They do not serialize credentials.

`review`, `lookup_issue`, `clarification` and `unsupported` are application outcomes
with exit code 0. `hold` and `needs_info` are business recommendations, not process
errors. Invalid configuration, failed connections/tools or changed model results
produce `response_type: error` and a nonzero exit code.

## Verify

```powershell
uv run --locked pytest -q
uv --directory mcp run --locked pytest -q
```

Tests manage their own SSE processes on available ports; they do not stop a user's
service. The normal suite needs no model key. Optional live utilities require an
explicit provider/model and incur API usage:

```powershell
uv run --locked python scripts/verify_llm.py
uv run --locked python scripts/evaluate_agent.py --start-test-server --repeats 3 --edge-cases
```

`--start-test-server` explicitly owns a temporary evaluation service. Alternatively,
pass `--mcp-url` for a separately running service. This process-management option
belongs only to the evaluator, not `main.py`.

See the [completed checklist](docs/todo.md), [architecture](docs/deep-agents-starter-plan.md),
[data guide](docs/stage-2a-data.md) and [verification report](docs/verification.md).
