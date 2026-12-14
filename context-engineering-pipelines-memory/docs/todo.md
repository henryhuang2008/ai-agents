# Implementation TODO and detailed stages

Date: 2026-12-09 (Asia/Shanghai).

Status: planning complete for the current documentation request; all implementation stages below are pending. This checklist does not indicate that application code, dependencies, a database, or runtime folders already exist.

References: [implementation plan](implementation-plan.md), [project structure](project-structure.md), [conversation notes](conversation-notes.md), and [conversation transcript](conversation-transcript.md).

## Fixed direction

- DeepSeek supplies LLM calls; the exact model/mode remains to be selected and checked.
- Python scripts start and resume investigations. The entry point is `scripts/run_investigation.py`; no argument parser or installed console command is required.
- A custom LangGraph graph owns workflow execution and structured working state.
- PostgreSQL supports original history, long-term memory, and LangGraph persistence, with separate ownership boundaries.
- LangGraph's supported checkpointer handles recovery; do not build a second checkpoint engine.
- Original history remains separate from summarized model context.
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
| 1 | Contracts, configuration, and minimal project foundation | Current planning documents | Pending |
| 2 | DeepSeek integration, Python runner, and reproducible incident service | Stage 1 | Pending |
| 3 | Durable history, working state, checkpoints, and recovery | Stages 1–2 | Pending |
| 4 | Episodic, semantic, and procedural memory lifecycle | Stage 3 | Pending |
| 5 | Context assembly, retrieval integration, and conversation summarization | Stages 3–4 | Pending |
| 6 | Prompt releases, model pinning, and execution traceability | Basic prompt/model records from Stages 1–3; full context pipeline from Stage 5 | Pending |
| 7 | End-to-end demonstrations, evaluation, and operating documentation | Stages 1–6 | Pending |

## Stage 1 — Contracts, configuration, and project foundation

**Goal:** define ownership and inputs before connecting workflow, storage, and the model.

**Planned areas:** `pyproject.toml`, `.env.example`, `.gitignore`, `config.py`, `bootstrap.py`, graph/history/memory models, and prompt definitions.

- [ ] Select compatible Python, LangGraph, PostgreSQL persistence, and DeepSeek client dependencies; record the supported versions.
- [ ] Choose an initial DeepSeek model/mode based on current documentation and the capabilities to be checked in Stage 2. Do not assume an embedding endpoint is included.
- [ ] Define validated settings for DeepSeek credentials/base URL/model, supported generation parameters, request timeouts, retry bounds, PostgreSQL, artifact paths, context budgets, and retention.
- [ ] Define owner, project, conversation/thread, task, run, event, memory, artifact, and tool-operation identifiers. A new task and a resumed task must be distinguishable.
- [ ] Define graph state: goal, constraints, hypotheses, findings, progress, messages, summary/coverage, evidence references, task identity, and prompt/model references.
- [ ] Define original history events and their ordering/deduplication rules.
- [ ] Define episode, fact, and procedure schemas with source references, verification status, versions, scope, and optional expiration.
- [ ] Define contracts for candidate-memory extraction and final incident reports, including invalid-output handling.
- [ ] Define the initial prompt templates and minimal loader contract, including variable validation and template hashes.
- [ ] Define the script's Python input data: request, conversation/task identities, and start-or-resume selection. Keep credentials external.
- [ ] Create only the folders and packaging needed for the next stage; keep policies out of the runner script.

**Completion criteria:** the record contracts and dependency choices are documented; configuration can be validated without calling DeepSeek; original history, memory, and checkpoint ownership are unambiguous. No fabricated package or model capability is treated as verified.

## Stage 2 — DeepSeek, Python runner, and incident example

**Goal:** run a small investigation with real diagnostics and a validated model interface before adding durable recovery.

**Planned areas:** `llm/`, `scripts/run_investigation.py`, `bootstrap.py`, `graph/`, `tools/diagnostics.py`, `examples/incident_service/`, and initial prompt loading.

- [ ] Implement the shared DeepSeek adapter using the maintained integration if it meets the selected model's requirements.
- [ ] Load the baseline prompt definitions, validate variables, and capture their hashes and model settings for a run.
- [ ] Verify supported instruction roles, one tool-call/result continuation, and application-schema validation of extracted memory candidates and reports.
- [ ] Implement bounded retry/backoff for appropriate transient model-request errors; fail clearly on authentication or unsupported requests.
- [ ] Handle invalid structured output without accepting it as trusted knowledge; bound any repair attempts.
- [ ] Build the small API service with a controlled connection-exhaustion scenario, diagnostic evidence, and a healthy reference scenario.
- [ ] Expose bounded read-only tools for logs, configuration, and connection diagnostics. Return source/artifact references with evidence.
- [ ] Implement a thin Python runner that supplies request data, initializes dependencies, invokes the graph, and displays its outcome.
- [ ] Keep initial execution state clearly temporary until Stage 3 provides persistent recovery.
- [ ] Add deterministic response fixtures and mocked rate-limit/timeout/error cases.
- [ ] Run live DeepSeek capability checks separately when credentials are configured; record the tested model/mode and results.

**Completion criteria:** the runner starts an investigation directly through Python; the example failure is reproducible; the selected DeepSeek model completes the required tool interaction and validated extraction. A successful diagnosis is supported by tool evidence rather than model assertion alone.

## Stage 3 — History, working state, checkpoints, and recovery

**Goal:** preserve what happened and continue interrupted execution safely.

**Planned areas:** `history/`, `storage/postgres.py`, `storage/checkpoints.py`, `storage/operations.py`, `storage/artifacts.py`, `migrations/`, `graph/`, and runner resume behavior.

- [ ] Set up local PostgreSQL connections and application-owned schemas for history, operation records, artifact metadata, and initial run records.
- [ ] Initialize the supported PostgreSQL checkpointer using its public setup and persistence APIs.
- [ ] Persist original user messages, assistant messages, tool calls/results, and relevant task transitions with stable IDs.
- [ ] Update structured working state through graph nodes so the checkpointer can persist it at supported boundaries.
- [ ] Carry baseline prompt references and DeepSeek configuration in saved task state; exclude API keys.
- [ ] Persist large evidence separately and keep stable references/content hashes in task state.
- [ ] Add script-based start/resume selection using stable thread/task identities. Resume without appending the original request again.
- [ ] Distinguish a new task in an existing conversation from an existing task being resumed; reset task-specific hypotheses appropriately.
- [ ] Define how history and checkpoint writes are reconciled if only one succeeds. Do not assume the libraries share an application transaction.
- [ ] Record tool-operation intent/status and use idempotency support where available; reconcile an uncertain outcome before retrying.
- [ ] Verify supported graph interruption/resume behavior and specify how incompatible graph-state changes will be handled.
- [ ] Exercise interruption after a recorded tool result and verify recovery without repeating completed work.
- [ ] Exercise a synthetic ambiguous-operation case using a controlled test double; do not add production mutation just to test recovery.

**Completion criteria:** a stopped task resumes from durable state; request history is not duplicated; evidence references resolve; uncertain external work is reconciled rather than blindly retried. Checkpoints are owned by LangGraph, not duplicated in a custom snapshot system.

## Stage 4 — Long-term memory lifecycle

**Goal:** save useful experiences and knowledge with provenance and retrieve them across tasks.

**Planned areas:** `memory/`, `storage/memory_store.py`, and memory-extraction prompts.

- [ ] Initialize a PostgreSQL-backed LangGraph Store through supported APIs and define owner/project/type namespaces.
- [ ] Implement application operations to save episodes, facts, and procedures, plus retrieve, supersede, expire, and delete records.
- [ ] Trigger candidate extraction at useful milestones and task completion, tracking processed source events for retry safety.
- [ ] Save episodic situations, attempted actions, unsuccessful attempts, outcomes, and verification evidence.
- [ ] Save explicit user preferences and verified project facts with their correct scope; distinguish user claims from independently observed facts.
- [ ] Promote procedures only when validated, retaining applicability conditions and supporting experience references.
- [ ] Validate schema, source existence, scope, duplicates, and contradictions before accepting records.
- [ ] Version changed facts and procedures and link superseded records; exclude expired/superseded records from ordinary retrieval.
- [ ] Implement metadata-filtered and keyword retrieval first. Enforce scope before ranking and cap returned items.
- [ ] Configure retention and deletion handling for memories and derived records; avoid introducing credentials or secrets into stored content.
- [ ] Verify that a second conversation can recall a relevant incident without inheriting the first task's working state.
- [ ] Verify conflicting facts, repeated extraction, deletion/expiration, and cross-project isolation.

**Completion criteria:** all three long-term memory categories have real evidence-linked records, writes are idempotent, and a new conversation retrieves applicable knowledge within scope. A summary or model confidence is not accepted as independent verification.

## Stage 5 — Context assembly and conversation summaries

**Goal:** supply the next LLM call with relevant, bounded context while retaining complete original history.

**Planned areas:** `context/`, summarization/retrieval graph nodes, and `conversation_summary.yaml`.

- [ ] Define a context contract covering instructions, current request, recent conversation, summary, working state, memories, documents, evidence, tool definitions, and output requirements.
- [ ] Allocate a configurable budget for each component with capacity reserved for output/tool interactions and model-specific reasoning requirements where applicable.
- [ ] Validate DeepSeek token estimation against observed usage and define a conservative overflow fallback.
- [ ] Integrate scoped memory retrieval and applicable diagnostic documents; preserve source attribution and verification status.
- [ ] Use current authoritative evidence to resolve stale memories rather than treating past incidents as proof of the present cause.
- [ ] Add a summarization node triggered by token usage. Summarize the previous summary plus only the newly covered older messages.
- [ ] Persist summary text, source-event coverage, and summarization prompt reference in graph state.
- [ ] Remove compacted messages only from active context using supported graph updates; leave original history intact.
- [ ] Preserve explicit constraints, unresolved questions, key evidence references, and complete tool-call/result pairs.
- [ ] Separate retrieved data from privileged instructions; prevent document/memory content from changing system-level rules.
- [ ] Record selected context IDs/revisions for each call and omit runtime bookkeeping that is irrelevant to the LLM.
- [ ] Verify long-conversation continuity, budget overflow, irrelevant retrieval, stale facts, and summary coverage after resume.

**Completion criteria:** a long investigation fits the configured context budget without losing critical constraints; original messages remain searchable; only relevant permitted memory enters the LLM input. Conversation compaction and long-term extraction remain separate operations.

## Stage 6 — Prompt releases and execution traceability

**Goal:** turn the baseline prompt loading into explicit release management and preserve the settings used by running tasks.

**Planned areas:** repository `prompts/`, package `prompts/`, `data/prompt_releases/`, `observability/runs.py`, and graph state references.

- [ ] Complete separate templates for agent instructions, summarization, memory extraction, and reporting. Keep memory validation deterministic unless an evaluation justifies an additional model step.
- [ ] Assign names and human-readable versions; validate required variables and output contracts.
- [ ] Define immutable release manifests referencing exact template revisions and content hashes; use local Git or packaged immutable artifacts.
- [ ] Retain resolved release bundles so saved task references remain usable after source prompts change.
- [ ] Resolve the task's pinned prompt bundle and DeepSeek model/mode/settings on every resume, rather than silently loading the newest configuration.
- [ ] Define explicit migration behavior when a saved release or model configuration is unavailable or incompatible; fail clearly rather than silently substituting it.
- [ ] Record prompt/model release, workflow/tool-schema versions, context revisions, token usage, and outcome for each call.
- [ ] Apply redaction and retention to rendered prompts and responses; keep credentials out of trace records.
- [ ] Compare a prompt change against representative investigations and summary/memory cases before selecting a new release.
- [ ] Verify that old tasks retain their release/configuration while new tasks can select the newer one.
- [ ] Document that provider aliases and generation behavior can change, so traceability is not a guarantee of identical output replay.

**Completion criteria:** an investigation can be traced to exact prompt content and selected context; an interrupted task resumes with its recorded release after a new release is added; rollback can select a retained earlier release.

## Stage 7 — Demonstration, evaluation, and operating notes

**Goal:** demonstrate the complete pipeline and document measured behavior and limits.

**Planned areas:** `tests/integration/`, `tests/evaluation/`, `tests/fixtures/`, root/example READMEs, and final documentation updates.

- [ ] Demonstrate a first incident: request history, evidence collection, working state, report, and accepted memory records.
- [ ] Demonstrate interruption and script-driven resume using the same saved task identity.
- [ ] Demonstrate a similar incident in a new conversation using retrieved episodes and procedures.
- [ ] Demonstrate a new task in an existing conversation with appropriate task-state reset.
- [ ] Demonstrate a changed configuration superseding a stale fact.
- [ ] Demonstrate compaction of a long conversation without losing constraints or breaking tool interactions.
- [ ] Demonstrate isolation between owners/projects and exclusion of expired/superseded memories.
- [ ] Demonstrate a prompt/model configuration update while an older task remains resumable.
- [ ] Compare matched tasks with and without memory using correctness, evidence quality, repeated unsuccessful actions, latency, and token cost.
- [ ] Choose and document measurable acceptance thresholds before evaluating the final demonstration; do not invent improvement claims.
- [ ] Document environment setup, direct Python execution, request/identity selection, resume steps, and expected artifacts.
- [ ] Document database initialization, supported schema upgrades, retention/deletion, backups for durable records/artifacts/releases, and troubleshooting.
- [ ] Record exact checks performed, their results, and remaining limitations; keep mocked checks separate from live DeepSeek results.
- [ ] Update this checklist and related documents to distinguish implemented behavior from future work.

**Completion criteria:** another developer can follow the documentation to reproduce all three primary scenarios—first incident, interrupted/resumed incident, and later incident with memory—and assess the recorded evaluation results.

## Deferred work

These are not prerequisites for the first working version:

- [ ] Add pgvector only if baseline retrieval evaluation shows a need; select and validate an embedding model separately.
- [ ] Add distinct DeepSeek model configurations per workflow step only when evaluation supports the tradeoff.
- [ ] Consider background memory consolidation or a hosted prompt platform only if the simple lifecycle becomes insufficient.
- [ ] Consider an assistant web interface, remote artifact storage, or GitHub collaboration when requested.
- [ ] Reconsider MemGPT/Letta only if explicit agent-managed memory requirements justify another service.

## Implementation evidence log

No implementation evidence has been recorded yet. During future work, append a dated entry for each completed stage with deliverables, verification results, and unresolved issues. Creating these planning documents does not complete an implementation stage.
