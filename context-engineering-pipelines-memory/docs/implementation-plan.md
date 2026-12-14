# Context engineering and memory: implementation plan

Status: all seven stages are implemented and verified for the local prototype.

Date: 2026-12-09 (Asia/Shanghai).

Updated: 2026-12-14 (Asia/Shanghai). Stages 4–7 completed; filter/keyword retrieval retained.

This plan consolidates the conversation recorded in [conversation-transcript.md](conversation-transcript.md). Decisions and clarifications are summarized in [conversation-notes.md](conversation-notes.md).

The implemented layout is documented in [project-structure.md](project-structure.md). All memory types, scoped Store retrieval, rolling summaries, prompt releases, per-call traces, and the evaluation harness now run on top of the Stage 3 persistence/recovery foundation.

Detailed stage tasks, dependencies, and completion criteria are tracked in [todo.md](todo.md).

## 1. Goal and scope

Build a runnable incident investigation assistant that demonstrates conversation history, short-term working memory, long-term memory, resumable execution, context assembly, and versioned prompts.

The example service uses real in-memory SQLite connections to model pool exhaustion. PostgreSQL separately stores workflow history, checkpoints, scoped knowledge, and metadata. The assistant investigates local evidence, resumes across process restarts, and retrieves relevant knowledge in later conversations.

This is a new demonstration project, not a claimed production deployment. No production environment or private incident data is required.

Stage 1 provides contracts and configuration; Stage 2 adds the live investigation; Stage 3 adds durable history/checkpoints, artifacts, task configuration snapshots, and recovery. See [Stage 1 contracts](stage-1-contracts.md), [Stage 2 workflow](stage-2-workflow.md), and [Stage 3 persistence](stage-3-persistence.md). Stages 4–7 add searchable long-term memory, bounded context/summaries, immutable prompt releases, local traces, and evaluation. See [the completed implementation](stages-4-7.md), [measured results](evaluation-results.md), and [operations](operations.md). Git initialization and remote publishing are optional and were not performed.

The assistant runs through `scripts/run_investigation.py` with editable Python settings for start/resume and an optional tools-batch pause. It records a session receipt, restores saved identities/scenario on resume, and does not resubmit the original request. No argument parser or installed console command is required. Credentials and deployment settings remain external configuration.

Keep every planned memory type, but use simple memory retrieval: scoped PostgreSQL records, structured fields, and keyword matching. The first version does not include a separate document-RAG system, document ingestion/chunking, embeddings, pgvector, or model-based reranking. Reading a known log/artifact by reference remains part of the diagnostic tools, not a document-search subsystem.

## 2. Architecture decisions

| Area | Planned choice | Reason |
| --- | --- | --- |
| Language | Python | Suitable for LangGraph workflows and service tooling |
| Execution entry point | Direct Python runner script: `scripts/run_investigation.py` | Exercise new and resumed investigations through a script, with reusable behavior in application modules |
| LLM provider | DeepSeek | User-selected provider for investigation, summarization, memory extraction, and reporting |
| LLM integration | A shared DeepSeek client adapter compatible with LangGraph/LangChain | Centralize model configuration, request handling, and response normalization |
| Workflow | Custom LangGraph graph | Explicit investigation steps and task state |
| Execution recovery | PostgreSQL-backed LangGraph checkpointer | Reuse checkpoint machinery rather than build a second checkpoint system |
| Durable storage | One PostgreSQL database with separate logical responsibilities | Keep operations simple while distinguishing history, memory, and recovery |
| Long-term memory access | LangGraph Store backed by PostgreSQL, behind an application memory interface | Reuse storage operations while owning extraction, validation, scope, and lifecycle rules |
| Original conversation | Application-owned append-only message/event history | Preserve the original record independently of context compaction |
| Conversation compaction | A summarization node in the custom graph | Save a compact summary in graph state before building LLM context |
| Prompt management | Local prompt files, local Git, immutable release references | Version instructions and support reproducible task execution |
| Memory retrieval | Project/type/status filters plus basic keyword matching over stored memory records | Retrieve useful facts, episodes, and procedures without a vector index or a document-RAG subsystem |
| Large artifacts | Local files initially, referenced by stable IDs and content hashes | Avoid embedding full logs and reports into every checkpoint or prompt |

MemGPT/Letta, Redis, a hosted prompt platform, and GitHub are not required for the first version. LangGraph supplies execution and persistence primitives; the application still decides what to remember and retrieve.

### DeepSeek integration plan

DeepSeek is the selected LLM provider. The configured `deepseek-flash` model with thinking disabled passed separate Stage 2 live leaky/healthy checks: tool calls, continuation, validated JSON reports, and candidate extraction. Other models/modes remain configurable but require their own checks. Keep this single configuration across the LLM-powered steps; introduce different per-step models only if evaluation justifies them.

- Configure the API key, base URL, model identifier, supported generation settings, request timeout, retry limit, and token budgets outside prompt files. Use environment variables such as `DEEPSEEK_API_KEY`, `DEEPSEEK_BASE_URL`, and `DEEPSEEK_MODEL`. Do not store credentials in prompts, memories, checkpoints, or execution logs.
- Evaluate the maintained LangChain DeepSeek integration against the chosen package/model versions. If it does not cover the required API features, use a small adapter over DeepSeek's supported API interface. API compatibility does not imply identical support for every provider-specific feature.
- Verify instruction roles, tool calling, tool-result continuation, and structured-output behavior for the selected model/mode. Validate memory-extraction and report outputs against application schemas; reject invalid memory writes and use bounded repair attempts where appropriate.
- Configure input/output budgets from the selected model's documented limits. Validate token estimation against observed usage; do not assume another provider's tokenizer is exact for DeepSeek. Account for any model-specific reasoning/output budget rules.
- Handle authentication errors, rate limits, timeouts, and transient server errors explicitly. Retry only appropriate failures with bounded backoff; keep LLM-request retries separate from retries of external tool actions.
- Record provider, model identifier, selected mode, and relevant settings with each run. Pin this configuration alongside the prompt release in task state so an existing task does not silently adopt a new model configuration on resume. Provider model aliases may change, so this does not guarantee identical outputs over time.

Using DeepSeek does not change ownership of history, long-term memory, or checkpoints: these remain in application-managed storage and LangGraph persistence. Only the selected context is sent to the LLM API. The initial retrieval path does not require embeddings or another model/provider.

## 3. Storage boundaries and memory types

Episodic, semantic, and procedural memories are all forms of long-term memory. Working memory and a conversation summary are task/thread state. A checkpoint is a recovery mechanism, not another knowledge category.

| Record | Contents | Write policy | Read policy |
| --- | --- | --- | --- |
| Conversation history | Original user messages, assistant messages, tool calls and results, relevant task events | Append as events occur; stable event IDs prevent duplicate writes on retry | Recent messages for context; original records for search, inspection, and rebuilding summaries |
| Working memory | Goal, constraints, hypotheses, findings, completed and pending steps, evidence references | Graph nodes update structured state after meaningful changes | Restore for the current thread; select useful fields for each LLM call |
| Conversation summary | Older discussion, decisions, constraints, open questions, evidence references, covered event range | Update when conversation size reaches a configured token threshold | Include for thread continuity when relevant |
| Episodic memory | Incident situation, actions, unsuccessful attempts, verified outcome, supporting evidence | Create at useful milestones and completion | Retrieve similar incidents for the current task |
| Semantic memory | Explicit preferences, verified project facts, durable decisions | Save explicit statements with scope; validate inferred candidates before promotion | Retrieve facts relevant to the project, user, and task |
| Procedural memory | Validated troubleshooting methods and applicability conditions | Save after validation; revise when new evidence changes the method | Retrieve when the current workflow matches its conditions |
| Checkpoint | Checkpointer-managed execution state, graph state, identifiers and metadata | LangGraph writes at its documented execution boundaries | Restore the correct execution state for the selected thread |
| Artifact | Logs, diagnostic output, patches, reports, and their metadata | Write when generated or collected | Read selected sections when evidence is needed |

The same incident can generate a history entry, an episode, a fact, and a checkpoint. These records should link to common evidence rather than be treated as independent confirmations.

### Simple memory retrieval for the first version

Semantic memory means facts and preferences; it does not imply semantic/vector search. Episodic, semantic, and procedural records all remain part of the design.

1. Restore the current thread's working state and summary directly through LangGraph. Do not search a vector index for task state.
2. Filter long-term records by owner/project, requested memory types, and eligible status; exclude expired and superseded records.
3. Select current facts using structured keys such as service/configuration name. Match episode and procedure records using simple fields/tags and keywords such as service name, symptom, or error code.
4. Use a deterministic ordering: stronger field/keyword matches first, verified records before unverified candidates, then a documented recency tie-breaker. Do not use an LLM reranker.
5. Return a small configurable maximum, retain source IDs, and fit the selected records into the context budget. Return no memories when nothing relevant matches; do not inject unrelated records to fill a quota.

Keep this behind one memory-retrieval interface using the PostgreSQL-backed Store adapter and supported metadata operations. Basic keyword matching can be implemented in the adapter over scoped records if the Store has no suitable keyword operation; it must not silently enable vector search. Start with the small demonstration dataset rather than adding a separate search service.

The resulting flow is: current task -> scoped fact/episode/procedure lookup -> selected memory records -> DeepSeek context. This is memory-assisted generation; no dedicated RAG framework is needed.

Document ingestion, chunking, embeddings, vector search, and advanced ranking are outside the first version. Reconsider them only if later evidence shows important memories are missed by keywords or the user requests searching a substantial document collection. They are not completion requirements for this project version.

## 4. Identity, metadata, and lifecycle

Every durable record must have a stable identifier and appropriate owner/project/session/task scope. A conversation maps to a stable LangGraph thread ID; a thread can contain successive tasks, so task IDs remain separate.

Long-term memory metadata should include type, content, source event/artifact references, creation and verification times, verification status, version, superseded-record reference, and optional expiration time. Summaries record which event range they cover and the summarization prompt version.

Distinguish observed facts, user-provided statements, hypotheses, and model-generated interpretations. A model's confidence alone does not establish verification. A later session must not treat a summary as fresh independent evidence.

Long-term writes pass through application rules for scope, provenance, duplicate detection, conflicts, and supersession. Preserve failed attempts as experiences; do not promote an unverified workaround into a trusted procedure. Expired or superseded records should be excluded from ordinary retrieval.

Retention periods will be configuration, not hard-coded policy. Define separate settings for raw history, completed task state, checkpoints, memories, artifacts, and diagnostic traces. Deletion must account for derived summaries and retrieval indexes. Credentials and secrets should not enter memory or diagnostic prompt logs.

## 5. Write pipeline

1. Accept a request, assign stable event and task identifiers, and persist the original request.
2. Initialize or update LangGraph state for the appropriate thread.
3. Record tool operations and their results using stable operation identifiers.
4. Let the checkpointer persist graph execution state at supported boundaries.
5. At milestones or completion, generate memory candidates from source events and artifacts.
6. Apply validation and lifecycle rules, then persist accepted episodes, facts, or procedures through the memory interface.
7. Record processing progress so retries do not repeatedly create the same memory.

Checkpoint, application history, and Store writes must not be assumed to share a transaction merely because they use one database. Design idempotent writes and explicit reconciliation for crashes between them. The implementation should use supported saver/store APIs rather than edit their internal tables.

## 6. Checkpoints and safe recovery

Use LangGraph's supported PostgreSQL checkpointer; do not create a competing application checkpoint table for the same purpose.

Graph state should carry the goal, constraints, task progress, evidence/artifact references, conversation summary, active messages, task ID, and pinned prompt-release references. Use checkpointer metadata and application operation records where appropriate rather than forcing every execution detail into an LLM-facing state field.

Recovery requirements:

- Resume a thread using its stable identity and supported LangGraph resume mechanism.
- Keep workflow changes compatible with saved state or provide an explicit migration strategy.
- Pin the task's prompt release so a deployment does not silently switch instructions midway through recovery.
- Pin the DeepSeek model configuration with that release; require an explicit migration if the selected model or mode must change for an existing task.
- Place side-effecting operations behind stable operation IDs and use provider idempotency support where available.
- If a crash occurs after an external action but before its result is recorded, reconcile the action's status before retrying. A checkpoint does not provide exactly-once external execution.
- Use supported interrupt mechanisms for waits or future approvals. A request to restart production must remain subject to the example agent's configured boundary.

Exact checkpoint timing and replay behavior must be checked against the chosen LangGraph release during implementation; this plan does not assume a snapshot before and after every arbitrary function call.

## 7. Context engineering pipeline

For each LLM call:

1. Load or restore the current task/thread state.
2. Resolve the pinned prompt templates and validate required variables.
3. Compact older active conversation if needed.
4. Retrieve scoped project facts, relevant episodes, and applicable procedures using structured filters and basic keywords.
5. Select current evidence and tools appropriate to the workflow step.
6. Allocate an input budget based on the selected DeepSeek model, reserving capacity for output, tool interactions, and model-specific reasoning requirements where applicable.
7. Construct messages using the selected DeepSeek model's supported instruction roles and tool-message format.
8. Call DeepSeek through the shared client adapter, validate outputs, execute allowed tools, record results, and continue the graph.

Context components are instructions, current user request, selected recent conversation, conversation summary, working state, retrieved memory records, selected tool/artifact excerpts, tool definitions, and output requirements. There is no document-ingestion or document-retrieval stage in the first version.

Do not serialize the entire checkpoint or database into a prompt. Keep instructions distinguishable from memory and diagnostic evidence, and preserve source attribution and verification status. Current authoritative evidence can supersede historical memory. Access scope is enforced before matching/ranking, and memory or artifact text must not acquire system-instruction privileges.

Record which context revisions were selected so an answer can be investigated later.

## 8. Conversation summarization

Use a dedicated node because the proposed application is a custom LangGraph graph. LangChain's SummarizationMiddleware is an alternative if the application later adopts its create_agent abstraction; it is not required alongside this node.

Trigger compaction using token usage and a configurable budget. The summarizer consumes the existing summary plus previously unsummarized older messages. Preserve goals, explicit constraints, important decisions, unresolved issues, and evidence references.

Keep recent interactions and complete tool-call/result pairs intact. Remove compacted messages only from the active graph message list using the supported message update mechanism. Preserve originals in history. Save the updated summary and coverage boundary in checkpointed graph state.

Summarization is not long-term memory extraction. The two operations have separate prompts, validation rules, and lifecycle policies.

## 9. Startup and load behavior

| Event | Load behavior |
| --- | --- |
| Application starts | Load DeepSeek client configuration, prompt releases, graph definitions, database connections, checkpointer, and Store; validate required settings without preloading all user memories |
| Existing thread resumes | Restore its checkpointed state and pinned prompts; reconcile uncertain tool operations; retrieve or refresh relevant knowledge as needed |
| New task starts | Create fresh task-specific working state; retain thread context only when appropriate; retrieve scoped durable memories |
| New LLM call begins | Select a bounded context from state, history, filtered memory records, and current tool/artifact evidence |

The example should distinguish a new task in an existing conversation from a wholly new conversation. Neither should inherit irrelevant working hypotheses from an earlier incident.

## 10. Prompt version management

Maintain separate templates for incident-agent instructions, conversation summarization, memory extraction, and reporting. Add a separate memory-validation prompt only if deterministic validation rules are insufficient.

Each prompt definition has a name, human-readable version, required variables, template content, and any structured-output contract. Git records changes; an immutable Git revision or packaged release manifest identifies the exact deployed content. A content hash verifies what was loaded.

Validate template variables and output schemas before use. Pin a prompt bundle at task start and checkpoint that reference. The saved reference is only useful if the corresponding prompt artifact remains available, so retain released bundles locally.

For each LLM call, record run/task IDs, prompt release and hash, DeepSeek provider/model configuration, workflow/tool-schema versions, selected context record revisions, token usage, and outcome. Store rendered prompts only under the chosen redaction and retention policy; otherwise retain reproducible immutable input references where practical. Exact output reproduction is not guaranteed by logging model settings.

Prompt release process: edit, validate, run representative evaluations, compare outcomes, and select a pinned release. GitHub is optional; local Git is sufficient.

## 11. Proposed implementation phases

| Phase | Deliverable | Acceptance criterion |
| --- | --- | --- |
| 1. Define contracts | State, history, memory, identity, artifact, and prompt schemas; DeepSeek client contract and model/package choices | Ownership, lifecycle, persistence boundaries, and required model capabilities are documented |
| 2. Connect DeepSeek and build the example environment | Python runner script, shared LLM adapter, capability checks, small API service, reproducible connection failure, bounded diagnostic tools, evidence fixtures | The Python script starts an investigation; DeepSeek can complete a tool-call round trip and validated structured extraction; a diagnostic run reproduces the service issue |
| 3. Add persistence and recovery | PostgreSQL history, LangGraph checkpointer, structured state, idempotent operation records, script-based resume selection | An interrupted task resumes through the Python script using its existing thread identity, with recorded progress and reconciliation of uncertain actions |
| 4. Add memory lifecycle | Save/retrieve episodes, facts, and procedures; provenance, conflict handling, and simple filter/keyword lookup | A later session recalls relevant verified evidence without crossing scope or requiring embeddings |
| 5. Add context management | Simple memory selection, token budgeting, summarization, selected tools and evidence | Long conversations remain within budget while preserving critical constraints, without a document-RAG pipeline |
| 6. Add prompt management | Versioned templates, pinned releases, per-call context records | A resumed task resolves the original prompt release after a newer release exists |
| 7. Evaluate and document | Demonstration walkthrough and focused integration/evaluation cases | The end-to-end scenarios below pass with documented limits |

All seven phases are complete for the documented prototype. Evidence is recorded in [todo.md](todo.md): 89 regression tests, eight fixture acceptance cases comparing retained prompt releases, and separate live recall/summary/recovery checks. No deployment or remote publishing is included.

## 12. End-to-end verification plan

- DeepSeek compatibility: verify the selected model/mode supports required instructions, a tool-call/result round trip, and application-validated memory extraction.
- Provider failures: simulate rate limits, timeouts, and invalid structured responses; enforce bounded retries and prevent invalid memory records or duplicate tool actions.
- First incident: capture the original request, execute diagnostics, preserve evidence, and save a verified episode.
- Script execution: start a new investigation and resume an existing one through `scripts/run_investigation.py`, using explicit request and identity data without console-command registration or argument parsing.
- Interrupted incident: restart at a known boundary and continue without losing completed progress.
- Ambiguous side effect: simulate interruption after an operation but before result persistence; reconcile before retrying.
- Similar incident in a new conversation: retrieve useful prior knowledge while starting with clean task state.
- Simple retrieval: retrieve a fact by structured service/key fields and an episode/procedure by known tags or keywords; verify irrelevant or out-of-scope records are excluded and no relevant match yields an empty result.
- Changed configuration: supersede an old fact and ensure normal retrieval selects the current fact.
- Long conversation: compact history without losing explicit user constraints or splitting tool interactions.
- Isolation: prevent memories from another owner/project from entering retrieval results.
- Prompt update: keep an existing task on its pinned release while new tasks use a selected newer release.
- Model configuration update: keep an existing task on its saved DeepSeek configuration while new tasks can use a newly selected configuration.
- Memory utility: compare matched tasks with and without retrieved memory; assess task correctness, repeated failed actions, latency, and token cost.

Begin with deterministic diagnostic fixtures and focused integration tests. Broaden evaluation only when failures or additional capabilities justify it.

## 13. Decisions to resolve during implementation

The initial DeepSeek model/mode, direct dependency versions, configurable budgets/retention defaults, identity contracts, and simple lookup rules are recorded in [stage-1-contracts.md](stage-1-contracts.md). Validate them against live model behavior and the actual database in later stages, refining defaults when measured evidence requires it. No embedding provider or vector database extension needs to be selected for this version. Start with read-only diagnostic tools. Add mutating operations only when the example's recovery and permission behavior are explicit.

Implementation is complete within the documented promotion and compaction boundaries. Candidate-only extraction is separate from deterministic application promotion; procedures cover the validated read-only workflow. Future vector/document search, general natural-language preference inference, broader remediation verification, hosted services, and production hardening require separate scope.

## 14. Final implementation decisions and evidence

- Official PostgreSQL Store namespaces separate owner/project/type. Candidate isolation, exact diagnostic fact checks, explicit preferences, observed episodes, and validated diagnostic procedures are implemented.
- Semantic updates use source observation time; delayed tasks cannot overwrite newer facts. Same-value confirmation refreshes evidence without changing the value version.
- Required context is budget checked with conservative byte bounds. Optional records are dropped first; rolling summaries compact completed earlier task prefixes and retain original history.
- JSON repair regenerates from original inputs plus concise validation feedback, keeping invalid drafts out of the next prompt while retaining redacted trace evidence.
- Immutable prompt releases and task pins are local. New workflow 4.0.0 records application/schema/context identifiers; legacy workflow-3 recovery remains supported.
- Cleanup is explicit and scoped. Evidence needed by active memories is protected; history/checkpoint/artifact categories are retained together until eligible. Receipt/export copies have their own lifecycle.
- The evaluated release is `r_2a927c954e86a11219f14eaa`; the retained prompt baseline is `r_2aee047292cea330ac59c05e`. Package version is 0.7.0.
- Matched fixture memory use did not reduce model calls or diagnostic reads and increased input size. No efficiency or model-quality improvement is inferred from fixtures.

Numeric budgets, retention days, and model selection remain configurable. Broader behavior changes should be checked against the acceptance cases rather than silently expanding retrieval scope.
