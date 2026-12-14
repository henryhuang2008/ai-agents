# Stages 4–7: completed memory and context pipeline

Date: 2026-12-14 (Asia/Shanghai). Application version: 0.7.0. New workflow version: 4.0.0.

Stages 4–7 are implemented for the local incident-assistant prototype. Retrieval stays simple: PostgreSQL namespaces, structured filters, and keyword matching. There are no embeddings, vector indexes, document-ingestion jobs, or hosted prompt services.

See [evaluation results](evaluation-results.md), [operations](operations.md), [the plan](implementation-plan.md), and [the checklist](todo.md).

## Stage 4 — Long-term memory

`storage/memory_store.py` uses the official PostgreSQL LangGraph Store through its public setup/get/put/search/delete APIs, with no embedding index. Namespaces are owner/project/memory-type scoped. Small datasets are paginated and ranked in Python; this is intentionally not a large-corpus search engine.

`memory/service.py` owns the write rules, duplicate handling, lifecycle, and retrieval. The model never chooses whether its own output is verified.

| Record | Save/promotion rule |
| --- | --- |
| Model-generated candidates | Valid source references and scope are required; remain candidates and are excluded from normal recall |
| Episodic memory | Application-generated account of actual pool metrics, executed read-only diagnostics, and no remediation claim |
| Semantic facts | Exact typed match to supported fields in original configuration evidence: pool size, database engine, and connection-release setting |
| Explicit preferences | Structured user-history metadata must state the preference; stored as `user_stated` under `preference.*` |
| Procedural memory | Only the evidenced, completed three-step read-only diagnostic workflow is promoted |

Natural-language preference inference and arbitrary remediation validation are not implemented. The explicit preference API is covered by a cross-conversation test. Time-sensitive model observations can be retained as candidates without becoming global verified facts.

After extraction, the graph's `persist_memory` node saves candidates and canonical evidence-backed records. It includes failed checkout observations and unresolved outcomes. All three long-term types are represented without claiming a successful repair.

Memory IDs/lifecycle metadata come from the application. Write intents in `context_memory.memory_jobs` bridge Store writes and application records. Pending changes replay idempotently after failures; completed intents retain IDs rather than duplicate content. Concurrent mutation of a memory scope is guarded separately from conversation execution.

Facts with changed values get a new version linked to the superseded record. Same-value confirmation refreshes evidence and `observed_at` without changing the value version. A delayed task cannot replace newer facts with older observations. Observation time comes from recorded source events, not a model-provided timestamp. This local prototype assumes coherent application clocks.

Normal retrieval excludes candidates/rejected, expired, superseded, out-of-scope, and unverifiable-source records. It matches structured fields and keywords/tags, then uses verification and observation recency with a stable ID tie-breaker. Results are capped, with an empty result for no relevant match. Explicit preferences are loaded separately so a language preference does not require a symptom keyword match.

`expire` and `delete` remove eligibility; deletion also invalidates call-trace copies that explicitly reference that memory. Original conversation history is a separate record and is not silently rewritten by forgetting one memory. Explicit thread purge removes its checkpoints/history/evidence and invalidates derived Store records. Exported receipts/backups have their own lifecycle; see operations.

## Stage 5 — Context assembly and summaries

The graph prepares context before every investigation decision and after tools. Current state/summary load from the checkpoint; relevant durable knowledge is retrieved from the Store. The agent receives:

- Pinned system instructions.
- An explicitly labeled, non-privileged supporting-data message containing summary, selected historical memories, and working state.
- The current request/constraints and active conversation, preserving complete tool-call/result groups.
- Available tool definitions.

Fresh configuration evidence suppresses conflicting historical facts from subsequent agent context. The report and extraction steps receive current task evidence rather than historical knowledge; this prevents old memories from becoming new proof or self-reinforcing extraction.

`context/budget.py` conservatively counts UTF-8 bytes plus protocol overhead instead of assuming a different provider's tokenizer is exact. Every persistent LLM call, including schemas and repairs, is checked against the configured input budget. Live provider usage is recorded and compared with the bound. This is a conservative bound calibrated on the demonstrated calls, not an exact billing tokenizer.

Lowest-ranked optional memories are dropped first. Current requests, explicit constraints, and complete tool pairs are not silently truncated. If required context itself cannot fit, the application stops with a clear budget error.

The summarization node compacts completed earlier tasks in a conversation when size/recent-message thresholds are reached. It processes only source events after the previous summary's coverage, in bounded batches, carries the old summary forward, and records new source coverage and prompt reference. Current task constraints are preserved separately and repeated in the bounded summary. Older original history remains intact.

After compaction, the current task's messages and tool pairs remain verbatim. This incident workflow has bounded tool rounds; it does not offer unlimited compaction of an arbitrarily growing unfinished task. Summaries are lossy navigation aids, not verified facts. Source events remain available for inspection.

The live check uncovered two useful failure modes: a model attempted to mark candidates verified, and resending its entire invalid draft would have exceeded the context budget. Verification was rejected. The generation schema now specifies candidate-only status, and repair regenerates from original inputs plus a short validation reason. Invalid raw attempts remain visible in redacted traces. The saved task resumed without repeating diagnostics or summary calls.

## Stage 6 — Prompt releases and traceability

`prompts/releases.py` publishes content-addressed release manifests under `prompts/releases/` and full immutable bundles under `data/prompt_releases/`. A bundle contains the four templates and their versions/hashes; there are no credentials. Different bytes produce a different release ID, and existing artifacts cannot be overwritten with different content.

Publish current templates:

```powershell
.\.venv\Scripts\python.exe scripts/maintenance/release_prompts.py
```

Set `PROMPT_RELEASE_ID` to select a tested release for new tasks. If unset, development tasks snapshot the current templates automatically. Existing tasks retain their saved release/model/mode and constraints. Missing/corrupt releases fail clearly; they are never silently replaced by the newest prompts. Restore the bundle/manifest from backup, or explicitly republish the saved source snapshot and verify that its ID matches the pin.

The current evaluated release is `r_2a927c954e86a11219f14eaa`. The retained Stage 3 baseline is `r_2aee047292cea330ac59c05e`. New template versions are agent 0.3.0 and summary/extractor/report 0.2.0. Release IDs identify templates; application/workflow and input/output-schema identifiers are tracked separately.

`observability/runs.py` stores a normalized rendered input/tool snapshot, final output or error, latency, provider usage, prompt reference, release, application/workflow version, schema hashes, selected memory IDs/revisions, and source/summary coverage for each invocation. Internal JSON repair attempts are included and marked valid/invalid independently of network success.

Known configured credentials, bearer tokens, and common API-key patterns are redacted. Provider-internal reasoning is not part of the saved normalized trace. `TRACE_CONTENT_ENABLED=False` keeps metadata/usage without rendered inputs/outputs; this trades exact context reconstruction for reduced stored content. Redaction is not a general guarantee for every form of private information.

Live model aliases may change underneath the provider; snapshots improve traceability without guaranteeing identical outputs on replay. Workflow-3 tasks remain resumable on the legacy path; new tasks use workflow 4.

## Stage 7 — Evaluation and operating guidance

The reproducible developer harness has eight cases: no-memory baseline, first incident, memory-enabled investigation, candidate prompt release, changed healthy configuration, pause, fresh-run resume, and conversation compaction. Thresholds are declared before execution. Fixtures use real local HTTP diagnostics and PostgreSQL, but do not claim to evaluate a model's reasoning quality.

```powershell
.\.venv\Scripts\python.exe scripts/evaluation/run_evaluation.py
```

The default backend is the explicit fixture. Set baseline/candidate release constants to compare retained releases. The script records source membership, tool coverage, false resolution, memory recall, input bounds, calls, timing, and available provider usage. Actual billed tokens are not invented for fixtures.

The tested baseline and candidate both passed. Memory did not reduce the number of model calls in the matched fixture run and increased input size; no automatic efficiency benefit is claimed. See [the measured results](evaluation-results.md).

The separate opt-in live script makes DeepSeek requests using synthetic data:

```powershell
.\.venv\Scripts\python.exe scripts/evaluation/run_live_acceptance.py
```

Live checks completed the first incident, recall in a new conversation, and a healthy follow-up with a source-covered summary. The healthy case recovered after the bounded repair fix; its failed attempt and continuation were retained rather than hidden.

All 89 regression tests passed with PostgreSQL enabled after the final lifecycle and trace-attribution refinements. Tests cover storage/recovery, all memory types, scope, provenance, conflicts, expiry/deletion, pending Store writes, summaries/tool pairs, prompt pinning/integrity, traces, retention, and acceptance thresholds.

Useful commands, retention behavior, backup/restore requirements, and troubleshooting are in [operations.md](operations.md). No deployment, GitHub upload, document RAG, embedding pipeline, or hosted prompt platform is included.
