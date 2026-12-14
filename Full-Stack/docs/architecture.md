# Architecture

The application is an incident-investigation assistant for a fictional operations dataset. Its model can request four read tools and propose recovery. Application code owns scope, authorization, evidence persistence, execution budgets, and the approval decision. Recovery and verification are simulations only.

```mermaid
flowchart LR
    U[Browser: React and shadcn/ui] -->|Cookie / CSRF / REST| P[Same-origin proxy]
    P --> A[FastAPI]
    A --> D[(PostgreSQL)]
    D --> O[Durable task outbox]
    O --> B[Celery scheduler]
    B --> R[(Redis broker)]
    R --> W[Celery worker and advisory ownership lock]
    W --> G[Checkpointed LangGraph]
    G --> T[Scoped read tools]
    T --> D
    G --> L[Application LLM gateway / LiteLLM]
    L --> DS[DeepSeek]
    G --> H[Approval interrupt / simulated recovery]
    H --> D
    W --> E[Persisted ordered events and messages]
    E --> D
    D -->|Authenticated SSE replay| A
    A --> P
    P --> U
    G -. Optional sanitized metadata .-> LS[LangSmith]
```

Development uses Vite as the same-origin proxy. `compose.static.yaml` replaces it with compiled assets served by non-root Nginx; the browser still uses relative `/api` URLs. Nginx disables API response buffering for SSE and applies a content-security policy. The API and workers remain Python processes.

## Boundaries and ownership

FastAPI authenticates an opaque HttpOnly cookie against a hashed database session token. Every investigation resource checks its owner. Mutations require the configured Origin and session CSRF token. Session rotation replaces the current cookie, expired sessions are rejected, and login removes expired records. Production requires PostgreSQL, HTTPS origin, and secure cookies.

The API fixes dataset, service, environment, time range, provider/model/endpoint, and execution limits before enqueueing. Telemetry adapters reject scope expansion and bound query sizes. Runbook retrieval searches ingested Markdown chunks with PostgreSQL full-text ranking; expected diagnoses exist only in test fixtures excluded from runtime images. There is no document upload or telemetry-entry UI.

The UI creates AI investigations directly. The foundation worker path remains a developer smoke test and is filtered out of normal history/recent lists. Follow-ups and retries create new linked runs; neither edits an active run nor transfers an earlier approval.

## Durable state

| Store | Records | Responsibility |
| --- | --- | --- |
| PostgreSQL application tables | Users/sessions, investigations/messages/events, outbox, calls/tools/evidence, approvals/actions/escalations, request quotas | Authoritative application state |
| PostgreSQL `agent_checkpoints` schema | SDK-managed LangGraph checkpoint tables | Workflow replay and interrupt resume |
| Redis | Celery task messages | Transport; application state survives broker interruption |
| Markdown/JSON source files | Runbooks and seeded scenario definitions | File-based authoring and repeatable ingestion |
| LangSmith, optional | Sanitized graph/tool/model execution spans | Developer observability, independent of product events |

Application migrations are managed by Alembic. Bootstrap separately initializes checkpoint tables through the installed SDK. A task outbox commits with the investigation or approval decision. Publish failure leaves pending work, and stale active handoffs are republished after 45 seconds. Duplicate delivery is expected.

A PostgreSQL advisory lock permits one worker to execute a run at a time. Saved tool results and successful normalized model responses are reused during checkpoint replay. Model attempts consume a persisted retry budget. A crash after the provider handles a request but before its response is saved can cause a repeated provider request; external billing is not exactly once.

## Investigation flow

```mermaid
flowchart TD
    S[Gather four baseline read tools] --> A[Assess evidence through gateway]
    A -->|More information needed and budget remains| T[Additional scoped reads]
    T --> A
    A --> J[Generate JSON report; publish public diagnosis draft]
    J --> V[Validate schema, citation membership, uncertainty and recommendation]
    V -->|Invalid / provider failure| F[Safe failure with interrupted draft]
    V --> P[Save validated report and findings]
    P --> C{Recommendation}
    C -->|Rollback| I[Persist exact proposal; interrupt graph]
    I -->|Owner approves matching hash| X[One simulated rollback]
    X --> Q[Generated simulation verification]
    Q --> D[Completed]
    I -->|Owner rejects| E[In-app escalation]
    C -->|Insufficient evidence / escalate| E
    C -->|No recovery| D
```

An approval hash binds action type, exact parameters derived from one retrieved deployment, and evidence references. The action node rechecks saved authorization; a graph resume value never grants permission. Action records are unique by approval ID. Cancellation, action execution, and event/evidence saves serialize on the investigation row, so late tool results cannot append activity after cancellation.

The runner also recovers a crash between saving a proposal and checkpointing its interrupt, including an approval decision already committed during that gap. Human wait time is excluded from the resumed action budget. A failure after simulation reports that the action was already recorded instead of claiming nothing happened.

## Product streaming and observability

The gateway strips private provider reasoning fields and normalizes text, tools, usage, and safe errors. During JSON report generation, only the incrementally decoded public `diagnosis` field reaches the draft stream. The UI labels it provisional until complete validation. Saved messages and sequence-based SSE replay survive refresh and reconnect.

Request UUIDs correlate API responses with saved investigations. Model-call records include logical call/attempt IDs, status, duration, token usage, safe error codes, and nullable cost. Unknown prices are never reported as zero. Worker logs use identifiers and counters rather than prompts or results.

Optional LangSmith export strips inputs, outputs, token events, serialized closures, raw exception text, and unapproved metadata. Approved metadata includes investigation/request IDs, provider/model, and graph-node identifiers. Export errors are isolated, flush/close waits are bounded, and resume spans retain the investigation/request correlation. Application logs redact configured secrets and common credential fields.

## Operating limits and verification

Requests have a 64 KiB body bound and a 10-second body-read budget, including chunked uploads. Shared PostgreSQL quotas default to 30 login attempts per client per minute, 10 new investigations per user per minute, and a new-run admission threshold of 3 queued/running investigations per user. Existing approval resumes are allowed to finish independently of that creation quota. Graph steps, reads, response sizes, provider retries/timeouts, and overall run duration are also bounded.

See [verification.md](verification.md) for offline checks, CI, and fresh-stack rehearsal; [deployment.md](deployment.md) for HTTPS/ingress and operational assumptions; and [streaming-and-controls.md](streaming-and-controls.md) for API/event contracts and state transitions.
