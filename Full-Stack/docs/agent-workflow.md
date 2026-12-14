# Agent workflow — Stages 3–5

Stage 3 connects DeepSeek to the existing telemetry and runbook tools through an application-owned gateway. AI investigations run in Celery, persist evidence and reports in PostgreSQL, and resume from LangGraph checkpoints. The browser now streams saved events and public response drafts through SSE, with evidence sheets and durable approval controls. See [streaming-and-controls.md](streaming-and-controls.md) for Stages 4–5, including simulated recovery, cancellation, retries, follow-ups, and escalation.

## Run an investigation

1. Start the stack and load the datasets/runbooks using the README commands.
2. Add `DEEPSEEK_API_KEY` to the root `.env`. Preserve the existing application secret and other settings.
3. Recreate the API and workers after configuration changes:

   ```powershell
   docker compose up -d api worker beat
   ```

4. Open <http://localhost:5173/>, sign in, select a service and environment, choose a matching demo incident, and enter a question such as “Investigate checkout failures. Cite evidence and state uncertainty.”
5. Reopen the report from Investigations to review the diagnosis, confidence, findings, exact evidence references, uncertainties, and proposed next step.

The developer foundation smoke check remains available under tests/ without a model key; it is hidden from the normal UI. Each AI submission calls DeepSeek using fictional demo evidence. The browser never receives provider credentials.

## Execution and persistence

```mermaid
flowchart TD
    A[Authenticated API: validate fixed scope and model] --> B[Save investigation, event, outbox]
    B --> C[Scheduler publishes to Celery]
    C --> D[Worker acquires PostgreSQL advisory lock]
    D --> E[Gather deployments, logs, metrics, runbooks]
    E --> F[Assess evidence through LLM gateway]
    F -->|Additional bounded reads| G[Read-only tools]
    G --> F
    F --> H[Generate structured report]
    H --> I[Validate schema, citations, uncertainty, recommendation]
    I --> J[Persist report or safe failure]
    J --> K{Recommendation}
    K -->|Rollback| L[Checkpointed approval pause]
    L -->|Approved| M[Simulated rollback and verification]
    L -->|Rejected| N[In-app escalation]
    K -->|Escalate| N
```

The API binds dataset, service, environment, and UTC time range to the run. Tool context is created by the backend; the model can narrow a query but cannot switch datasets or expand scope. The initial four reads do not depend on model tool selection. Additional reads use registered tool schemas. Runbook retrieval uses ingested PostgreSQL full-text search; it is retrieval-augmented generation without embeddings. Markdown files remain the authoring source, with no upload UI.

`evidence_items` saves retrieved snapshots and stable references. Empty searches have a `summary_ref`, allowing a finding to cite the absence of matching results without inventing a record. Reports reject unknown citations. A diagnosis needs operational evidence, and a rollback proposal requires deployment plus log/metric evidence. Insufficient-evidence reports require low confidence and escalation. Validation checks structure and citation membership; human review is still needed to assess the interpretation of cited evidence.

Application migrations add scope, execution status, model calls, tool executions, and evidence records. Bootstrap also initializes SDK-managed checkpoint tables in the separate `agent_checkpoints` PostgreSQL schema. Redis carries tasks; it does not hold the authoritative investigation state.

A PostgreSQL advisory lock prevents simultaneous execution of a run. Persisted tool results and successful normalized model responses are reused when replaying an interrupted checkpoint. Saved model/provider/endpoint and execution limits remain fixed on resume. An interruption after a provider processes a request but before its response is saved can still cause a repeated provider request; the system cannot guarantee exactly-once external billing.

## Gateway and limits

`app/llm/registry.py` enables only the verified DeepSeek chat model. `gateway.py` centralizes completion, streaming assembly, tool-call normalization, timeouts, bounded retries, safe errors, and token usage. `langchain_adapter.py` connects it to LangGraph. Private provider reasoning fields are omitted. LiteLLM SDK retries are disabled to avoid multiplying the gateway retry budget; a stream that has emitted output is not automatically replayed.

| Setting | Default | Meaning |
| --- | --- | --- |
| `LLM_PROVIDER` | `deepseek` | Registered provider |
| `LLM_MODEL` | `deepseek/deepseek-chat` | Verified tool/JSON/streaming model |
| `LLM_TIMEOUT_SECONDS` | `60` | Request budget including retries |
| `LLM_MAX_RETRIES` | `2` | Gateway retry allowance |
| `AGENT_MAX_STEPS` | `12` | Graph execution limit |
| `AGENT_MAX_TOOL_CALLS` | `20` | Bounded read-tool budget |
| `AGENT_RUN_TIMEOUT_SECONDS` | `300` | Persisted overall execution deadline |

Model-call records correlate requests, attempts, duration, usage, and safe error codes with the investigation. Cost remains null when a reliable price is unavailable. A missing model key prevents an AI job from being queued; provider failures become saved, user-visible failures. There is no automatic cross-provider fallback. Adding OpenAI later requires registration, credentials, capability checks, and live verification through the same gateway contract.

## Optional LangSmith

Add the key locally and set these backend-only variables when tracing is wanted:

```dotenv
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=your-local-key
LANGSMITH_PROJECT=incident-assistant
LANGSMITH_ENDPOINT=https://apac.api.smith.langchain.com
LANGSMITH_WORKSPACE_ID=
```

That endpoint is for APAC accounts at `apac.smith.langchain.com`. Use the endpoint matching the key's region. A workspace ID, when required by the key, must be a UUID; leave it empty otherwise. See the [LangChain regional endpoint guide](https://support.langchain.com/articles/6271700631-pointing-the-langsmith-sdk-and-cli-at-a-non-us-regional-endpoint).

Recreate API/worker containers after editing `.env`. Tracing remains disabled by default. Tracing initialization/export failures are isolated from investigation success, and shutdown flushes have bounded waits. One explicit LangChain tracer exports correlated graph, tool, and model spans. Inputs and outputs are hidden, so prompts, tool results, reports, and keys are not exported; the trace retains execution metadata such as run IDs, model, timing, and status. Application evidence and events remain in PostgreSQL.

The exporter also strips token events, serialized closures, raw exception text, and unapproved metadata before SDK writes. The opt-in trace probes verify successful writes and redaction before sending. They work with write-only keys; a 403 from the trace-reading API does not by itself mean export failed. Probe writes are synchronous for verification; normal application export uses SDK batching.

## Verification commands

Run routine checks from `backend/`; they substitute deterministic model fixtures and disable external tracing:

```powershell
uv run pytest -q
uv run python -m tests.runners.postgres
```

These separate opt-in commands use configured external services:

```powershell
# Two small DeepSeek checks: JSON response and streamed tool calls.
uv run python -m tests.live.llm

# API -> outbox -> worker -> real DeepSeek -> saved report.
uv run python -m tests.live.agent --scenario faulty-deployment

# Real APAC trace writes, synthetic spans, no model API calls.
uv run python -m tests.live.langsmith

# Direct graph execution with real DeepSeek and redacted trace write verification.
uv run python -m tests.live.agent --direct --trace --scenario database-slowdown
```

Live agent checks create saved demo investigations. A supported rollback report stops at `awaiting_approval`; escalation reports finish as `escalated`. `--trace` enables tracing for that direct check only, without editing `.env`. Supported scenario arguments are `faulty-deployment`, `database-slowdown`, and `insufficient-evidence`.

To check an already completed AI report on desktop and mobile without new model calls, run from `frontend/`:

```powershell
$env:LIVE_REPORT_ID = 'the-completed-investigation-uuid'
npm.cmd run test:e2e -- agent-preview.spec.ts
Remove-Item Env:LIVE_REPORT_ID
```

Without that opt-in variable, report-preview tests skip; standard browser checks verify the AI-only home page without submitting provider requests. Provider output can vary. Unsupported citations fail closed instead of displaying a fabricated reference.

## Relevant source

```text
backend/app/llm/                  Registry, gateway, contracts, model adapter
backend/app/agent/graph.py        Gather, assess, optional tools, validated report
backend/app/agent/store.py        Saved calls, tool cache, evidence, progress events
backend/app/agent/executor.py     Registered read tools and fixed scope
backend/app/agent/checkpoints.py  PostgreSQL checkpoint schema/setup
backend/app/agent/runner.py       Ownership, resume, deadline, terminal persistence
backend/app/core/tracing.py       Optional redacted LangSmith exporter
backend/tests/smoke/             Local verification commands
backend/tests/runners/           Isolated PostgreSQL/migration/fresh-stack checks
backend/tests/live/              Opt-in provider/tracing probes
frontend/src/pages/HomePage.tsx  Service/environment scope and matching demo incidents
```
