# Stage 2: DeepSeek and the incident workflow

Date: 2026-12-14 (Asia/Shanghai).

This guide records the Stage 2 implementation boundary. The project now also has [Stage 3 persistence and resume](stage-3-persistence.md); the temporary runtime described here remains useful for offline tests.

Status: implemented. All 49 deterministic tests pass. Separate live checks passed for both leaky and healthy scenarios using `deepseek-flash` with thinking disabled. No PostgreSQL persistence, durable resume, or long-term-memory promotion is implemented yet.

## What runs

1. The Python runner creates explicit owner/project/thread/task/request identifiers and loads validated settings and baseline prompts.
2. It starts a synthetic HTTP service on an ephemeral loopback port and seeds its selected incident scenario.
3. A compiled LangGraph workflow calls DeepSeek with the investigation prompt, task constraints, and three tool definitions.
4. The model selects diagnostic tools. A fixed registry validates names and arguments, performs bounded local reads, and returns tool messages with source event references.
5. DeepSeek receives the tool results and continues the investigation. The graph requires configuration, connections, and logs before proceeding.
6. Separate JSON-mode calls generate a report and memory candidates. Pydantic validates shape; application checks validate task identity and source-reference membership.
7. The runner prints the outputs and safe call metadata. The service closes and process-local state is discarded.

Workflow completion means the investigation finished. It does not mean the incident was repaired. Read-only inspection cannot justify claiming that the saturated pool was fixed.

## Implemented files

| Area | Files |
| --- | --- |
| Model adapter | `src/context_engineering/llm/deepseek.py`, extended `llm/contracts.py` |
| Workflow | `graph/builder.py`, `graph/nodes.py`, extended `graph/state.py` |
| Initialization | `bootstrap.py` loads settings and prompts. The in-memory workflow runner now lives in `tests/fixtures/investigation_runtime_test.py`. |
| Diagnostics | `tools/diagnostics.py` |
| Reproducible service | `investigation/service.py`, the example script, and leaky/healthy JSON scenarios |
| Runner | `scripts/run_investigation.py` |
| Verification | Adapter tests, graph/HTTP integration tests, and explicit fixture response data |

The shared `prepare_foundation` remains offline. Importing the package does not start a model request or service. Runtime construction is explicit. The package is now version 0.2.0; the investigation prompt is 0.2.0. Other baseline prompt versions remain unchanged.

## DeepSeek adapter behavior

The adapter uses the maintained `ChatDeepSeek` integration with the configured model, endpoint, API key, request timeout, maximum output tokens, and explicit thinking toggle. The underlying client's retries are disabled so there is only one application retry layer.

Connection/timeouts and selected transient HTTP statuses are retried with bounded exponential backoff. Authentication and invalid-request errors stop immediately. Raised provider failures expose sanitized categories rather than response bodies or credentials.

Tool calling uses the maintained client's tool binding. Report and extraction steps use JSON-object mode with supplied application schemas; JSON-object mode alone does not enforce those schemas. Invalid shape, mismatched task identity, unknown source references, self-promoted candidates, or unsupported resolution claims trigger at most the configured number of repair attempts, then fail closed.

This validates source membership, not the truth of every sentence. Verification/promotion policy remains Stage 4 work. The live healthy run produced a time-sensitive pool-observation candidate; it is not automatically accepted as lasting project knowledge.

Call records include backend, purpose, requested model, request attempts, and available token usage. Prompt references and non-secret model configuration are attached to task state. These records are temporary until later persistence work.

## Bounds and configuration

Existing DeepSeek connection/token settings still apply. Stage 2 adds:

| Setting | Default | Behavior |
| --- | --- | --- |
| `MAX_TOOL_ROUNDS` | 4 | Bounds assistant investigation turns, including evidence reminders and the continuation after tools |
| `MAX_TOOL_CALLS_PER_ROUND` | 3 | Rejects excessive tool batches before execution |
| `MAX_STRUCTURED_REPAIRS` | 1 | Allows one correction attempt after an invalid report/extraction response |

Diagnostics accept only a loopback service root and fixed route names. The model cannot choose URLs or SQL. Logs are limited to 1–50 entries; each HTTP response is capped at 64 KiB and uses a five-second timeout. The service retains at most 100 diagnostic log entries.

The graph permits a schema-valid `resolved` report only when current pool diagnostics have an available connection and the report includes evidence-linked findings. That is a limited example-specific guard, not a general remediation verifier. The observed live leaky and healthy reports both returned `inconclusive`, without claiming repair.

## Running it

Configure `DEEPSEEK_API_KEY` in the environment or a local ignored `.env` file. PostgreSQL credentials are not needed in Stage 2. Keep the project root as the working directory.

```powershell
.\.venv\Scripts\python.exe scripts/setup/validate_foundation.py
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe scripts/run_investigation.py
```

The first two commands are offline. The last makes live DeepSeek calls with synthetic diagnostic data. Change `SCENARIO` in the runner from `"leaky"` to `"healthy"` to inspect the healthy reference. Edit request/identity selection as Python data; no argument parser or registered console command is used.

See the [incident service guide](incident-service.md) for the bundled scenarios and diagnostic endpoints. The runner handles the service lifecycle automatically for an investigation.

## Verification evidence

### Deterministic tests

`python -m pytest` passed 49 tests, including the 30 foundation cases. The additional cases cover rate-limit/server-error backoff, exhausted connection/timeout retries, permanent-error redaction, explicit mode configuration, JSON repair limits, actual HTTP diagnostic reads, healthy/leaky pool behavior, task constraints, loop bounds, unknown tools/arguments, false resolution, invented sources, changed identity, and candidate self-verification.

Fixture calls are explicitly labeled `fixture`. Integration tests exercise the real local HTTP service and graph with fixture model responses. They are not presented as live model checks. Resume requests fail explicitly before any model call because Stage 3 persistence does not exist yet.

### Live DeepSeek checks

Both checks used the configured API key without printing it, `deepseek-flash`, thinking disabled, and only synthetic service data:

| Scenario | Observed diagnostics | Live outcome |
| --- | --- | --- |
| Leaky | Two active connections, none available, one timeout from three requests, release disabled | All three tools used; continuation and validated JSON report/extraction passed; 5 model calls; no repair claimed |
| Healthy | No active connections, two available, zero timeouts from three requests, release enabled | All three tools used; continuation and validated JSON report/extraction passed; 4 model calls, each one request attempt; model stated that timeouts were not reproduced |

The tests required network permission in the execution sandbox. No database or production system was contacted. Call counts and response wording are observations, not guarantees for future model runs.

## Remaining boundaries

- Events, observations, outputs, prompt references, and call records currently live only in memory. They are not durable history, checkpoints, or audit storage.
- Resume raises an explicit Stage 3 error rather than silently restarting and duplicating a request.
- Candidates are never automatically promoted or saved. All three long-term schemas remain available, but not every run needs to produce every memory type.
- This is a real SQLite-backed connection-pool demonstration, not a reproduction of PostgreSQL-specific behavior.
- No conversation compaction, memory lookup, vector search, or document-RAG subsystem has been added.
- Prompt release manifests, durable model/prompt pinning, generalized context budgets, and persistent call traceability remain later stages.

See [todo.md](todo.md) for Stage 3 tasks.
