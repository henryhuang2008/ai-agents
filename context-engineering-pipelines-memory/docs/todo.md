# Implementation TODO and detailed stages

Date: 2026-12-09 (Asia/Shanghai).

Updated: 2026-12-14 (Asia/Shanghai). Stages 1–7 implemented and verified for the local prototype; simple retrieval retained.

Status: all seven stages are complete for the documented local prototype. The regression suite passed 89 tests, the eight-case fixture acceptance evaluation passed, and separate live DeepSeek checks verified memory recall and summarization/recovery. See the stage guides and measured limitations.

References: [implementation plan](implementation-plan.md), [project structure](project-structure.md), [conversation notes](conversation-notes.md), and [conversation transcript](conversation-transcript.md).

## Fixed direction

- DeepSeek supplies LLM calls. The configurable choice `deepseek-flash` with thinking disabled passed Stage 2 live tool/continuation and structured-output checks for both example scenarios.
- Python scripts start and resume investigations. The entry point is `scripts/run_investigation.py`; no argument parser or installed console command is required.
- A custom LangGraph graph owns workflow execution and structured working state.
- PostgreSQL supports original history, long-term memory, and LangGraph persistence, with separate ownership boundaries.
- LangGraph's supported checkpointer handles recovery; do not build a second checkpoint engine.
- Original history remains separate from summarized model context.
- Keep working memory, conversation summaries, and episodic/semantic/procedural memory. Semantic memory is facts/preferences, not a requirement for vector search.
- Retrieve long-term memory with owner/project/type/status filters, structured fields, and basic keyword matching. No document ingestion, chunking, embeddings, pgvector, RAG framework, or LLM reranker is required.
- Prompt files and releases are versioned locally. GitHub and MemGPT/Letta are not required.

## Tracking rules

- Check an implementation item only after its deliverable exists and its stated verification passes.
- Record important decisions and verification evidence here as implementation proceeds.
- Never mark a live integration check complete merely because its mocked equivalent passed.
- Keep stages small enough to demonstrate progress. Minimal prompt loading and model-configuration capture must exist before the first LLM run; Stage 6 completes release management rather than introducing prompts for the first time.
- This document schedules work by dependency, without assigning dates or estimates that have not been agreed.

## Stage overview

| Stage | Deliverable | Depends on | Status |
| --- | --- | --- | --- |
| 1 | Contracts, configuration, and minimal project foundation | Current planning documents | Complete — 2026-12-14 |
| 2 | DeepSeek integration, Python runner, and reproducible incident service | Stage 1 | Complete — 2026-12-14 |
| 3 | Durable history, working state, checkpoints, and recovery | Stages 1–2 | Complete — 2026-12-14 |
| 4 | Episodic, semantic, and procedural memory with simple filter/keyword lookup | Stage 3 | Complete — 2026-12-14 |
| 5 | Context assembly, simple memory selection, and conversation summarization | Stages 3–4 | Complete — 2026-12-14 |
| 6 | Prompt releases, model pinning, and execution traceability | Basic prompt/model records from Stages 1–3; full context pipeline from Stage 5 | Complete — 2026-12-14 |
| 7 | End-to-end demonstrations, evaluation, and operating documentation | Stages 1–6 | Complete — 2026-12-14 |

## Stage 1 — Contracts, configuration, and project foundation

**Goal:** define ownership and inputs before connecting workflow, storage, and the model.

**Planned areas:** `pyproject.toml`, `.env.example`, `.gitignore`, `config.py`, `bootstrap.py`, graph/history/memory models, and prompt definitions.

- [x] Select compatible Python, LangGraph, PostgreSQL persistence, and DeepSeek client dependencies; record the supported versions.
- [x] Choose an initial DeepSeek model/mode based on current documentation and the capabilities to be checked in Stage 2. No embedding model is needed for this version.
- [x] Define validated settings for DeepSeek credentials/base URL/model, supported generation parameters, request timeouts, retry bounds, PostgreSQL, artifact paths, context budgets, and retention.
- [x] Define owner, project, conversation/thread, task, run, event, memory, artifact, and tool-operation identifiers. A new task and a resumed task must be distinguishable.
- [x] Define graph state: goal, constraints, hypotheses, findings, progress, messages, summary/coverage, evidence references, task identity, and prompt/model references.
- [x] Define original history events and their ordering/deduplication rules.
- [x] Define episode, fact, and procedure schemas with source references, verification status, versions, scope, and optional expiration.
- [x] Define a small set of structured lookup fields/tags, such as service, fact key, symptom, and error code; define the memory result limit and deterministic keyword-match ordering.
- [x] Define contracts for candidate-memory extraction and final incident reports, including invalid-output handling.
- [x] Define the initial prompt templates and minimal loader contract, including variable validation and template hashes.
- [x] Define the script's Python input data: request, conversation/task identities, and start-or-resume selection. Keep credentials external.
- [x] Create only the folders and packaging needed for the next stage; keep policies out of the runner script.

**Completion criteria:** the record contracts and dependency choices are documented; configuration can be validated without calling DeepSeek; original history, memory, and checkpoint ownership are unambiguous. No fabricated package or model capability is treated as verified.

**Evidence:** [Stage 1 contracts and decisions](stage-1-contracts.md), the offline validation script, and 30 passing unit tests. The PostgreSQL dependency group resolves in a dry-run; database behavior and live DeepSeek capability checks remain pending in their respective stages.

## Stage 2 — DeepSeek, Python runner, and incident example

**Goal:** run a small investigation with real diagnostics and a validated model interface before adding durable recovery.

**Planned areas:** `llm/`, `scripts/run_investigation.py`, `bootstrap.py`, `graph/`, `tools/diagnostics.py`, package scenario data, and initial prompt loading.

- [x] Implement the shared DeepSeek adapter using the maintained integration if it meets the selected model's requirements.
- [x] Load the baseline prompt definitions, validate variables, and capture their hashes and model settings for a run.
- [x] Verify supported instruction roles, one tool-call/result continuation, and application-schema validation of extracted memory candidates and reports.
- [x] Implement bounded retry/backoff for appropriate transient model-request errors; fail clearly on authentication or unsupported requests.
- [x] Handle invalid structured output without accepting it as trusted knowledge; bound any repair attempts.
- [x] Build the small API service with a controlled connection-exhaustion scenario, diagnostic evidence, and a healthy reference scenario.
- [x] Expose bounded read-only tools for logs, configuration, and connection diagnostics. Return source/artifact references with evidence.
- [x] Implement a thin Python runner that supplies request data, initializes dependencies, invokes the graph, and displays its outcome.
- [x] Keep initial execution state clearly temporary until Stage 3 provides persistent recovery.
- [x] Add deterministic response fixtures and mocked rate-limit/timeout/error cases.
- [x] Run live DeepSeek capability checks separately when credentials are configured; record the tested model/mode and results.

**Completion criteria:** the runner starts an investigation directly through Python; the example failure is reproducible; the selected DeepSeek model completes the required tool interaction and validated extraction. A successful diagnosis is supported by tool evidence rather than model assertion alone.

**Evidence:** [Stage 2 workflow and checks](stage-2-workflow.md). The service uses a bounded pool of real SQLite connections as a local stand-in; it is not a PostgreSQL-specific failure reproduction. Both live cases passed, separately from the deterministic fixtures. The Stage 2 temporary runtime remains for offline tests; Stage 3 adds persistent execution. Candidates remain unpromoted.

## Stage 3 — History, working state, checkpoints, and recovery

**Goal:** preserve what happened and continue interrupted execution safely.

**Planned areas:** `history/`, `storage/postgres.py`, `storage/checkpoints.py`, `storage/operations.py`, `storage/artifacts.py`, `migrations/`, `graph/`, and runner resume behavior.

- [x] Set up local PostgreSQL connections and application-owned schemas for history, operation records, artifact metadata, and initial run records.
- [x] Initialize the supported PostgreSQL checkpointer using its public setup and persistence APIs.
- [x] Persist original user messages, assistant messages, tool calls/results, and relevant task transitions with stable IDs.
- [x] Update structured working state through graph nodes so the checkpointer can persist it at supported boundaries.
- [x] Carry baseline prompt references and DeepSeek configuration in saved task state; exclude API keys.
- [x] Persist large evidence separately and keep stable references/content hashes in task state.
- [x] Add script-based start/resume selection using stable thread/task identities. Resume without appending the original request again.
- [x] Distinguish a new task in an existing conversation from an existing task being resumed; reset task-specific hypotheses appropriately.
- [x] Define how history and checkpoint writes are reconciled if only one succeeds. Do not assume the libraries share an application transaction.
- [x] Record tool-operation intent/status and use idempotency support where available; reconcile an uncertain outcome before retrying.
- [x] Verify supported graph interruption/resume behavior and specify how incompatible graph-state changes will be handled.
- [x] Exercise interruption after a recorded tool result and verify recovery without repeating completed work.
- [x] Exercise a synthetic ambiguous-operation case using a controlled test double; do not add production mutation just to test recovery.

**Completion criteria:** a stopped task resumes from durable state; request history is not duplicated; evidence references resolve; uncertain external work is reconciled rather than blindly retried. Checkpoints are owned by LangGraph, not duplicated in a custom snapshot system.

**Evidence:** [Stage 3 persistence and recovery](stage-3-persistence.md), 16 real PostgreSQL cases, and a live two-process DeepSeek recovery check. Candidates are durable task outputs but not promoted/retrievable long-term Store records.

## Stage 4 — Long-term memory lifecycle

**Goal:** save useful experiences and knowledge with provenance, then retrieve them across tasks using structured filters and keywords.

**Planned areas:** `memory/`, `storage/memory_store.py`, and memory-extraction prompts.

- [x] Initialize a PostgreSQL-backed LangGraph Store through supported APIs and define owner/project/type namespaces.
- [x] Implement application operations to save episodes, facts, and procedures, plus retrieve, supersede, expire, and delete records.
- [x] Trigger candidate extraction at useful milestones and task completion, tracking processed source events for retry safety.
- [x] Save episodic situations, attempted actions, unsuccessful attempts, outcomes, and verification evidence.
- [x] Save explicit user preferences and verified project facts with their correct scope; distinguish user claims from independently observed facts.
- [x] Promote procedures only when validated, retaining applicability conditions and supporting experience references.
- [x] Validate schema, source existence, scope, duplicates, and contradictions before accepting records.
- [x] Version changed facts and procedures and link superseded records; exclude expired/superseded records from ordinary retrieval.
- [x] Filter records by owner/project, memory type, and eligible status before matching; exclude expired/superseded records.
- [x] Retrieve semantic facts by structured keys such as service/configuration name; match episodes and procedures by fields/tags and basic keywords.
- [x] Use simple deterministic match ordering, verification status, and a documented recency tie-breaker; cap returned records without adding an LLM reranker.
- [x] Keep retrieval in the existing memory interface/Store adapter. Use supported metadata operations and basic scoped keyword matching; do not enable vector search or add a search service.
- [x] Return an empty result when no relevant record matches; do not pad context with unrelated memories.
- [x] Configure retention and deletion handling for memories and derived records; avoid introducing credentials or secrets into stored content.
- [x] Verify that a second conversation can recall a relevant incident without inheriting the first task's working state.
- [x] Verify conflicting facts, repeated extraction, deletion/expiration, and cross-project isolation.
- [x] Verify structured fact lookup, known episode/procedure keyword matches, irrelevant records, empty results, and the configured result cap on a small fixture dataset.

**Completion criteria:** all three long-term memory categories have real evidence-linked records, writes are idempotent, and a new conversation retrieves applicable knowledge within scope using only filters/keywords. Empty/irrelevant results are handled correctly. A summary or model confidence is not accepted as independent verification. No embeddings or document-RAG subsystem are needed to complete the stage.

## Stage 5 — Context assembly and conversation summaries

**Goal:** supply the next LLM call with relevant, bounded context while retaining complete original history.

**Planned areas:** `context/`, summarization/retrieval graph nodes, and `conversation_summary.yaml`.

- [x] Define a context contract covering instructions, current request, recent conversation, summary, working state, selected memory records, tool/artifact evidence, tool definitions, and output requirements.
- [x] Configure total input/output/reserve budgets, bounded memory selection, summary/artifact limits, and an explicit failure when required context cannot fit.
- [x] Validate DeepSeek token estimation against observed usage and define a conservative overflow fallback.
- [x] Include the small result set from simple memory lookup; preserve source attribution and verification status. Restore current working state and summary directly from LangGraph.
- [x] Include selected diagnostic tool results or excerpts from artifacts already referenced by the task. Do not build document ingestion, chunking, or corpus search.
- [x] Use current authoritative evidence to resolve stale memories rather than treating past incidents as proof of the present cause.
- [x] Add a summarization node triggered by token usage. Summarize the previous summary plus only the newly covered older messages.
- [x] Persist summary text, source-event coverage, and summarization prompt reference in graph state.
- [x] Remove compacted messages only from active context using supported graph updates; leave original history intact.
- [x] Preserve explicit constraints, unresolved questions, key evidence references, and complete tool-call/result pairs.
- [x] Separate supporting data from privileged instructions; prevent memory/artifact content from changing system-level rules.
- [x] Record selected context IDs/revisions for each call and omit runtime bookkeeping that is irrelevant to the LLM.
- [x] Verify long-conversation continuity, budget overflow, irrelevant retrieval, stale facts, and summary coverage after resume.

**Completion criteria:** a long investigation fits the configured context budget without losing critical constraints; original messages remain searchable; only relevant permitted memory and current evidence enter the LLM input. Conversation compaction and long-term extraction remain separate operations. There is no separate document-RAG stage.

## Stage 6 — Prompt releases and execution traceability

**Goal:** turn the baseline prompt loading into explicit release management and preserve the settings used by running tasks.

**Planned areas:** repository `prompts/`, package `prompts/`, `data/prompt_releases/`, `observability/runs.py`, and graph state references.

- [x] Complete separate templates for agent instructions, summarization, memory extraction, and reporting. Keep memory validation deterministic unless an evaluation justifies an additional model step.
- [x] Assign names and human-readable versions; validate required variables and output contracts.
- [x] Define immutable release manifests referencing exact template revisions and content hashes; use local Git or packaged immutable artifacts.
- [x] Retain resolved release bundles so saved task references remain usable after source prompts change.
- [x] Resolve the task's pinned prompt bundle and DeepSeek model/mode/settings on every resume, rather than silently loading the newest configuration.
- [x] Define explicit migration behavior when a saved release or model configuration is unavailable or incompatible; fail clearly rather than silently substituting it.
- [x] Record prompt/model release, workflow/tool-schema versions, context revisions, token usage, and outcome for each call.
- [x] Apply redaction and retention to rendered prompts and responses; keep credentials out of trace records.
- [x] Compare a prompt change against representative investigations and summary/memory cases before selecting a new release.
- [x] Verify that old tasks retain their release/configuration while new tasks can select the newer one.
- [x] Document that provider aliases and generation behavior can change, so traceability is not a guarantee of identical output replay.

**Completion criteria:** an investigation can be traced to exact prompt content and selected context; an interrupted task resumes with its recorded release after a new release is added; rollback can select a retained earlier release.

## Stage 7 — Demonstration, evaluation, and operating notes

**Goal:** demonstrate the complete pipeline and document measured behavior and limits.

**Planned areas:** `tests/integration/`, `tests/evaluation/`, `tests/fixtures/`, root/service READMEs, and final documentation updates.

- [x] Demonstrate a first incident: request history, evidence collection, working state, report, and accepted memory records.
- [x] Demonstrate interruption and script-driven resume using the same saved task identity.
- [x] Demonstrate a similar incident in a new conversation using retrieved episodes and procedures.
- [x] Demonstrate that all memory types work with simple retrieval and no embedding/vector-search dependency. Record keyword misses as limitations rather than automatically expanding scope.
- [x] Demonstrate a new task in an existing conversation with appropriate task-state reset.
- [x] Demonstrate a changed configuration superseding a stale fact.
- [x] Demonstrate compaction of a long conversation without losing constraints or breaking tool interactions.
- [x] Demonstrate isolation between owners/projects and exclusion of expired/superseded memories.
- [x] Demonstrate a prompt/model configuration update while an older task remains resumable.
- [x] Compare matched tasks with and without memory using correctness, evidence quality, repeated unsuccessful actions, latency, and token cost.
- [x] Choose and document measurable acceptance thresholds before evaluating the final demonstration; do not invent improvement claims.
- [x] Document environment setup, direct Python execution, request/identity selection, resume steps, and expected artifacts.
- [x] Document database initialization, supported schema upgrades, retention/deletion, backups for durable records/artifacts/releases, and troubleshooting.
- [x] Record exact checks performed, their results, and remaining limitations; keep mocked checks separate from live DeepSeek results.
- [x] Update this checklist and related documents to distinguish implemented behavior from future work.

**Completion criteria:** another developer can follow the documentation to reproduce all three primary scenarios—first incident, interrupted/resumed incident, and later incident with memory—and assess the recorded evaluation results.

**Completion evidence for Stages 4–7:** [implementation details](stages-4-7.md), [measured evaluation](evaluation-results.md), [operations](operations.md), 89 regression tests, and the separate live recall/summary/recovery checks. The promotion domain and compaction boundaries are explicit; no vector or document-RAG scope was added.

## Outside the first version

These are possible future changes, not scheduled tasks or completion requirements:

- Document RAG: consider ingestion/chunking and document search only if the user later requests searching a substantial reference collection.
- Embeddings, pgvector, or advanced reranking: consider only after simple retrieval demonstrably misses important memories; choose any embedding model separately at that time.
- Multiple DeepSeek models, background consolidation, and a hosted prompt platform: consider only if evaluation or operating needs justify them.
- An assistant web interface, remote artifact storage, GitHub collaboration, or MemGPT/Letta: consider only when new requirements justify expanding the project.

## Implementation evidence log

### 2026-12-14 — Stage 1 complete

- Added packaging, `.env.example`, ignore rules, validated configuration, identity/start-resume inputs, history/memory/report/graph-state contracts, four baseline YAML prompts, strict prompt loading, and offline bootstrap/validation.
- Checked current public DeepSeek documentation and selected `deepseek-flash` with thinking disabled. No model request was made; actual tool/schema capabilities remain Stage 2 work.
- Created a local `.venv` using existing system packages and successfully installed this project editably with `--no-deps --no-build-isolation`. No global packages were changed.
- The first editable build hit a sandbox temporary-path error. Repeating it with workspace-local temporary storage succeeded; this was a local build-environment issue.
- The optional PostgreSQL group passed pip dependency resolution with `--dry-run`; saver/psycopg packages were not installed and no database was contacted.
- `.venv/Scripts/python.exe scripts/setup/validate_foundation.py` succeeded, reporting the model configuration and four versioned prompt hashes without requiring secrets.
- `.venv/Scripts/python.exe -m pytest` passed all 30 offline tests. These verify the contract boundaries listed in the Stage 1 decisions document, not live model or database behavior.
- Added setup guidance and documented selected versions, lifecycle/identity rules, lookup ordering, default budgets/retention values, and remaining validation boundaries.

### 2026-12-14 — Stage 2 complete

- Added the maintained DeepSeek adapter, explicit thinking configuration, bounded request retries/backoff, sanitized errors, and bounded schema/evidence repair.
- Added a compiled LangGraph investigation loop, required diagnostic coverage, tool-call limits, temporary ordered events, model/prompt references, and separate report/extraction steps.
- Added the Python runner and a loopback HTTP checkout service using real in-memory SQLite connections. Leaky warm-up exhausts two connections and returns POOL_TIMEOUT; the healthy reference returns connections normally.
- Added fixed read-only configuration/connection/log tools with argument and response-size bounds. Investigation did not change service counters or configuration in integration tests.
- `.venv/Scripts/python.exe -m pytest` passed 49 tests: 30 Stage 1 cases and 19 additional adapter/workflow cases. All tests are deterministic and make no DeepSeek requests.
- Ran the live leaky investigation with `deepseek-flash`, thinking disabled: all three diagnostics used, valid report and candidate extraction returned, 5 model calls, and no false repair claim.
- Ran the live healthy reference with the final task-constraint message format: all three diagnostics used, zero timeouts and no active connections recognized, valid report/extraction, 4 model calls with one request attempt each. The model stated that the reported fault was not reproduced.
- Live calls used only synthetic data and the already-configured API key, which was not printed. No PostgreSQL instance or production service was contacted.
- Package version is now 0.2.0; the investigation prompt is version 0.2.0. Added the service README and Stage 2 workflow documentation.

### 2026-12-14 — Stage 3 complete

- Installed the selected saver/psycopg packages into the project virtual environment. Started the dedicated PostgreSQL 17 Docker container on loopback port 15432 with a persistent project volume. Added its local development URL to ignored `.env`; the existing API key remains external.
- Added checksum-tracked application migrations, scoped append-only history, initial task/run records, conversation locks, and the official PostgreSQL saver with an explicit serializer allowlist and synchronous checkpoint durability.
- Added stable tool intents, completed-result reuse, and uncertain-action reconciliation. Unknown mutating outcomes stop; only declared read-only operations may be resampled after recording that decision.
- Added content-addressed artifact files, scoped metadata, bounded excerpts, and integrity checks before resume. No custom checkpoint table or manual edits of saver tables were introduced.
- Added per-task prompt source/hash snapshots, non-secret model/configuration, constraints, logical target, and workflow version. Resume supplies current credentials separately.
- Added start/resume Python settings, latest/per-task receipts, saved scenario restoration, new-task state resets, and history-only recovery when no initial checkpoint exists.
- The full suite passed 65 tests: 49 deterministic cases plus 16 real PostgreSQL cases. Coverage includes cross-process resume, a failure between durable tool results and checkpoint, and a controlled uncertain external action.
- A separate live `deepseek-flash` run paused after one model call and all three diagnostics, then completed in a new process with three calls. Database checks confirmed one original request, one operation per diagnostic, and attempt statuses `waiting` then `completed`.
- Package version is 0.3.0. Setup, recovery behavior, and limitations are documented in the Stage 3 guide. Long-term Store writes/promotion remain Stage 4 work.

### 2026-12-14 — Stages 4–7 complete

- Added the official PostgreSQL Store without an index, scoped memory APIs, deterministic evidence promotion, candidate isolation, semantic supersession, observation freshness, explicit preferences, expiry/deletion, and durable Store-write intents.
- Added context assembly with untrusted supporting data, optional-memory budgeting, current-evidence precedence, completed-conversation summaries with event coverage, and bounded JSON regeneration. Requests, constraints, and tool pairs are preserved.
- Added immutable local prompt manifests/bundles, release selection/rollback, model/release pinning, and per-call normalized redacted traces with schema hashes, memory revisions, source attribution, usage, latency, and validation outcome.
- Added scoped retention preview/application, source-protected history, explicit completed-thread purge, and operating documentation for database setup, migrations, backups, restore, and recovery.
- The final full regression suite passed 89 tests in 88.93 seconds, including the lifecycle and trace-attribution refinements. Installed and source package versions both match 0.7.0; offline foundation validation and all 13 Markdown documents' local links/fences passed checks.
- The eight-case fixture evaluation passed both the retained baseline and new prompt release. Matched memory use changed calls and diagnostic reads by zero while increasing input size. Results are recorded without claiming an efficiency gain.
- Live DeepSeek completed a first incident, recalled memories in a new conversation, and completed a healthy follow-up with summary coverage. The healthy case rejected self-promoted candidates, hit the guard on an oversized repair draft, then resumed after bounded regeneration was fixed. Completed diagnostics and summaries were reused.
- Selected evaluated prompt release `r_2a927c954e86a11219f14eaa` locally; package is 0.7.0 and new workflow is 4.0.0. Legacy workflow-3 tasks retain their recovery path.
- Added Stages 4–7, evaluation-results, and operations guides. All implementation checklists are complete; the existing out-of-scope list remains optional future work.

### 2026-12-14 — Clearer folder names and starting point

- Renamed root `examples/incident_service/` to `incident_service/` and package `demo/` to `investigation/`.
- Updated service/runner names, imports, scenario paths, subprocess tests, and documentation. Prompt releases and persisted scope/target identifiers remain intact so saved tasks and memories stay reachable.
- Documented `scripts/run_investigation.py` as the normal entry point; it manages the local incident service automatically. The standalone service launcher is for inspecting the checkout service separately.
- Verification after renaming: all 89 tests passed in 75.25 seconds with PostgreSQL enabled, including cross-process recovery. Script imports, package discovery, both scenario files, and all 13 Markdown documents' links/fences also passed checks. No live model request was needed for this refactor.

### 2026-12-14 — Bundled scenario data and one entry point

- Moved both fixed JSON scenarios to `src/context_engineering/data/incident_scenarios/`. Source data ships in the Python package; root `data/` remains generated output.
- Replaced source-tree scenario paths with `SCENARIO="leaky"` or `"healthy"` and package-resource loading. Existing receipts still supply their saved scenario on resume.
- Removed the standalone service launcher and root service folder. Service documentation now lives in `docs/incident-service.md`; `scripts/run_investigation.py` remains the entry point.
- Declared JSON package data and anchored the runtime ignore rule to `/data/`. Verified both JSON files inside the built wheel, loaded them directly from that wheel, and checked loading from a different working directory. Script imports and all 13 Markdown documents' links/fences passed checks.
- Final regression: all 89 tests passed in 83.72 seconds with PostgreSQL enabled, including receipt-based scenario restoration and cross-process recovery. No live model calls were made for this change.
