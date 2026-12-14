# Stage 3: durable history, checkpoints, and recovery

Date: 2026-12-14 (Asia/Shanghai).

Status: implemented and verified with real PostgreSQL. The full suite passed 65 tests, including 16 opt-in PostgreSQL integration cases. A live DeepSeek investigation also paused and resumed across separate Python processes without repeating diagnostics or the original request.

## Local setup

The project uses a dedicated PostgreSQL 17 container named `context-engineering-memory-postgres`, bound to `127.0.0.1:15432`, with the persistent volume `context-engineering-memory-pgdata`. Docker was already installed; no system PostgreSQL installation was added.

From the project root:

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dev,postgres]"
.\.venv\Scripts\python.exe scripts/setup/start_postgres.py
```

The startup script reuses only a container with the project's label and does not remove the volume. It waits for readiness and prints the development URL:

`postgresql://context_memory@127.0.0.1:15432/context_memory`

Put that URL in `DATABASE_URL` in the local ignored `.env` file. This workspace already has that setting. The API key continues to come from the existing environment; it was not copied into the file. The container uses loopback-only development trust authentication; shared or deployed databases should use proper credentials.

Application setup applies checksum-tracked SQL migrations from `migrations/`. The official saver initializes its own schema through `PostgresSaver.setup()`. No custom application checkpoint table is introduced, and application code does not edit saver-managed tables.

## What is persisted

| Information | Owner/location |
| --- | --- |
| Thread sequence counters and task identity | Application tables in the `context_memory` schema |
| Original requests, investigation messages, tool intent/results, accepted report/extraction output | Scoped append-only `context_memory.events` records |
| Working state, messages, progress, reports, candidate output, and pending execution | Official PostgreSQL-backed LangGraph checkpointer |
| Tool operation intent, completion, result references, and reconciliation decision | `context_memory.operations` |
| Raw diagnostic JSON | Content-addressed local files under `ARTIFACT_DIR` |
| Artifact path/hash/size and task ownership | `context_memory.artifacts` |
| Initial execution attempt records, status, safe call usage, and error type | `context_memory.runs` |
| Baseline prompt snapshots, hashes, model configuration, constraints, backend, and logical target | Task manifest in `context_memory.tasks` |
| Script recovery identity and selected incident scenario | Ignored local session receipts under `data/` |

Candidate memory outputs are now durable as task/history/checkpoint data. They are not promoted facts or records in a searchable long-term memory Store. That remains Stage 4.

The detailed raw trace of every internal JSON repair attempt and a generalized per-call audit/context store remain Stage 6 work. Stage 3 history preserves the user-facing accepted outputs, investigation messages, and tool interactions.

## Start, pause, and resume using Python

`scripts/run_investigation.py` has editable Python settings:

| Setting | Purpose |
| --- | --- |
| `MODE` | `start` for a new investigation or `resume` for the saved one |
| `SESSION_PATH` | Latest receipt, default `data/last_investigation.json` |
| `SCENARIO` | Leaky/healthy scenario used for a new task |
| `REQUEST` | User request for a new task |
| `PAUSE_AFTER_DIAGNOSTICS` | Stop at the supported LangGraph interrupt after a tools batch |

To demonstrate recovery:

1. Set `MODE` to `start` and `PAUSE_AFTER_DIAGNOSTICS` to `True`.
2. Run the investigation script. It reports `waiting` and saves the receipt and checkpoint.
3. Let that Python process exit.
4. Set `MODE` to `resume` and `PAUSE_AFTER_DIAGNOSTICS` to `False`, leaving `SESSION_PATH` unchanged.
5. Run the script again. It restores the task and continues without submitting the request again.

```powershell
.\.venv\Scripts\python.exe scripts/run_investigation.py
```

A pause occurs after a tools batch, which may contain only part of the required evidence. The resumed model may collect still-missing diagnostics. Already completed operations are not automatically repeated by graph replay.

Receipts snapshot the scenario and retain owner/project/thread/task identity. Resume ignores the current request text and current scenario file; it recreates the same controlled synthetic scenario with the same logical target ID. Per-task receipt copies are retained under `data/sessions/` even when a later start updates the latest receipt.

For real services, recreating the same synthetic scenario is not a substitute for assessing evidence freshness. The example uses stable controlled scenarios; time-sensitive production diagnostics would require an explicit refresh policy.

## Recovery rules

### Scope and concurrency

Checkpoint thread keys are derived from owner, project, and conversation identity. Task access, history, operation rows, and artifacts enforce the same scope. A PostgreSQL advisory lock prevents two executions from concurrently modifying one conversation.

A new task can reuse a completed conversation while retaining its messages/summary. Task-specific hypotheses, findings, observations, evidence, counters, and outputs reset. An unfinished task must be resumed before another task starts in that conversation. Reusing an existing task ID with different request contents is rejected.

### Pinning and compatible state

Every task stores the baseline prompt source text and hashes, non-secret model/configuration settings, constraints, backend type, target ID, and workflow version `3.0.0`. Resume uses those snapshots rather than current prompt files or a newly selected model. Current credentials are supplied separately.

Changing the backend, logical target, constraints, or artifact root is rejected for that task. An incompatible saved workflow version requires an explicit migration. This is baseline task pinning; reusable release manifests and broader release evaluation remain Stage 6 work.

Checkpoint serialization uses the official JSON/msgpack serializer with an explicit allowlist of application record types and no pickle fallback. Round trips for messages, dates, and Pydantic state records were verified against the actual saver.

### History ahead of checkpoints

Application history and saver writes are separate transactions. The implementation does not pretend they commit atomically.

Events use stable task/node/operation identifiers. Repeated writes return the existing event only when its contents match. Thread sequence numbers are assigned transactionally. Accepted model outputs can be recovered from their saved history event rather than regenerated if an application write completed before the graph checkpoint.

Tool intent is committed before execution. The result file, artifact metadata, result event, and operation completion marker are then registered before the node returns. If execution fails after those records exist but before the checkpoint, replay returns the completed operation's saved result. It does not call the tool again.

If task/history registration succeeds before the initial checkpoint exists, resume rebuilds the initial input from the saved task request and reuses the existing user event.

### Uncertain external actions

An operation left pending does not prove whether its external action happened. The journal accepts a reconciliation callback that can look up the stable operation ID in an external system. A known external result is recorded without re-execution.

If no result can be established for a potentially mutating action, the journal raises `OperationUncertain` and marks it for reconciliation. The application does not blindly repeat it. Read-only diagnostics explicitly permit a fresh read after recording a read-only resampling decision. Exactly-once external execution is not claimed.

No mutating production tool was added. The uncertain-action test uses a controlled external-action double that records a result before simulating a process failure.

## Artifacts and integrity

All diagnostic results are saved as JSON files, including small results, so the example can verify durable provenance. Atomic file replacement and hashes protect against partial/corrupt reads. Larger results enter task context as bounded excerpts plus artifact references, not complete raw payloads. `ARTIFACT_EXCERPT_BYTES` defaults to 4096.

Artifact reads enforce task scope, storage-root containment, byte count, and SHA-256. Resume checks existing artifact references before proceeding. Full data can be resolved through `ArtifactStore.read`; an additional agent-facing artifact-reading tool has not been introduced in this stage.

Files and PostgreSQL cannot share a transaction. A crash after writing a file but before metadata commit can leave an unreferenced file. There is no automatic orphan cleanup yet. Back up the database, artifact root, and recovery receipts together; restoring just the database does not restore missing evidence files.

## Verification

Offline verification does not contact PostgreSQL:

```powershell
.\.venv\Scripts\python.exe scripts/setup/validate_foundation.py
.\.venv\Scripts\python.exe -m pytest
```

The ordinary suite runs the 49 deterministic cases and skips the 16 PostgreSQL cases unless `TEST_DATABASE_URL` is set. Enable the real database cases explicitly:

```powershell
$env:TEST_DATABASE_URL = "postgresql://context_memory@127.0.0.1:15432/context_memory"
.\.venv\Scripts\python.exe -m pytest
```

All 65 passed. PostgreSQL tests use unique owner scopes and temporary artifact folders. They do not truncate shared application tables or delete real project data. Their model backend is a labeled fixture; no DeepSeek requests occur in the test suite.

The 16 database cases cover fresh-connection and separate-process resume, completed-result replay, new-task reset, idempotent start, prompt/model pinning, scope/version rejection, integrity checks, history-only recovery, concurrency locks, uncertain external reconciliation, large-result excerpts, receipt/scenario restoration, conflicting requests, immutable event/operation contents, and secret exclusion.

### Separate live DeepSeek recovery check

A live run used `deepseek-flash` with thinking disabled and synthetic local diagnostics:

- First process: one model call, all three diagnostics, status `waiting`, durable results and checkpoint saved.
- Fresh process: three model calls, validated report/extraction, status `completed`, incident correctly reported as unresolved.
- Database verification: exactly one user-request event, one operation for each of the three diagnostic tools, and attempt statuses `waiting` then `completed`.

Its receipt is `data/stage3_live_resume.json`. No API key was printed or persisted in the task manifest/checkpoint. Only synthetic data was sent to the model. Sandbox network permission was needed to reach the local database and DeepSeek.

## Remaining work

Stage 4 adds long-term Store writes, verification/promotion, and simple memory retrieval. Conversation compaction, lifecycle cleanup, full prompt release management, detailed call traceability, and broader evaluation remain later stages. See [todo.md](todo.md).
