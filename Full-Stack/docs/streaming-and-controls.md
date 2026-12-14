# Streaming and human control — Stages 4–5

The application streams saved activity and public response drafts, exposes evidence snapshots, and pauses recovery proposals for an explicit decision. Rollback and recovery verification are simulations stored in application tables. They never change deployments, infrastructure, or the seeded telemetry.

## Use the workflow

Start the stack and seed/ingest data as described in the README. Sign in at <http://localhost:5173/>, select a service and environment, then choose a matching demo incident. The suggested UTC time range comes from the chosen dataset's available telemetry. The initial defaults prefer checkout-api and production, falling back to available values, and select the newest matching incident. Scope changes replace dependent choices with valid defaults. Review the selection and enter a question before submitting.

While an investigation runs, the conversation shows a public response draft, and Activity shows read-tool progress. Draft text is provisional until the complete JSON report passes schema, citation, and recommendation validation. Private model reasoning and tool-call argument fragments are never shown as a response. A failed stream retains an explicitly interrupted draft and offers **Retry as new investigation**.

A validated report contains findings, confidence, uncertainties, recommendations, and clickable citations. A citation opens a read-only evidence sheet. Sources also lists paginated saved snapshots, including ingested Markdown runbook excerpts. Activity and Sources appear alongside the report on desktop and through panel buttons on mobile.

For a rollback recommendation, review the **Simulation only** approval card: service, environment, current version, rollback version, and supporting evidence. Add an optional note and choose **Approve simulation** or **Reject proposal**. Approval survives refresh, browser closure, and worker restart. Approved proposals resume the saved graph, record one simulated rollback, and save generated recovery checks. Rejection creates an in-app escalation without executing recovery.

Insufficient-evidence and escalation recommendations save a reason, evidence references, and suggested service-owner team. No external notification is sent. A manual escalation is available after a terminal result, including failure or cancellation.

**Cancel investigation** works for queued, running, and awaiting-approval runs. An in-flight provider request can continue until its bounded timeout, but subsequent graph steps check cancellation. If cancellation wins the database lock before simulated execution, the action cannot run. If execution was already recorded, the cancellation message says so; cancellation does not claim to undo it.

Follow-up questions are available after a terminal result. Each creates a new investigation linked to the earlier report, using the same scope and a bounded previous-finding summary that must be checked against evidence again. Follow-ups cannot modify an active run. Retrying a failed investigation also creates a new run; it does not inherit approvals or reuse a failed graph as an authorization path.

## State transitions

```mermaid
stateDiagram-v2
    [*] --> queued
    queued --> running
    queued --> cancelled
    running --> awaiting_approval: Validated rollback proposal
    running --> completed: No recovery required
    running --> escalated: Evidence limit / escalation recommendation
    running --> failed: Provider / validation failure
    running --> cancelled
    awaiting_approval --> queued: Approved or rejected; resume queued
    awaiting_approval --> cancelled
    queued --> running: Resume checkpoint
    running --> completed: Approved simulation and verification
    running --> escalated: Rejected proposal
```

Terminal statuses are `completed`, `escalated`, `failed`, and `cancelled`. A manual escalation adds a record while preserving an existing terminal outcome. Human wait time is excluded from the resumed action/verification budget. Ordinary checkpoint replay keeps the original provider, scope, and execution limits.

## Durable event transport

`GET /api/investigations/{id}/stream` is an authenticated, owner-scoped SSE endpoint. Browser clients use the existing HttpOnly session cookie. The server rechecks session validity and ownership during the connection, without holding a database transaction open between polls.

Events have numeric, per-investigation sequence IDs and `schema_version: 1`. They are committed in PostgreSQL before being streamed. The SSE transport carries `event: investigation`, an `id` matching the sequence, and the complete event envelope in `data`. A row lock serializes sequence allocation across worker and API mutations. Logical event keys prevent duplicate application events during replay.

- Initial history is read through `/events?after=N` in batches of 100.
- SSE accepts `after=N` for a new connection and `Last-Event-ID` for reconnects; the header takes precedence.
- The browser merges by sequence and discards repeats. Resume does not replay a provider request just because a browser reconnects.
- The server sends a heartbeat comment every 10 seconds and a 2-second retry hint. It drains terminal history before sending `stream.closed`.
- Invalid cursors return 400; a cursor beyond saved history returns 409. The UI's reconnect control starts from saved history.
- During a connection failure, the UI displays a persistent reconnect state and uses a 5-second snapshot fallback while EventSource retries. Closing the page never cancels a run.

Report generation uses the gateway's actual provider stream. Only the incrementally decoded `diagnosis` JSON string is published as a public draft; JSON syntax, private reasoning fields, and tool fragments stay off the product stream. Draft chunks update `investigation_messages` and append `message.delta` events atomically. Stream restarts have a reset event. The completed report replaces the provisional message only after validation. Full evidence-backed findings are emitted after validation.

## Approval and execution guarantees

The backend derives rollback parameters from one retrieved deployment and its recorded previous version. A proposal hash binds action type, exact parameters, and cited evidence. Decision requests must supply that saved hash and cannot override parameters. A changed proposal supersedes earlier approval and requires a fresh decision.

Only the investigation owner can decide. Resuming saved analysis for approval, simulation, and verification makes no model request and does not require a provider key. Repeating the same decision is idempotent; conflicting, stale, cancelled, and superseded decisions return 409. CSRF and Origin checks protect every mutation. Decisions and a rearmed task outbox commit together. A LangGraph `interrupt` preserves the approval pause; `Command(resume=...)` resumes it, but the database approval is always rechecked before execution.

Simulated execution and cancellation serialize on the investigation row. An action record is unique by approval ID, with the exact approved parameters saved alongside its result. Execution and its audit event commit in the same transaction. A restart after execution reuses that result and proceeds to verification without a second action. Generated recovery measurements are stored separately in `action_executions.verification`, clearly marked `simulation: true`; they are never inserted into observed metric samples.

The task dispatcher republishes stale active handoffs after 45 seconds. Publishing failure rolls back the outbox marker. Duplicate task delivery is safe through PostgreSQL advisory ownership locks, checkpoint replay, saved call/tool results, and action idempotency. Pending approvals and terminal runs are excluded from dispatch.

## API reference

All routes below are under `/api/investigations/{id}` and enforce owner access. Mutation routes also require the session CSRF header and configured Origin.

| Method | Path | Behavior |
| --- | --- | --- |
| GET | `/stream` | Durable SSE with replay and heartbeats |
| GET | `/events?after=N` | Ordered saved events, up to 100 per request |
| GET | `/messages` | Persisted user and assistant messages |
| GET | `/evidence?limit=40&offset=0` | Paginated saved evidence; optional exact `reference` filter |
| GET | `/controls` | Saved approvals, simulations, and escalations |
| POST | `/approvals/{approval_id}` | `{decision: approve/reject, proposal_hash, note?}` |
| POST | `/cancel` | Idempotent cancellation of an active run |
| POST | `/escalate` | Save a manual escalation after a terminal result |
| POST | `/retry` | Create a new linked run from a failed investigation |
| POST | `/messages` | `{content}` creates a linked follow-up after a terminal result |

The UI lists AI investigations with `GET /api/investigations?mode=agent&limit=20&offset=0`. Developer foundation diagnostics remain available under tests/ and the unfiltered API, but do not appear in normal history or recent lists.

## Verification

Routine backend checks use deterministic model fixtures, cover SQLite and PostgreSQL, and require no model/tracing credentials. They cover replay, exact citation membership, owner access, stale decisions, duplicate decisions, cancellation during model streaming, restart after simulated execution, and failed/stale queue handoffs.

For real browser checks of the API → checkpoint → approval → queue → worker → simulation path, run from `frontend/` with the stack and host backend venv available:

```powershell
$env:E2E_WORKFLOW_FIXTURES = '1'
npm.cmd run test:e2e
Remove-Item Env:E2E_WORKFLOW_FIXTURES
```

These opt-in fixtures create saved demo investigations with deterministic model responses and real read tools. They do not call external providers. The browser decides through the real API, and the worker resumes the real PostgreSQL checkpoint. The fixture helper lives in `backend/tests/`, which is excluded from runtime images. The 12 desktop/mobile browser checks cover progressive drafts over real SSE, forced connection failure and replay, keyboard evidence sheets and focus restoration, refresh, approve/reject/cancel, recovery verification, insufficient evidence, interrupted drafts, and saved activity deduplication.

An opt-in live DeepSeek check remains available through `tests.live.agent`. It now stops successfully at `awaiting_approval` or `escalated` as appropriate, leaving the approval decision to the operator. See [agent-workflow.md](agent-workflow.md) for model and tracing configuration.
