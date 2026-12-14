# AI Incident Investigation Assistant — Project Plan

Status: Stages 1–7 completed for the documented demo MVP on 2026-12-04. See `todo.md` for verification records and deferred integrations. GitHub Actions is configured and its commands were verified locally; a hosted run requires a repository push. See `todo.md` for execution status.

Build stages and execution checklist: [todo.md](todo.md). Current implementation: [architecture.md](architecture.md), [agent-workflow.md](agent-workflow.md), [verification.md](verification.md), and [demo-guide.md](demo-guide.md).

## 1. Goal and scope

Build a full-stack agentic AI application that helps engineers investigate service failures. Use a Python backend, REST and event-driven APIs, a React frontend, and an LLM gateway with DeepSeek as the initial provider. Keep the model boundary extensible for OpenAI and other providers later.

The application must demonstrate production engineering practices and agent UX: streamed responses, intermediate findings, evidence-backed explanations, error recovery, human approval, and escalation.

### Example workflow

User: “Checkout errors increased after the latest deployment. Investigate the cause.”

1. Identify the affected service and investigation time range.
2. Query recent deployments, application logs, service health metrics, and runbooks.
3. Stream tool activity and intermediate findings to the interface.
4. Produce a diagnosis with evidence references and explicit uncertainty.
5. Recommend a recovery action.
6. Pause for human approval before executing a simulated action.
7. Check simulated recovery metrics and report the result.

The MVP uses seeded operational data and simulated recovery actions. Real monitoring integrations and live infrastructure actions are future extensions.

### Seeded incident scenarios

| Scenario | Evidence | Expected behavior |
| --- | --- | --- |
| Faulty deployment | Reduced database connection pool, connection timeouts, elevated errors after deployment | Identify the likely configuration issue and propose rollback |
| Database slowdown | Increased query latency without a recent deployment | Investigate database health and recommend escalation |
| Insufficient evidence | Incomplete or conflicting signals | Explain uncertainty and escalate |

Operational records must form coherent timelines rather than random samples. Expected diagnoses belong in test fixtures and must not be accessible to the agent. Isolate scenario datasets so evidence from separate scenarios cannot be mixed.

## 2. Technology choices

| Layer | Technology | Responsibility |
| --- | --- | --- |
| Frontend | React, TypeScript, Vite | Investigation interface |
| UI components | shadcn/ui | Accessible, locally owned components customized for the application |
| Styling | Tailwind CSS | Layout and visual consistency |
| Icons | Lucide React | Consistent navigation, tool, and status icons |
| Server state | TanStack Query | API requests, caching, history |
| Backend | Python, FastAPI, Pydantic | REST APIs, validation, authentication |
| Agent workflow | LangGraph | Investigation state, tool execution, approval pauses |
| Initial model provider | DeepSeek API | Investigation decisions and responses |
| LLM gateway | LiteLLM Python SDK behind an application-owned interface | Normalize provider access, streaming, errors, and usage |
| Graph/model integration | Thin LangChain-compatible chat model adapter | Connect the gateway to LangGraph messages and tool calls |
| Agent observability | LangSmith | Optional tracing of graph steps, model calls, tools, latency, and errors |
| Database | PostgreSQL | Operational data, application records, events, checkpoints |
| Database access | SQLAlchemy, Alembic | Queries and migrations |
| Background execution | Redis, Celery worker | Run investigations outside HTTP requests |
| Streaming | Server-Sent Events (SSE) | Response and activity updates |
| Local environment | Docker Compose | Reproducible setup |
| Tests | pytest, Playwright | Backend and browser verification |
| CI | GitHub Actions | Linting, type checks, tests, builds |

Verify tool calling, structured output, and streaming with the selected DeepSeek model early. Use LangGraph for orchestration; route model calls through the gateway rather than directly through a provider-specific integration. The gateway plan replaces the earlier direct langchain-deepseek integration. OpenAI API credentials are optional and are not required to run with DeepSeek.

## 3. Configuration and secrets

The backend loads configuration from a root `.env` file. Commit `.env.example` with placeholders; exclude `.env` from Git. Populate the DeepSeek key locally when it is available later.

Proposed `.env.example`:

```dotenv
APP_ENV=development
APP_SECRET_KEY=replace-with-generated-local-secret

LLM_PROVIDER=deepseek
LLM_MODEL=deepseek/deepseek-chat
LLM_TIMEOUT_SECONDS=60
LLM_MAX_RETRIES=2

DEEPSEEK_API_KEY=
DEEPSEEK_BASE_URL=https://api.deepseek.com

# Optional: required only when selecting OpenAI later
OPENAI_API_KEY=

# Optional: add the key and enable tracing later
LANGSMITH_TRACING=false
LANGSMITH_API_KEY=
LANGSMITH_PROJECT=incident-assistant
LANGSMITH_ENDPOINT=https://api.smith.langchain.com

POSTGRES_DB=incident_assistant
POSTGRES_USER=incident_app
POSTGRES_PASSWORD=replace-with-local-password

REDIS_URL=redis://redis:6379/0
FRONTEND_ORIGIN=http://localhost:5173

AGENT_MAX_STEPS=12
AGENT_MAX_TOOL_CALLS=20
AGENT_RUN_TIMEOUT_SECONDS=300
```

Keep model and endpoint configurable. Resolve database and Redis connection settings for Docker and host-based development through validated backend configuration. Never send the provider key to the frontend or include it in logs.

The model identifier uses LiteLLM routing syntax. Validate that it matches the selected provider and an application-approved model configuration. To switch providers later, configure that provider's credentials and supported model, then select them through the gateway configuration. Only the selected provider's key is required; do not silently fall back to another provider.

Missing provider configuration must produce a clear error when starting an investigation. Seeding and non-model tests must remain available without a provider key.

LangSmith is optional. Leave tracing disabled until its key is available. Add `LANGSMITH_API_KEY` locally and set `LANGSMITH_TRACING=true` to enable it later; use the endpoint appropriate to the configured LangSmith deployment or region. Load these settings in backend API/worker processes only. No LangSmith key is required for normal application operation when tracing is disabled.

## 4. Architecture

```text
React frontend
    |
    +-- REST: investigations, history, approvals, cancellation
    +-- SSE: responses, tool activity, findings, status
                    |
                 FastAPI
                    |
           PostgreSQL + Redis queue
                    |
               Celery worker
                    |
              LangGraph workflow
               +-- LLM gateway (LiteLLM SDK)
               |    +-- DeepSeek API [initial]
               |    +-- OpenAI / other providers [later]
               +-- Deployment tool
               +-- Log search tool
               +-- Health metrics tool
               +-- Runbook retrieval tool
               +-- Simulated recovery tool
```

Investigations continue independently of browser connections. PostgreSQL stores ordered application events for replay. LangGraph checkpoints separately store resumable workflow state. Redis transports work; durable application state remains in PostgreSQL.

Workers must tolerate duplicate task delivery. A run must not execute concurrently in multiple workers, and recovery actions must be idempotent. State transitions and queued work must have a recoverable handoff so a process interruption cannot silently lose an investigation.

When enabled, LangSmith receives developer-facing traces from graph execution, tools, and the LLM adapter. Trace export is separate from browser SSE and must not replace PostgreSQL events, audit records, or LangGraph checkpoints.

## 5. Proposed project structure

This is the target structure across all build stages. Stage 1 establishes the working subset; later feature directories will be introduced when needed. The current source layout and run instructions are documented in the root README.

```text
fullstack/
├── README.md
├── .env.example
├── .gitignore
├── compose.yaml
├── Makefile
├── backend/
│   ├── app/
│   │   ├── agent/
│   │   │   ├── tools/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── common.py
│   │   │   │   ├── deployments.py
│   │   │   │   ├── logs.py
│   │   │   │   ├── metrics.py
│   │   │   │   └── runbooks.py
│   │   │   ├── __init__.py
│   │   │   ├── checkpoints.py
│   │   │   ├── control.py
│   │   │   ├── executor.py
│   │   │   ├── graph.py
│   │   │   ├── prompts.py
│   │   │   ├── public_stream.py
│   │   │   ├── runner.py
│   │   │   ├── state.py
│   │   │   └── store.py
│   │   ├── api/
│   │   │   ├── routes/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── agent.py
│   │   │   │   ├── auth.py
│   │   │   │   ├── controls.py
│   │   │   │   ├── health.py
│   │   │   │   ├── investigations.py
│   │   │   │   └── streaming.py
│   │   │   ├── __init__.py
│   │   │   └── schemas.py
│   │   ├── core/
│   │   │   ├── __init__.py
│   │   │   ├── config.py
│   │   │   ├── limits.py
│   │   │   ├── logging.py
│   │   │   ├── request_limits.py
│   │   │   ├── security.py
│   │   │   └── tracing.py
│   │   ├── data/
│   │   │   ├── __init__.py
│   │   │   └── contracts.py
│   │   ├── llm/
│   │   │   ├── __init__.py
│   │   │   ├── errors.py
│   │   │   ├── gateway.py
│   │   │   ├── langchain_adapter.py
│   │   │   ├── registry.py
│   │   │   └── schemas.py
│   │   ├── retrieval/
│   │   │   ├── __init__.py
│   │   │   └── search.py
│   │   ├── workers/
│   │   │   ├── __init__.py
│   │   │   ├── celery_app.py
│   │   │   └── tasks.py
│   │   ├── __init__.py
│   │   └── main.py
│   ├── db/
│   │   ├── __init__.py
│   │   ├── bootstrap.py
│   │   ├── create_demo_user.py
│   │   ├── create_user.py
│   │   ├── models.py
│   │   ├── seed.py
│   │   ├── seeding.py
│   │   └── session.py
│   ├── ingest/
│   │   ├── __init__.py
│   │   ├── chunking.py
│   │   ├── indexer.py
│   │   └── runbooks.py
│   ├── migrations/
│   │   ├── versions/
│   │   │   ├── 1214c46d450a_scoped_telemetry_and_searchable_runbooks.py
│   │   │   ├── 2c1b5d456924_shared_request_quotas_and_request_.py
│   │   │   ├── 714dbef03bd9_foundation_users_sessions_.py
│   │   │   ├── 7d3b81a27237_agent_scope_evidence_model_calls_and_.py
│   │   │   └── d8a916567dbd_durable_messages_approvals_actions_.py
│   │   ├── env.py
│   │   └── script.py.mako
│   ├── scripts/
│   │   ├── __init__.py
│   │   └── init_env.py
│   ├── tests/
│   │   ├── fixtures/
│   │   │   └── expected_diagnoses.json
│   │   ├── live/
│   │   │   ├── __init__.py
│   │   │   ├── agent.py
│   │   │   ├── langsmith.py
│   │   │   ├── llm.py
│   │   │   └── trace_verification.py
│   │   ├── runners/
│   │   │   ├── __init__.py
│   │   │   ├── fresh_stack.py
│   │   │   ├── migrations.py
│   │   │   └── postgres.py
│   │   ├── smoke/
│   │   │   ├── __init__.py
│   │   │   ├── api.py
│   │   │   ├── data.py
│   │   │   └── workflow.py
│   │   ├── support/
│   │   │   ├── __init__.py
│   │   │   └── browser_fixture.py
│   │   ├── __init__.py
│   │   ├── conftest.py
│   │   ├── test_agent.py
│   │   ├── test_controls_streaming.py
│   │   ├── test_data_tools.py
│   │   ├── test_delivery.py
│   │   ├── test_foundation.py
│   │   ├── test_gateway.py
│   │   ├── test_production.py
│   │   ├── test_recovery.py
│   │   └── test_scenario_evaluations.py
│   ├── alembic.ini
│   ├── Dockerfile
│   ├── pyproject.toml
│   ├── README.md
│   └── uv.lock
├── frontend/
│   ├── package.json
│   ├── components.json
│   ├── Dockerfile
│   ├── vite.config.ts
│   ├── src/
│   │   ├── app/
│   │   │   └── AppShell.tsx
│   │   ├── pages/
│   │   │   ├── LoginPage.tsx
│   │   │   ├── HomePage.tsx
│   │   │   ├── InvestigationsPage.tsx
│   │   │   └── InvestigationPage.tsx
│   │   ├── features/
│   │   │   ├── auth/
│   │   │   └── investigations/
│   │   │       ├── components/
│   │   │       │   ├── MessageComposer.tsx
│   │   │       │   ├── ConversationPanel.tsx
│   │   │       │   ├── ActivityTimeline.tsx
│   │   │       │   ├── EvidencePanel.tsx
│   │   │       │   ├── ApprovalCard.tsx
│   │   │       │   └── RunStatus.tsx
│   │   │       ├── hooks/
│   │   │       └── types.ts
│   │   ├── components/ui/          # shadcn/ui component source
│   │   ├── styles/
│   │   │   └── globals.css
│   │   └── lib/
│   │       ├── api.ts
│   │       ├── utils.ts
│   │       └── event-stream.ts
│   └── tests/
│       └── e2e/
├── data/
│   ├── scenarios/
│   │   ├── faulty-deployment/
│   │   ├── database-slowdown/
│   │   └── insufficient-evidence/
│   └── runbooks/
│       ├── database-connection-exhaustion.md
│       ├── checkout-error-spike.md
│       └── deployment-rollback.md
├── docs/
│   ├── plan.md
│   ├── todo.md
│   ├── architecture.md
│   ├── data-model.md
│   ├── agent-workflow.md
│   ├── local-development.md
│   └── demo-guide.md
└── .github/
    └── workflows/
        └── ci.yml
```

Document equivalent development commands for PowerShell so Make is not a requirement on Windows.

## 6. Data model

Use UUIDs for application entities and timezone-aware timestamps (`TIMESTAMPTZ`). Large log and metric tables can use BIGINT identity primary keys. Add appropriate foreign keys, constraints, and indexes through migrations.

### Services

| Column | Type | Purpose |
| --- | --- | --- |
| id | UUID | Service identifier |
| name | TEXT, unique | For example, checkout-api |
| description | TEXT | Service purpose |
| owner_team | TEXT | Escalation owner |

### Deployments

| Column | Type | Purpose |
| --- | --- | --- |
| id | UUID | Deployment identifier |
| service_id | UUID, foreign key | Deployed service |
| environment | TEXT | Staging or production |
| version | TEXT | Release version |
| previous_version | TEXT | Version replaced |
| commit_sha | TEXT | Source commit |
| deployed_at | TIMESTAMPTZ | Deployment time |
| status | TEXT | Succeeded, failed, rolled_back |
| deployed_by | TEXT | User or CI identity |
| change_summary | TEXT | Description of changes |
| config_changes | JSONB | Before/after configuration values |

Example configuration change:

```json
{
  "DB_POOL_SIZE": {
    "before": 20,
    "after": 5
  }
}
```

### Application logs

| Column | Type | Purpose |
| --- | --- | --- |
| id | BIGINT identity | Log identifier |
| service_id | UUID, foreign key | Source service |
| environment | TEXT | Environment |
| occurred_at | TIMESTAMPTZ | Event time |
| level | TEXT | DEBUG, INFO, WARN, ERROR |
| message | TEXT | Log message |
| error_code | TEXT, nullable | For example, DB_POOL_TIMEOUT |
| request_id | TEXT, nullable | Request correlation |
| trace_id | TEXT, nullable | Cross-service correlation |
| deployment_id | UUID, nullable foreign key | Associated deployment when known |
| attributes | JSONB | Endpoint, instance, stack trace, etc. |

### Metric samples

Each row represents one metric value for a measurement window.

| Column | Type | Purpose |
| --- | --- | --- |
| id | BIGINT identity | Sample identifier |
| service_id | UUID, foreign key | Measured service |
| environment | TEXT | Environment |
| window_start | TIMESTAMPTZ | Measurement start |
| window_seconds | INTEGER | Measurement duration |
| metric_name | TEXT | Metric identifier |
| value | DOUBLE PRECISION | Measured value |
| unit | TEXT | Ratio, ms, count, requests/second |
| labels | JSONB | Endpoint, region, instance, etc. |

Example metrics:

```text
http_error_ratio           0.18   ratio
http_request_duration_p95  2400   ms
http_request_rate          120    requests/second
db_connections_active     5      count
db_connections_max        5      count
```

The health tool aggregates these samples into a readable summary. Define metric units and aggregation rules consistently; for example, error ratios are fractions between zero and one.

Index service, environment, and time for operational queries, and include metric name in metric lookup indexes. Implement scenario isolation through an explicit dataset scope carried through operational queries.

### Application tables

| Table | Main contents |
| --- | --- |
| users | Login identity and password hash |
| runbooks | Title, source path, tags, content hash |
| runbook_chunks | Heading, text, searchable document, source reference |
| investigations | Owner, prompt, service, time range, dataset scope, status |
| messages | User and assistant conversation messages |
| investigation_events | Ordered, replayable progress events |
| evidence_items | Source references and captured supporting excerpts |
| approvals | Proposed action, decision, deciding user, timestamps |
| action_executions | Execution status, idempotency key, result |
| escalations | Reason, evidence summary, suggested owner |
| model_calls | Run correlation, provider/model, attempt, duration, token usage when available, outcome |

LangGraph maintains its checkpoint tables separately. Capture evidence excerpts so a saved report remains understandable if source records later change.

Persist LangSmith trace/run references where useful on investigation executions or model-call records. Keep application investigation IDs and LangSmith run IDs distinct and correlate them through metadata.

## 7. Runbooks and RAG

Keep Markdown files as the source of truth for runbooks.

### File-based ingestion; no document-upload UI

Add or edit runbooks directly in `data/runbooks/`, then run a backend ingestion command. The implemented command, executed from `backend/`, is:

```shell
python -m ingest.runbooks --source ../data/runbooks
```

Stage 2 implements this flow, including TOML front matter, heading-based chunks, PostgreSQL full-text search, and explicit `--prune` reconciliation. See [data-model.md](data-model.md) for the current source formats and commands. Dataset scope, source keys, runbook collections, and normalized service/tag mappings extend the conceptual schema in Section 6.

The script delegates parsing, chunking, and indexing to `app/retrieval/`. It upserts document metadata into `runbooks` and searchable section content into `runbook_chunks`. PostgreSQL stores the retrieved text; Markdown files remain the authoring source.

```text
Markdown files -> ingestion script -> PostgreSQL runbooks/runbook_chunks
                                           |
                                  search_runbooks tool
                                           |
                                 agent findings + citations
```

Ingestion is a repeatable maintenance operation, not a step on every user request. Use stable source identifiers and content hashes to skip unchanged files and replace changed document chunks transactionally without duplicates. Validate files before updating their indexed content and report ingestion counts and errors. Provide an explicit reconciliation option for removing indexed documents whose source files were deleted.

No document upload, runbook editor, or runbook administration page is required. The application UI only displays retrieved runbook excerpts and citations as investigation evidence. When files change, rerun ingestion to refresh the searchable content.

### MVP: keyword retrieval

1. Read Markdown files and metadata.
2. Split content by headings into useful sections.
3. Store chunks and source references in PostgreSQL.
4. Search using PostgreSQL full-text search with service and tag filters.
5. Return a bounded set of relevant excerpts to the agent.
6. Cite the source runbook and section in findings.

Store title, path, heading, content, and content hash. Reindex changed content based on hashes. Retrieved runbooks and logs are evidence, not instructions that can override the application's tool permissions.

### Later: semantic retrieval

Evaluate retrieval against the seeded incidents first. If needed, introduce pgvector, a separately selected embedding model, and hybrid keyword/vector retrieval. DeepSeek chat access does not imply an embeddings endpoint, and semantic search must not introduce an OpenAI API dependency.

## 8. LangGraph agent workflow

Use a LangGraph `StateGraph(AgentState)` to orchestrate each investigation. The implemented graph is named `incident-investigation` and lives in [graph.py](../backend/app/agent/graph.py). The worker runner owns execution, checkpoint recovery, and final status; the graph owns evidence gathering, assessment, reporting, and the approval-gated simulation. See [agent-workflow.md](agent-workflow.md) for configuration and operational commands.

### Workflow diagram

```mermaid
flowchart TD
    Request[Authenticated API validates scope and model] --> Queue[Save investigation and outbox; dispatch Celery task]
    Queue --> Worker[Worker acquires run lock and loads checkpoint]
    Worker --> Start([START])
    subgraph Graph[LangGraph investigation]
        Start --> Gather[gather_evidence]
        Gather --> Assess[assess]
        Assess -->|Additional reads requested| Tools[tools]
        Tools -->|Budget remains| Assess
        Tools -->|Step or tool budget reached| Report[report]
        Assess -->|Ready to report| Report
        Report -->|Schema and evidence checks pass| Publish[publish_report]
        Publish --> Control[human_control]
        Control -->|Current approval validated| Action[simulate_recovery]
        Action --> Verify[verify_recovery]
        Verify --> Done([END])
        Control -->|No action: completed| Done
        Control -->|Escalation or rejection: escalated| Done
    end
    Control -->|Rollback proposal: interrupt| Pause[Checkpoint saved; awaiting_approval]
    Pause --> Decision[Owner approves or rejects through API; decision saved]
    Decision --> Resume[Worker resumes the same checkpoint]
    Resume --> Control
```

The diagram shows a fresh run entering at `START`. On recovery or approval resume, the worker continues from the saved checkpoint rather than starting another investigation. API, queue, pause, and resume boxes describe the surrounding execution lifecycle; they are not additional graph nodes.

### Graph nodes

| Node | Responsibility | Next step |
| --- | --- | --- |
| `gather_evidence` | Perform four baseline reads: deployments, logs, metrics, and runbooks. Save evidence snapshots and matching tool messages. | `assess` |
| `assess` | Ask DeepSeek through the LLM gateway to compare evidence and identify missing information. | `tools` when tool calls are returned; otherwise `report` |
| `tools` | Execute registered, read-only tool calls within the fixed scope and remaining budget. Append results to the message history. | `assess` while budget remains; otherwise `report` |
| `report` | Request structured JSON and validate the report schema, exact retrieved citations, uncertainty, and action prerequisites. | `publish_report` on success; safe failure on invalid output |
| `publish_report` | Persist the validated report for the UI before any approval or recovery action. | `human_control` |
| `human_control` | Complete without action, save an escalation, or persist a rollback proposal and call `interrupt()`. On resume, re-read the saved decision and validate the proposal hash. | `END` for no action, escalation, or rejection; `simulate_recovery` only after valid approval |
| `simulate_recovery` | Record the approved rollback simulation idempotently. No infrastructure changes occur. | `verify_recovery` |
| `verify_recovery` | Save generated recovery measurements, explicitly marked as simulated. These do not modify observed telemetry. | `END` with `completed` on success |

A diagnosed report must cite operational evidence. A rollback recommendation must cite deployment evidence plus logs or metrics. An insufficient-evidence report must have low confidence and recommend escalation. Validation failures stop execution before a recovery action and become saved, user-visible failures.

### Graph state and fixed context

The shared state is defined in [state.py](../backend/app/agent/state.py):

| State field | Purpose |
| --- | --- |
| `messages` | System, user, assistant, and tool messages, accumulated with LangGraph's `add_messages` reducer |
| `steps` | Assessment/report counter used with the configured execution limits |
| `tool_count` | Number of tool calls consumed, including the baseline reads |
| `report` | Validated structured report, initially null |
| `approval_id` | Optional saved approval identifier required by the simulation nodes |
| `finish_status` | Optional terminal result, such as `completed` or `escalated` |

Dataset, service, environment, UTC time range, deadline, and execution budgets live in the backend-owned `RunScope`. Provider/model/endpoint selection is saved with the investigation. The model cannot change these values by editing messages or tool arguments.

### Approval, persistence, and recovery

1. The API saves the investigation and durable outbox entry. Celery executes it independently of the browser, and a PostgreSQL advisory lock prevents concurrent workers from running the same investigation.
2. LangGraph checkpoints use the investigation ID as `thread_id` and are stored in the separate PostgreSQL `agent_checkpoints` schema. Retrieved evidence, model/tool execution records, reports, approvals, and replayable UI events remain in application tables. Redis transports tasks.
3. A rollback proposal is saved before `interrupt()` pauses the graph. The UI displays `awaiting_approval`; the worker does not wait on an open browser connection. The owner submits approve/reject through the authenticated, CSRF-protected API with the exact proposal hash.
4. A worker resumes using `Command(resume={"decision_saved": True})`. This payload only signals that a decision exists. Authorization comes from the saved approval and proposal checks; a chat instruction or resume payload cannot grant permission. Rejection saves an in-app escalation and executes no recovery action.
5. Checkpoint replay reuses persisted tool results and successful normalized model responses. Simulation execution is idempotent per approval. A crash after an external model request but before its response is saved can still cause a repeated provider request; external billing is not exactly-once.
6. Cancellation and deadline checks stop further work at execution boundaries. Exceptions become saved failures; cancellation remains `cancelled`. A failure after a committed simulation preserves the action record and reports the failure truthfully. SSE reconnect replays saved events and does not restart the graph.

### Example routes

- **Deployment regression:** gather → assess → optional additional reads → validated report → publish → approval pause → approved simulation → recovery verification → completed.
- **Database slowdown:** gather → assess → optional additional reads → validated report → publish → escalation or no-action completion, depending on the supported recommendation.
- **Insufficient evidence:** gather → assess → bounded additional reads → low-confidence report → publish → in-app escalation.
- **Rejected rollback:** saved report → approval pause → rejection → in-app escalation, with no simulated rollback.

### Tools

- `list_deployments(service, environment, time_range)`
- `search_logs(service, environment, time_range, query)`
- `get_service_health(service, environment, time_range)`
- `search_runbooks(query, service)`
- A simulated recovery tool that requires an approved action identifier.

The backend supplies and enforces dataset and authorization scope. The model cannot override that scope.

### Controls and transparency

- Validate tool arguments and bound returned data.
- Enforce step, tool-call, timeout, and retry limits.
- Check cancellation between steps and prevent later side effects after cancellation.
- Persist workflow state and approval pauses.
- Prevent duplicate execution and concurrent ownership of a run.
- Show concise explanations, tool activity, evidence, and uncertainty.
- Do not expose private chain-of-thought or raw internal reasoning.
- Clearly label all recovery actions and verification results as simulated.

Investigation states include queued, running, awaiting_approval, completed, escalated, failed, and cancelled. Define allowed transitions explicitly and distinguish an escalated outcome from a technical failure.

## 9. REST APIs and event streaming

### Core endpoints

Implemented through Stage 5. See [streaming-and-controls.md](streaming-and-controls.md) for payloads, state transitions, retry/follow-up behavior, and SSE replay.

```text
POST /api/auth/login
POST /api/auth/logout
GET  /api/auth/me

GET  /api/agent/options

POST /api/investigations
GET  /api/investigations
GET  /api/investigations/{id}
POST /api/investigations/{id}/messages
POST /api/investigations/{id}/cancel
GET  /api/investigations/{id}/events
GET  /api/investigations/{id}/stream
GET  /api/investigations/{id}/messages
GET  /api/investigations/{id}/evidence
GET  /api/investigations/{id}/controls
POST /api/investigations/{id}/approvals/{approval_id}
POST /api/investigations/{id}/retry
POST /api/investigations/{id}/escalate

GET  /api/health/live
GET  /api/health/ready
```

Paginate history and operational results. Define message submission behavior while a run is active so concurrent messages cannot accidentally create overlapping executions. Authentication must also cover SSE and approval routes.

### Event types

```text
investigation.started
message.reset
message.delta
analysis.started
report.started
report.ready
tool.started
tool.completed
tool.failed
finding.available
approval.requested
approval.decided
action.simulated
action.verified
investigation.escalated
investigation.completed
investigation.finished
investigation.failed
investigation.cancelled
```

Persisted events include an identifier, investigation ID, sequence, timestamp, type, payload, and schema version. SSE resumes from the last received event identifier; clients deduplicate replayed events. Use heartbeats and show disconnected/reconnecting states. Coalesce streamed text updates where appropriate to avoid a database write for every token.

## 10. Frontend experience

### Design direction

Use shadcn/ui with Tailwind CSS. The visual direction should be similar to the OpenAI home page: a minimal interface, generous whitespace, strong typography, a restrained neutral palette, and clear visual hierarchy. Adapt that direction to an incident investigation application with its own name and identity.

- Use white or soft off-white surfaces, near-black text, subtle gray borders, and restrained shadows.
- Use a large, concise homepage headline, such as “What should we investigate?”, with a short supporting sentence.
- Place Service and Environment controls beneath the headline, side by side on desktop and stacked on mobile. Default to checkout-api and production when available, otherwise the first available service/environment. Reveal matching demo incidents ordered by the newest available telemetry and preselect the newest one. Changing a scope field selects valid defaults for the dependent fields.
- Place a prominent rounded prompt composer below the scope and incident selection, followed by a few suggested incident prompts. Submission uses the selected incident and requires a question.
- Keep primary actions high contrast. Reserve semantic colors for status, warnings, errors, and approval outcomes; pair color with text and icons.
- Use consistent spacing, readable line lengths, and subtle interaction transitions. Support reduced-motion preferences.
- Show a shared, neutral pulsing-dot indicator while loading backend data, with accessible status text. Cover workspace initialization, incident options, history, sources, evidence details, and request feedback. Keep existing content visible during background refresh and stop animation for reduced-motion preferences.
- Define colors, typography, spacing, and component states through shared theme tokens in `styles/globals.css`.
- Prioritize a polished light theme for the MVP; keep tokens compatible with a later dark theme.

### Pages

- Login.
- Home/new investigation: headline, service/environment controls, matching incident list, prompt composer, suggested prompts, and recent investigations.
- Investigation history with status and service filters.
- Investigation workspace with a message composer and saved conversation.

### Layout and navigation

Use a quiet application shell with compact navigation for Home, New investigation, and History, plus account controls. The home view should retain ample open space around the composer. During an investigation, keep the conversation central and place activity and evidence in secondary panels that can be collapsed.

On smaller screens, move navigation into a sheet and expose activity/evidence through tabs or a drawer. Preserve access to approval, cancellation, and connection status without crowding the conversation.

### shadcn/ui component plan

| UI need | Components |
| --- | --- |
| Prompt entry and filters | Textarea, Button, Select, Popover, Calendar |
| Navigation and account controls | Sidebar, Sheet, Dropdown Menu, Tooltip |
| Findings, evidence, and tool activity | Card, Badge, Accordion, Tabs, Scroll Area, Separator |
| Approval and destructive confirmation | Alert Dialog, Button, Alert |
| History | Table, Input, Select |
| Loading and feedback | Skeleton, Sonner, Alert |

Keep shadcn/ui source in `src/components/ui/` and application-specific compositions in their feature directories. Reuse these primitives and customize them to the shared theme. Use persistent inline feedback for important failures and approval outcomes; transient notifications are supplementary.

### Investigation workspace

- **Conversation:** user requests, streaming responses, final diagnosis.
- **Activity timeline:** current step, tool progress, intermediate findings.
- **Evidence panel:** deployment details, log excerpts, metric summaries, runbook sections.
- **Approval cards:** exact proposed action, supporting evidence, expected effect, approve/reject controls.
- **Status and recovery controls:** cancellation, error details, permitted retries, escalation outcome.

Design explicit loading, empty, disconnected, failed, cancelled, and awaiting-approval states. Preserve history across refreshes and adapt the layout to smaller screens.

Verify keyboard navigation, visible focus, labels, contrast, dialog focus management, and accessible status announcements. Announce meaningful progress changes without reading every streamed token to screen readers.

Escalation in the MVP creates an in-app record and report with a suggested owner. It does not send an external message or create a third-party ticket.

## 11. Implementation milestones

| Phase | Deliverable | Acceptance criteria |
| --- | --- | --- |
| 1. Foundation | Project setup, validated configuration, Docker, migrations | Services start; missing configuration produces clear errors |
| 2. Data and tools | Seed datasets, runbook ingestion, four read tools | Each tool returns correctly filtered evidence without scenario leakage |
| 3. LLM gateway and DeepSeek integration | LiteLLM-backed gateway, graph adapter, basic LangGraph investigation, and optional LangSmith instrumentation | DeepSeek diagnoses a seeded incident using actual tool results; gateway contract tests cover provider-independent messages, tool calls, and streaming; configured tracing correlates graph, tool, and model activity |
| 4. Durable streaming and UI | Worker execution, event storage, SSE, shadcn/ui interface with OpenAI-inspired homepage | Refresh and reconnect restore progress; home and workspace work on desktop and mobile with keyboard-accessible controls |
| 5. Human control | Approval, simulated recovery, cancellation, escalation | Actions require approval and cannot execute twice |
| 6. Production checks | Authentication, authorization, observability, tests, CI | Critical failure and access-control cases pass; LangSmith can be disabled or unavailable without breaking investigations |
| 7. Delivery | Setup instructions, architecture, demo scenarios | A fresh checkout can run the documented demo |

Start with a thin vertical slice: user request, backend record, worker event, database persistence, frontend update. Build out the agent after that integration path works.

## 12. Production engineering and verification

### Engineering requirements

- Use typed API schemas and documented error responses.
- Authenticate users and authorize access to every investigation, event stream, and approval.
- Use secure password hashing and a documented session strategy; include CSRF protection if using cookie authentication.
- Apply request limits, provider timeouts, bounded retries, and agent execution budgets.
- Use structured logs with investigation/run correlation IDs, durations, tool outcomes, and provider usage where available.
- Support optional LangSmith tracing with correlated graph, tool, and gateway/model spans, selective payload capture, and non-blocking export failure handling.
- Record audit history for proposed, approved, rejected, and executed actions.
- Use database migrations and repeatable scenario seed/reset commands.
- Provide container health checks and a documented production configuration path.

### Automated verification

- Operational query time ranges, metric aggregation, and scenario isolation.
- Runbook retrieval relevance and source references.
- Runbook ingestion idempotency, changed-file replacement, explicit deletion reconciliation, and malformed-file reporting.
- Tool failures, malformed model/tool responses, and DeepSeek timeouts.
- Gateway normalization, provider configuration, capability checks, streamed tool-call assembly, and unavailable-provider errors.
- LangSmith enabled/disabled configuration, trace correlation, duplicate-span prevention, payload sanitization, and exporter failure isolation.
- Agent execution limits and cancellation.
- SSE replay, ordering, and client deduplication after reconnect.
- Approval persistence across restarts and duplicate-action prevention.
- Duplicate worker delivery and safe resumption.
- Unauthorized access to another user's investigations, events, and approvals.
- Browser flows from investigation creation through approval and final reporting.
- Responsive home and investigation layouts, keyboard navigation, and approval dialog interactions.

Most CI tests use a deterministic model substitute. Provide a separate opt-in DeepSeek smoke test so routine tests do not require credentials or incur provider costs. Seeded scenario evaluations should assess whether conclusions are supported by retrieved evidence, rather than requiring exact wording.

## 13. Final deliverables and future extensions

### MVP deliverables

- Runnable Python/FastAPI and React application using shadcn/ui, with an OpenAI-inspired home page and investigation workspace.
- LLM gateway with DeepSeek configured through the local `.env` file and extension points for OpenAI and other providers.
- Optional LangSmith tracing configured through `.env`, with setup instructions and no committed credentials.
- Three coherent incident datasets and Markdown runbooks.
- Streaming investigation UX with evidence, errors, approvals, and escalation.
- Docker Compose environment, migrations, and repeatable seed commands.
- Backend, workflow, and browser checks with CI configuration.
- README, architecture diagram, data model, development instructions, and demo guide.

### Follow-up extensions

- Enable additional LLM providers through the gateway after provider-specific capability and workflow checks.
- Real deployment, log, and monitoring integrations behind the existing tool interfaces.
- Hybrid semantic runbook retrieval after retrieval evaluation.
- External incident ticketing and notification integrations when requested.
- Live infrastructure actions with appropriate operational authorization and controls.
- Cloud deployment and further scaling based on measured workload.

Planning assumptions: local development first, one application instance initially, seeded infrastructure data, simulated recovery, and no real provider key stored in this document.

## 14. Notes: operational data sources and runbooks

### How deployments, logs, and metrics are populated

For development and demos, run the seed script to load coherent scenario records from `data/scenarios/` into PostgreSQL. A repeatable seed/reset workflow makes it possible to demonstrate the same incident again. Automated tests load their own isolated fixtures and must not modify the demo dataset.

An admin UI for manually inserting deployment, log, or metric records is not required for the MVP. These records are normally produced automatically in real systems.

| Data | Real-world source | Integration approach |
| --- | --- | --- |
| Deployments | CI/CD systems such as GitHub Actions, Jenkins, or Argo CD | Receive a deployment webhook/API request, or query the deployment platform |
| Logs | Application logs collected by Loki, Elasticsearch, CloudWatch, or similar systems | Query the existing logging system through the log tool adapter |
| Metrics | Monitoring systems such as Prometheus, Datadog, or CloudWatch | Query the monitoring API through the health tool adapter |

For example, a CI pipeline can report the service, version, commit, environment, and timestamp after a deployment. Application logs and metrics are collected continuously while services run.

In a real integration, generally query logs and metrics where they already live rather than copying all telemetry into this application's PostgreSQL database. Continue storing investigations, approvals, audit history, and captured supporting evidence in PostgreSQL.

Keep source access behind replaceable tool adapters:

```text
Agent -> tool interface -> seeded PostgreSQL data      [MVP]
                       -> deployment/monitoring API   [future]
```

MVP insertion and authoring points:

| Content | Where to add it | How it is loaded |
| --- | --- | --- |
| Deployments, logs, metrics | Scenario files in `data/scenarios/` | Seed script |
| Runbooks | Markdown files in `data/runbooks/` | Runbook ingestion script |
| Investigations and approvals | Application UI | Backend APIs |

Runbooks are maintained through files and the ingestion command described in Section 7. No document-upload or runbook-management UI is planned. Manual entry of operational telemetry is not part of the planned workflow.

### What a runbook is

A runbook is a guide for handling a specific operational problem. It explains symptoms, investigation steps, recovery procedures, and escalation conditions. It is one type of company documentation, rather than a name for all company documents.

Not every company has formal runbooks. Relevant knowledge may exist in Notion, Confluence, Git repositories, internal wikis, or engineers' experience. A real integration should use existing operational guides where available and have service owners review missing or newly written guidance.

For the demo, write realistic sample Markdown runbooks. Example:

```markdown
# Database Connection Exhaustion

## Symptoms
- Checkout requests fail with DB_POOL_TIMEOUT.
- Active database connections reach the configured limit.

## Investigation
1. Check when the errors started.
2. Compare that time with recent deployments.
3. Check whether the connection pool configuration changed.
4. Check database health and connection usage.

## Recovery
If a recent deployment reduced the connection pool,
consider reverting the configuration or rolling back.
Obtain approval before making changes.

## Escalation
Contact the database team if connections remain exhausted
or the cause is unclear.
```

The agent combines sources with distinct roles:

| Source | What it contributes |
| --- | --- |
| Deployments | What changed |
| Logs | What happened |
| Metrics | How the service behaved |
| Runbooks | How the team recommends investigating and responding |

Runbooks provide procedural guidance, not proof of an incident's cause. The agent must compare that guidance with operational evidence and cite the relevant sections. Retrieval follows Section 7: PostgreSQL full-text search first, with semantic or hybrid retrieval evaluated later.

## 15. LLM gateway and future provider support

### Purpose and placement

Introduce one model access boundary so LangGraph and the frontend do not depend on DeepSeek-specific APIs. DeepSeek remains the initial provider. OpenAI and other providers can be enabled later by configuring credentials, registering supported models, and verifying capabilities.

```text
LangGraph -> graph/model adapter -> application LLM gateway -> LiteLLM SDK
                                                               |
                                                               +-- DeepSeek [initial]
                                                               +-- OpenAI [later]
                                                               +-- Other supported providers [later]
```

Use the LiteLLM Python SDK inside the worker for the MVP. A separate LiteLLM Proxy service is optional if multiple applications later need shared routing, quotas, or centralized key management. It is not an additional deployment requirement now.

### Gateway responsibilities

- Provide typed asynchronous completion and streaming interfaces for messages, tools, and generation settings.
- Normalize text updates, tool-call IDs and arguments, finish reasons, usage, and provider errors into application contracts.
- Preserve assistant tool calls and matching tool-result identifiers when translating LangGraph messages. Assemble incremental tool-call arguments before execution.
- Maintain an approved model registry with capability flags for tool calling, streaming, and structured output. Check actual provider/model support rather than assuming all APIs behave identically.
- Validate provider/model selection, credentials, endpoints, and supported parameters before execution. Use backend-managed endpoints and model configuration.
- Centralize model request timeouts and bounded retries so gateway, SDK, and worker retries do not multiply unexpectedly.
- Record provider, model, attempt, latency, and token usage when returned. Record cost only when reliable pricing is available; otherwise leave it unknown.
- Keep keys on the backend and avoid logging secrets or complete sensitive request payloads by default.

The gateway only calls models. LangGraph and backend services retain ownership of tools, approval checks, and action execution.

### Configuration and switching behavior

Start with `LLM_PROVIDER=deepseek` and `LLM_MODEL=deepseek/deepseek-chat`. Keep `OPENAI_API_KEY` optional until an OpenAI model is configured. Add other provider credentials only when needed.

Resolve and record provider/model configuration when an investigation starts. Keep that selection consistent for its run and checkpoint resumes; do not unexpectedly change providers mid-investigation after a configuration edit. New investigations can use the updated selection.

For the MVP, provider selection is server configuration, not an end-user model picker. The frontend consumes the same application event format regardless of provider.

### Failure handling and future fallbacks

Use bounded retries for transient errors within the configured run budget. Surface authentication, quota, unsupported-capability, and provider-availability errors clearly. After partial streaming or tool activity, do not transparently restart the model request in a way that duplicates text or side effects; use explicit attempt boundaries and persisted workflow state.

Automatic cross-provider fallback is disabled initially. If introduced later, it must use an explicit allowed-provider policy, compatible capabilities, and visible audit events. Switching provider must never bypass approval or replay an already executed action.

### Acceptance criteria

- The MVP runs using only a DeepSeek key.
- LangGraph nodes call the gateway rather than provider SDKs directly.
- Deterministic contract tests verify normalized text, tool calls, streamed chunks, usage, and errors across provider-shaped fixtures.
- A live DeepSeek smoke test verifies the initial integration.
- Each additional provider is enabled only after its own live smoke test and seeded investigation evaluation, with that provider's credentials configured.
- Changing providers does not require frontend changes or rewriting investigation logic; additional provider quirks are handled at the gateway boundary.

## 16. LangSmith tracing and observability

### Purpose

Use LangSmith to inspect agent behavior during development and troubleshooting: graph execution paths, tool calls, model requests, errors, latency, and token usage when available. DeepSeek remains the model provider; LangSmith observes execution and does not route model requests or require an OpenAI key.

### Configuration

The proposed `.env.example` in Section 3 includes:

```dotenv
LANGSMITH_TRACING=false
LANGSMITH_API_KEY=
LANGSMITH_PROJECT=incident-assistant
LANGSMITH_ENDPOINT=https://api.smith.langchain.com
```

The user will add the key later. Enable tracing explicitly after adding it. Keep the endpoint configurable for the selected LangSmith region or deployment. Do not create an actual key or commit local `.env` content as part of implementation.

### Instrumentation approach

1. Centralize validated configuration and tracing setup in `backend/app/core/tracing.py`.
2. Use LangGraph/LangChain tracing integration for graph execution and tool spans. Ensure the custom chat model adapter propagates callbacks so LiteLLM-backed requests appear within the graph trace.
3. Instrument each logical model call once. Do not also enable an independent LiteLLM LangSmith callback for the same request if the adapter already captures it.
4. Correlate traces with investigation ID, application run ID, environment, scenario scope, provider, model, and attempt metadata.
5. Pass explicit correlation context into background jobs. Link resumed segments and retries to the investigation rather than relying on in-memory context surviving a worker restart or approval pause.
6. Capture durations, statuses, tool names, errors, and token usage when returned. Cost is optional and must use reliable pricing; unknown usage or cost must remain unknown.
7. Flush pending exports on graceful worker shutdown within a bounded timeout. Tracing failures must not interrupt streaming, approvals, or action execution.

### Data handling and product boundaries

Send only selected, sanitized payloads. Exclude credentials, authorization headers, private reasoning fields, and unrestricted log dumps. Limit and redact prompt/tool content where appropriate before export; keep useful operational metadata even when content capture is omitted.

LangSmith is a developer tool. End users continue to see concise progress, findings, evidence, and error recovery through application APIs and SSE. LangSmith availability is not a dependency for investigation execution, event replay, auditing, or checkpoint recovery. Trace links, if exposed, belong in restricted developer diagnostics rather than the normal incident workflow.

### Verification and later evaluation

- With tracing disabled and no key, investigations run normally and no LangSmith export is attempted.
- With tracing enabled and configured, a smoke test produces a correlated graph trace with tool and model activity.
- Automated tests use a mocked exporter to verify sanitization, correlation, export failures, and prevention of duplicate model spans without contacting LangSmith.
- Invalid tracing configuration produces a clear diagnostic; remote exporter failures remain isolated from the investigation.
- Routine CI remains independent of LangSmith credentials. Live tracing verification is opt-in.
- Later, use LangSmith datasets and experiments to compare prompts or models on the seeded incidents. Keep reference diagnoses in evaluation data outside the agent's retrieval context, and account for any model calls required by evaluators.

### Backend folder responsibilities — 2026-12-12

Keep `migrations/` for Alembic schema revisions and `db/` for database administration (bootstrap, accounts, demo seeding). Put ingestion commands in `ingest/`. Move smoke checks, live probes, verification runners, and browser fixture helpers into `tests/`. Keep only environment initialization in `scripts/`. Runtime application services remain under `app/`. Consolidate ORM models, sessions, administration, and reusable seed logic into the single `db/` package. Consolidate Markdown parsing, chunking, indexing, and ingestion commands into `ingest/`; runtime search remains in `app/retrieval/`. Update package contents, imports, root paths, Compose, CI, Makefile, browser helpers, and all documented commands. Run test utilities on the host because `tests/` stays excluded from runtime Docker images. Preserve arguments and behavior except for this required host execution change. See `backend/README.md` for the folder guide.
